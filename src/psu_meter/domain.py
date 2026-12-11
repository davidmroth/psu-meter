from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

from psu_meter.exceptions import InvalidEfficiencyError

NO_DEVICE_LABEL = "Not detected"


@dataclass(frozen=True)
class DeviceIdentity:
    """Detected hardware identity for a PSU, separated from generic UI labels."""

    manufacturer: str | None = None
    model: str | None = None
    vendor_id: int | None = None
    product_id: int | None = None

    def display_name(self) -> str:
        manufacturer = _clean_text(self.manufacturer)
        model = _clean_text(self.model)
        if manufacturer and model:
            if model.casefold().startswith(manufacturer.casefold()):
                return model
            return f"{manufacturer} {model}"
        if model:
            return model
        if manufacturer:
            return manufacturer
        if self.vendor_id is not None and self.product_id is not None:
            return f"USB PSU ({self.vendor_id:04x}:{self.product_id:04x})"
        return NO_DEVICE_LABEL

    @classmethod
    def from_hid_info(cls, info: Mapping[str, object]) -> "DeviceIdentity":
        manufacturer = _clean_text(info.get("manufacturer_string"))
        model = _clean_text(info.get("product_string"))
        vendor_id = _optional_int(info.get("vendor_id"))
        product_id = _optional_int(info.get("product_id"))
        return cls(
            manufacturer=manufacturer,
            model=model,
            vendor_id=vendor_id,
            product_id=product_id,
        )

    @classmethod
    def from_source_label(cls, source: str | None) -> "DeviceIdentity | None":
        cleaned = _clean_text(source)
        if not cleaned or ":" not in cleaned:
            return None
        _driver, detail = cleaned.split(":", 1)
        model = _clean_text(detail)
        if not model:
            return None
        return cls(model=model)


def _clean_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = " ".join(value.split())
    return stripped or None


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


@dataclass(frozen=True)
class SourceReading:
    """Watts as returned by one way of reading the PSU, before it is time-stamped."""

    watts: int
    source: str
    raw_report: tuple[int, ...] | None = None


@dataclass(frozen=True)
class PowerReading:
    """One successful PSU power reading."""

    observed_at: float
    watts: int
    source: str
    raw_report: tuple[int, ...] | None = None


@dataclass(frozen=True)
class PsuEfficiency:
    """Share of wall power the PSU delivers to the GPU; the rest is lost as heat but still billed.

    1.0 means "record the PSU's output watts as-is".
    """

    ratio: float = 1.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.ratio) or not 0 < self.ratio <= 1:
            raise InvalidEfficiencyError(f"PSU efficiency must be more than 0 and at most 1 (got {self.ratio!r})")

    def wall_watts(self, output_watts: float) -> float:
        return output_watts / self.ratio
