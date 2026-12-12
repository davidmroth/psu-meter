from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Callable, Protocol, Sequence

from psu_meter.domain import PowerReading
from psu_meter.exceptions import PsuReadError
from psu_meter.reader import Clock


class Reader(Protocol):
    def read(self) -> PowerReading:
        """Return one reading or raise PsuReadError."""


class Sleeper(Protocol):
    def __call__(self, seconds: float) -> None:
        """Block for the given number of seconds."""


@dataclass(frozen=True)
class Sample:
    """The outcome of one poll: a reading, or the reason there is none."""

    observed_at: float
    reading: PowerReading | None
    error: str | None
    raw_report: tuple[int, ...] | None = None

    @property
    def watts(self) -> int | None:
        return self.reading.watts if self.reading else None


class SampleListener(Protocol):
    def __call__(self, sample: Sample) -> None:
        """React to one poll result. Must not raise."""


class ReadingPoller:
    def __init__(
        self,
        reader: Reader,
        clock: Clock,
        history: deque[Sample],
        interval_sec: float,
        sleeper: Sleeper,
        listeners: Sequence[SampleListener] = (),
        on_stuck: Callable[[], None] | None = None,
        stuck_limit: int = 0,
    ) -> None:
        self._reader = reader
        self._clock = clock
        self._history = history
        self._interval_sec = interval_sec
        self._sleeper = sleeper
        self._listeners = tuple(listeners)
        self._on_stuck = on_stuck
        self._stuck_limit = max(0, stuck_limit)
        self._consecutive_unavailable = 0
        self._stuck_announced = False

    @property
    def consecutive_unavailable(self) -> int:
        """Polls in a row where no source could reach the device at all."""
        return self._consecutive_unavailable

    def tick(self) -> Sample:
        try:
            reading = self._reader.read()
            sample = Sample(reading.observed_at, reading, None, reading.raw_report)
            self._consecutive_unavailable = 0
            self._stuck_announced = False
        except PsuReadError as exc:
            sample = Sample(self._clock(), None, str(exc), exc.raw_report)
            self._note_unavailable(exc)
        self._history.append(sample)
        for listener in self._listeners:
            listener(sample)
        return sample

    def _note_unavailable(self, exc: PsuReadError) -> None:
        """Count unreachable polls, then ask the process to restart once with a fresh USB context."""
        if not exc.device_unavailable:
            self._consecutive_unavailable = 0
            return
        self._consecutive_unavailable += 1
        if self._stuck_limit and self._consecutive_unavailable >= self._stuck_limit and not self._stuck_announced:
            self._stuck_announced = True
            if self._on_stuck is not None:
                self._on_stuck()

    def run_forever(self, should_continue: Callable[[], bool] | None = None) -> None:
        while should_continue() if should_continue else True:
            self.tick()
            self._sleeper(self._interval_sec)

    def latest(self) -> Sample | None:
        if not self._history:
            return None
        return self._history[-1]

    def samples(self) -> list[Sample]:
        return list(self._history)
