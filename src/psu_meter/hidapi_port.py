"""hidapi-backed port. Imported only by the runtime, so tests never need USB libraries."""

from __future__ import annotations

import hid

from psu_meter.domain import DeviceIdentity
from psu_meter.hid_port import DeviceIdentifier, HidPort, PortOpener


def hidapi_opener(vendor_id: int, product_id: int) -> PortOpener:
    def open_port() -> HidPort:
        device = hid.device()
        device.open(vendor_id, product_id)
        return device

    return open_port


def hidapi_identifier(vendor_id: int, product_id: int) -> DeviceIdentifier:
    """Query USB HID descriptors for the attached PSU's manufacturer and model."""

    def identify() -> DeviceIdentity | None:
        try:
            devices = hid.enumerate(vendor_id, product_id)
        except OSError:
            return None
        if not devices:
            return None
        return DeviceIdentity.from_hid_info(devices[0])

    return identify
