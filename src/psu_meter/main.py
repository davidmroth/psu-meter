"""Composition root: wires real USB access, polling and the web app together."""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from typing import Callable, Sequence

from psu_meter.config import PsuMeterConfig
from psu_meter.energy import build_energy_service, energy_listener
from psu_meter.hidapi_port import hidapi_identifier, hidapi_opener
from psu_meter.logging_setup import configure_logging
from psu_meter.poller import ReadingPoller, SampleListener
from psu_meter.reader import PsuReader
from psu_meter.sources import HidLegacySource, HidPmbusSource, LiquidctlSource
from psu_meter.web import create_app

logger = logging.getLogger(__name__)


def _liquidctl_discovery():
    try:
        from liquidctl import find_liquidctl_devices
    except ImportError:
        logger.info("liquidctl is not installed; that power source is disabled")
        return None
    return find_liquidctl_devices


def _stuck_callback(poller_holder: dict[str, ReadingPoller]) -> Callable[[], None]:
    """Exit so the container's restart policy rebuilds the process with a clean USB context.

    A USB library that opened the device before it was enumerated (typical when the PC powers on and
    the PSU appears a minute later) keeps failing for the life of that process, even though a brand
    new process sees the device immediately. The counter in ReadingPoller only reaches here when no
    source could reach the device at all, so restarting is the fix rather than a guess. `os._exit`
    is used because this runs on the poller thread: Flask's app.run() owns the main thread and cannot
    be interrupted from here. SQLite recovers the unfinished transaction on the next open.
    """

    def on_stuck() -> None:
        poller = poller_holder.get("poller")
        streak = poller.consecutive_unavailable if poller else "?"
        logger.critical(
            "PSU has been unreachable for %s polls in a row; exiting so Docker restarts with a fresh USB context",
            streak,
        )
        for handler in logging.getLogger().handlers:
            handler.flush()
        os._exit(70)

    return on_stuck


def build_poller(
    config: PsuMeterConfig,
    listeners: Sequence[SampleListener] = (),
    on_stuck: Callable[[], None] | None = None,
) -> ReadingPoller:
    open_port = hidapi_opener(config.vendor_id, config.product_id)
    reader = PsuReader(
        sources=[
            HidPmbusSource(open_port),
            LiquidctlSource(_liquidctl_discovery(), config.vendor_id, config.product_id),
            HidLegacySource(open_port, config.parse_mode, time.sleep),
        ],
        clock=time.time,
    )
    return ReadingPoller(
        reader=reader,
        clock=time.time,
        history=deque(maxlen=config.history_size),
        interval_sec=config.interval_sec,
        sleeper=time.sleep,
        listeners=listeners,
        on_stuck=on_stuck,
        stuck_limit=config.stuck_limit,
    )


def main() -> None:
    config = PsuMeterConfig.from_env(os.environ)
    configure_logging(config.log_level, config.log_dir)
    logger.info("=== PSU Monitor starting (parse mode %s) ===", config.parse_mode.value)
    energy = build_energy_service(os.environ, time.time)
    poller_holder: dict[str, ReadingPoller] = {}
    poller = build_poller(
        config,
        listeners=[energy_listener(energy, config.efficiency)],
        on_stuck=_stuck_callback(poller_holder),
    )
    poller_holder["poller"] = poller
    energy.start_background_jobs()
    threading.Thread(target=poller.run_forever, name="psu-poller", daemon=True).start()
    identify_device = hidapi_identifier(config.vendor_id, config.product_id)
    app = create_app(poller, config.parse_mode, energy, identify_device=identify_device)
    logger.info("PSU meter listening on 0.0.0.0:%s", config.port)
    app.run(host="0.0.0.0", port=config.port, threaded=True)


if __name__ == "__main__":
    main()
