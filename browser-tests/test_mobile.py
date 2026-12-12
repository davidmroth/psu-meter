"""What the page owes someone holding a phone at arm's length.

The shared widget scenarios prove the numbers are right. These prove the page
is usable on the screen a meter is most often checked from: it fits the phone
without sideways scrolling, it answers "how many watts now" before you scroll,
and its controls survive a thumb.
"""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

BASE_WATTS = 120.0
PEAK_WATTS = 640.0
PHONE_WIDTH = 390
PHONE_HEIGHT = 844
# Apple and Material both land here; below it a tap misses more than it hits.
MIN_TAP_PX = 44.0


def _open(page: Page, base_url: str) -> Page:
    page.goto(f"{base_url}/")
    page.wait_for_selector("[data-energy-widget='graph'] .power-graph-stats")
    return page


def _channels(color: str) -> tuple[int, int, int]:
    return tuple(int(part) for part in re.findall(r"\d+", color)[:3])


def _seed(readings, now) -> None:
    readings.seed_with_peak(now, minutes=30, base_watts=BASE_WATTS, peak_minutes_ago=7, peak_watts=PEAK_WATTS)


class TestPsuMeterOnAPhone:
    def test_the_page_shows_generic_title_and_detected_device_subheader(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        expect(page.locator("h1.meter-page__title")).to_have_text("PSU Monitor")
        expect(page.get_by_test_id("device-subheader")).to_have_text(
            "Detected device: CORSAIR HX1200i Power Supply"
        )

    def test_the_page_uses_the_phones_own_width(self, phone_pages, live_meter, readings, now):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        content = page.locator("meta[name='viewport']").get_attribute("content")
        assert "width=device-width" in content
        # Without an initial scale the phone pretends to be 980px wide and the
        # whole page comes back as a pinch-to-zoom thumbnail.
        assert re.search(r"initial-scale\s*=\s*1(\.0)?\b", content)

    def test_nothing_forces_a_phone_to_scroll_sideways(self, phone_pages, live_meter, readings, now):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        widths = page.evaluate(
            "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]"
        )
        assert widths[0] <= widths[1], f"page is {widths[0]}px wide in a {widths[1]}px window"

    def test_the_live_graph_answers_first_on_a_phone(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        graph = page.locator("[data-energy-widget='graph']").bounding_box()
        tiles = page.locator("[data-energy-widget='tiles']").bounding_box()
        assert graph["y"] < tiles["y"], "a phone shows energy totals before the watts that made them"

    def test_the_desktop_keeps_the_energy_totals_first(self, phone_pages, live_meter, readings, now):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)
        page.set_viewport_size({"width": 1280, "height": 900})

        graph = page.locator("[data-energy-widget='graph']").bounding_box()
        tiles = page.locator("[data-energy-widget='tiles']").bounding_box()
        assert tiles["y"] < graph["y"], "the phone order leaked onto the desktop"

    def test_the_current_watts_are_reachable_without_scrolling(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        hero = page.locator(".meter-now__tile")
        expect(hero).to_be_visible()
        box = hero.bounding_box()
        assert box["y"] + box["height"] <= PHONE_HEIGHT, "the hero watts figure sits below the first screen"
        # One 'Now' hero on a phone: the Live power card drops its duplicate Now bar.
        expect(page.get_by_test_id("stat-current")).to_be_hidden()

    def test_window_pills_form_a_single_scrollable_44px_strip(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        pills = page.eval_on_selector_all(
            ".power-graph-pill",
            "els => els.map(el => ({ y: el.getBoundingClientRect().y, h: el.getBoundingClientRect().height }))",
        )
        assert len(pills) == 6
        assert all(abs(p["h"] - MIN_TAP_PX) <= 1.0 for p in pills), f"tab heights not 44px: {pills}"
        assert max(p["y"] for p in pills) - min(p["y"] for p in pills) <= 1.0, f"tabs wrapped: {pills}"

    def test_energy_tiles_have_equal_height_on_a_phone(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        heights = page.eval_on_selector_all(
            ".energy-tile",
            "els => els.map(el => el.getBoundingClientRect().height)",
        )
        assert len(heights) == 6
        assert max(heights) - min(heights) <= 2.0, f"ragged energy tile heights: {heights}"

    def test_every_visible_stat_carries_a_unit(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)

        expect(page.get_by_test_id("stat-avg")).to_have_text(re.compile(r"^\s*\d[\d,.]*\s*W\s*$"))
        expect(page.get_by_test_id("stat-max")).to_have_text(re.compile(r"^\s*\d[\d,.]*\s*W\s*$"))
        expect(page.get_by_test_id("stat-kwh")).to_have_text(re.compile(r"^\s*\d[\d,.]*\s*kWh\s*$"))
        expect(page.get_by_test_id("stat-cost")).to_have_text(re.compile(r"^\s*\$\d"))

    def test_everything_a_phone_aims_at_is_big_enough_to_tap(
        self, phone_pages, live_meter, readings, now
    ):
        _seed(readings, now)
        page = _open(phone_pages(), live_meter.base_url)
        page.get_by_test_id("price-settings-toggle").click()

        heights = page.eval_on_selector_all(
            ".power-graph-pill, .power-graph-more-btn, .price-toggle-btn,"
            " .price-start-pill, .price-save-btn, .price-field input, .energy-widget select",
            "elements => elements.map((element) => element.getBoundingClientRect().height)",
        )
        assert heights, "the price form disappeared from the page"
        assert min(heights) >= MIN_TAP_PX, f"a control is only {min(heights)}px tall"

    def test_the_page_follows_the_phones_dark_mode(self, phone_pages, live_meter, readings, now):
        _seed(readings, now)
        light = _open(phone_pages("light"), live_meter.base_url)
        dark = _open(phone_pages("dark"), live_meter.base_url)

        def background(page: Page) -> tuple[int, int, int]:
            return _channels(page.evaluate("() => getComputedStyle(document.body).backgroundColor"))

        def widget_background(page: Page) -> tuple[int, int, int]:
            selector = "() => getComputedStyle(document.querySelector('.energy-widget')).backgroundColor"
            return _channels(page.evaluate(selector))

        assert max(background(dark)) < max(background(light))
        # A dark page with white cards is not a dark mode; the widgets have to
        # follow, or the eye adjusts twice per screen.
        assert max(widget_background(dark)) < max(widget_background(light))
        assert max(widget_background(dark)) < min(widget_background(light))
