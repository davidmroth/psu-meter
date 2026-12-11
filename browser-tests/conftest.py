from __future__ import annotations

import time
from collections import deque
from typing import Callable, Iterator

import pytest
from playwright.sync_api import Browser, Page

from energy_cost_browser_testing import MeterUnderTest
from energy_cost_browser_testing.display import PAGE_LOCALE
from energy_cost_browser_testing.plugin import DEFAULT_TIME_ZONE
from psu_meter.domain import DeviceIdentity
from psu_meter.energy import build_energy_service
from psu_meter.pmbus import ParseMode
from psu_meter.poller import ReadingPoller
from psu_meter.web import create_app

pytest_plugins = ["energy_cost_browser_testing.plugin"]

POLL_INTERVAL_SECONDS = 5.0
# An iPhone 12 in portrait: 390 CSS px wide, 844 tall.
PHONE_VIEWPORT = {"width": 390, "height": 844}
TEST_DEVICE = DeviceIdentity(manufacturer="CORSAIR", model="HX1200i Power Supply", vendor_id=0x1B1C, product_id=0x1C27)


class NoHardwareReader:
    def read(self):
        raise AssertionError("browser tests feed readings directly and must not poll the PSU")


def _build_app(energy):
    poller = ReadingPoller(NoHardwareReader(), time.time, deque(maxlen=60), POLL_INTERVAL_SECONDS, lambda _s: None)
    return create_app(poller, ParseMode.BE_FIRST, energy, identify_device=lambda: TEST_DEVICE)


@pytest.fixture
def meter_under_test() -> MeterUnderTest:
    return MeterUnderTest(
        name="psu",
        build_energy=lambda environ: build_energy_service(environ, time.time),
        build_app=_build_app,
    )


@pytest.fixture
def phone_pages(browser: Browser) -> Iterator[Callable[[str], Page]]:
    """Opens the meter page at phone width, touch on, 2x pixels, in a chosen scheme."""
    opened = []

    def make(color_scheme: str = "light") -> Page:
        context = browser.new_context(
            viewport=dict(PHONE_VIEWPORT),
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            color_scheme=color_scheme,
            locale=PAGE_LOCALE,
            timezone_id=DEFAULT_TIME_ZONE,
        )
        opened.append(context)
        return context.new_page()

    yield make
    for context in opened:
        context.close()
