from collections import deque

from psu_meter.domain import PowerReading
from psu_meter.exceptions import PsuReadError
from psu_meter.poller import ReadingPoller


class StubReader:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)

    def read(self):
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def poller(outcomes, clock, size=60, sleeps=None, listeners=(), on_stuck=None, stuck_limit=0):
    return ReadingPoller(
        StubReader(outcomes),
        clock,
        deque(maxlen=size),
        5.0,
        (sleeps if sleeps is not None else []).append,
        listeners,
        on_stuck=on_stuck,
        stuck_limit=stuck_limit,
    )


def test_tick_keeps_a_successful_reading(clock):
    reading = PowerReading(clock.now - 1, 300, "hid-pmbus", (1, 2))

    sample = poller([reading], clock).tick()

    assert (sample.observed_at, sample.watts, sample.error, sample.raw_report) == (clock.now - 1, 300, None, (1, 2))


def test_tick_records_a_failed_read_with_no_watts(clock):
    sample = poller([PsuReadError("psu", "unplugged", (9,))], clock).tick()

    assert (sample.observed_at, sample.watts, sample.error, sample.raw_report) == (clock.now, None, "psu: unplugged", (9,))


def test_history_keeps_only_the_newest_samples(clock):
    readings = [PowerReading(clock.now + i, 100 + i, "x") for i in range(3)]
    meter = poller(readings, clock, size=2)

    for _ in readings:
        meter.tick()

    assert [s.watts for s in meter.samples()] == [101, 102]
    assert meter.latest().watts == 102


def test_tick_hands_every_sample_to_each_listener_in_order(clock):
    first, second = [], []
    meter = poller(
        [PowerReading(clock.now, 200, "x"), PsuReadError("psu", "unplugged")],
        clock,
        listeners=[first.append, second.append],
    )

    meter.tick()
    meter.tick()

    assert [s.watts for s in first] == [200, None]
    assert first == second


def test_latest_is_none_before_the_first_poll(clock):
    assert poller([], clock).latest() is None


def test_run_forever_polls_then_waits_the_interval(clock):
    sleeps = []
    meter = poller([PowerReading(clock.now, 100, "x")] * 2, clock, sleeps=sleeps)
    remaining = iter([True, True, False])

    meter.run_forever(lambda: next(remaining))

    assert len(meter.samples()) == 2
    assert sleeps == [5.0, 5.0]


def unreachable(reason="HID device error: open failed"):
    return PsuReadError("psu", reason, device_unavailable=True)


def test_it_counts_polls_where_the_device_cannot_be_reached(clock):
    meter = poller([unreachable(), unreachable(), PowerReading(clock.now, 100, "x")], clock)

    meter.tick()
    meter.tick()
    assert meter.consecutive_unavailable == 2

    meter.tick()
    assert meter.consecutive_unavailable == 0


def test_a_bad_decode_does_not_count_as_the_device_being_unreachable(clock):
    meter = poller([unreachable(), PsuReadError("psu", "response was not a usable READ_POUT reply")], clock)

    meter.tick()
    meter.tick()

    assert meter.consecutive_unavailable == 0


def test_it_asks_the_process_to_restart_once_the_unreachable_streak_passes_the_limit(clock):
    calls = []
    meter = poller([unreachable()] * 4, clock, on_stuck=lambda: calls.append(1), stuck_limit=3)

    for _ in range(4):
        meter.tick()

    assert len(calls) == 1


def test_it_does_not_restart_when_no_limit_is_configured(clock):
    calls = []
    meter = poller([unreachable()] * 4, clock, on_stuck=lambda: calls.append(1), stuck_limit=0)

    for _ in range(4):
        meter.tick()

    assert calls == []
    assert meter.consecutive_unavailable == 4
