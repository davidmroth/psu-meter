from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, render_template

from energy_cost.service import EnergyService
from energy_cost.web import create_energy_blueprint
from psu_meter.domain import DeviceIdentity, NO_DEVICE_LABEL
from psu_meter.hid_port import DeviceIdentifier
from psu_meter.pmbus import ParseMode
from psu_meter.poller import ReadingPoller, Sample

APPLICATION_TITLE = "PSU Monitor"
STATUS_ONLINE = "Online"
STATUS_UNAVAILABLE = "Unavailable"
PACKAGE_DIR = Path(__file__).parent


def create_app(
    poller: ReadingPoller,
    parse_mode: ParseMode,
    energy: EnergyService,
    identify_device: DeviceIdentifier | None = None,
) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(PACKAGE_DIR / "templates"),
        static_folder=str(PACKAGE_DIR / "static"),
        static_url_path="/static",
    )
    app.register_blueprint(create_energy_blueprint(energy))

    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    @app.get("/")
    def home():
        latest = poller.latest()
        device_name = resolve_device_name(latest, identify_device)
        status = connection_status(latest)
        return render_template(
            "index.html",
            title=APPLICATION_TITLE,
            device_name=device_name,
            status=status,
            status_online=status == STATUS_ONLINE,
            watts_text=format_watts(latest),
            has_watts=latest is not None and latest.watts is not None,
        )

    @app.get("/data")
    def data():
        return jsonify(serialize_history(poller.samples(), poller.latest(), parse_mode))

    @app.get("/raw")
    def raw():
        latest = poller.latest()
        return jsonify({"raw": _raw_list(latest)})

    return app


def resolve_device_name(
    latest: Sample | None,
    identify_device: DeviceIdentifier | None,
) -> str:
    """Resolve the exact detected PSU hardware label for the page subheader."""
    if identify_device is not None:
        detected = identify_device()
        if detected is not None:
            return detected.display_name()
    source = latest.reading.source if latest and latest.reading else None
    from_source = DeviceIdentity.from_source_label(source)
    if from_source is not None:
        return from_source.display_name()
    return NO_DEVICE_LABEL


def format_watts(latest: Sample | None) -> str:
    """Plain watt figure for the Now tile, or 'no reading' when unavailable."""
    if latest is None or latest.watts is None:
        return "no reading"
    return f"{round(latest.watts):,}"


def connection_status(latest: Sample | None) -> str:
    """Online only when the latest poll returned a watt reading."""
    if latest is None or latest.error or latest.watts is None:
        return STATUS_UNAVAILABLE
    return STATUS_ONLINE


def serialize_history(samples: list[Sample], latest: Sample | None, parse_mode: ParseMode) -> dict[str, object]:
    return {
        "current": latest.watts if latest else None,
        "timestamps": [sample.observed_at for sample in samples],
        "powers": [sample.watts for sample in samples],
        "last_error": latest.error if latest else None,
        "last_raw": _raw_list(latest),
        "last_source": latest.reading.source if latest and latest.reading else None,
        "parse_mode": parse_mode.value,
        "status": connection_status(latest),
    }


def _raw_list(sample: Sample | None) -> list[int] | None:
    if sample is None or sample.raw_report is None:
        return None
    return list(sample.raw_report)
