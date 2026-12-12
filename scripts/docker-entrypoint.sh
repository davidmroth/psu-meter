#!/bin/sh
# Give the liquidctl fallback the device files it opens.
#
# hid-pmbus and hid-fallback talk to the PSU through /dev/bus/usb (hidapi's libusb backend), which
# compose already maps. liquidctl instead opens /dev/hidrawN by path via pyhidraw, and Docker does not
# put those nodes in a container on its own. Mirroring them here rather than bind-mounting a fixed
# /dev/hidraw0 means a PSU that re-enumerates as hidraw1 after a power cycle still has a node, and the
# service still starts when the PSU is off and no node exists at all.
#
# Access is decided by the device cgroup, so `device_cgroup_rules: c 241:* rwm` in docker-compose.yml
# is what actually permits the open; mknod here only names the node. Docker grants CAP_MKNOD by default.
set -eu

for class_dir in /sys/class/hidraw/hidraw*; do
    [ -e "$class_dir" ] || continue
    name=$(basename "$class_dir")
    # /sys/dev/char/<major>:<minor> is the canonical device number for this class entry.
    numbers=$(cat "$class_dir/dev")
    major=${numbers%%:*}
    minor=${numbers##*:}
    if [ ! -e "/dev/$name" ]; then
        mknod "/dev/$name" c "$major" "$minor" 2>/dev/null || true
    fi
done

exec "$@"
