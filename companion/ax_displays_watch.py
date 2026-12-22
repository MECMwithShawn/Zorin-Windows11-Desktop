"""Opt-in hotplug recovery. No window titles, screen images or positions are persisted."""
from dataclasses import dataclass
from pathlib import Path
import subprocess
import time

from gi.repository import Gio, GLib

import display_details
import gnome_bridge


UNIT = 'zorin11-display-restore.service'
SERVICE = """[Unit]
Description=Axentra automatic window placement after display changes
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 -B "%h/.local/share/zorin11-hub/ax_displays_watch.py"
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes

[Install]
WantedBy=graphical-session.target
"""


def service_status():
    result = subprocess.run(['systemctl', '--user', 'show', UNIT, '-p', 'UnitFileState', '-p', 'ActiveState'],
                            timeout=5, text=True, capture_output=True)
    state = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    return state.get('UnitFileState') == 'enabled', state.get('ActiveState') == 'active'


def set_service(enable, home=None):
    """Create the unit only on explicit opt-in. Preserve customized service files."""
    home = home or Path.home()
    script = home / '.local/share/zorin11-hub/ax_displays_watch.py'
    path = home / '.config/systemd/user' / UNIT
    if path.resolve() != path or (path.exists() and path.read_text() != SERVICE):
        raise ValueError('Custom service detected. Manage it with systemctl --user.')
    if enable:
        if not script.is_file():
            raise ValueError('Install the desktop companion first.')
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            with path.open('x') as stream:
                stream.write(SERVICE)
    elif not path.exists():
        raise ValueError('This service is managed outside the Control Center.')
    for args in (['daemon-reload'], ['enable' if enable else 'disable', '--now', UNIT]):
        result = subprocess.run(['systemctl', '--user', *args], timeout=15, text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or 'The display watcher could not be changed.')
    return service_status()


def state():
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    return bus.call_sync(display_details.SERVICE, display_details.PATH, display_details.SERVICE,
                         'GetCurrentState', None, None, Gio.DBusCallFlags.NONE, 3000, None).unpack()


def overlap(first, second):
    a, b, w, h = first
    x, y, u, v = second
    return max(0, min(a+w, x+u) - max(a, x)) * max(0, min(b+h, y+v) - max(b, y))


@dataclass(frozen=True)
class Output:
    specs: tuple
    primary: bool
    rect: tuple
    area: tuple
    scale: float
    panel_id: str
    index: int

    @property
    def connector(self):
        return self.specs[0][0]


def outputs(config, workareas=()):
    """Use Mutter logical coordinates, including rotation and fractional scaling."""
    layouts = {(r['x'], r['y']): r for r in display_details.layout_rows(config)}
    result, keys = [], set()
    for i, (x, y, scale, _, primary, specs, _) in enumerate(config[2]):
        if (x, y) not in layouts or not specs:
            raise ValueError('Waiting for the display configuration to settle.')
        row = layouts[x, y]
        rect = (x, y, row['width'], row['height'])
        if min(rect[2:]) < 1:
            raise ValueError('Invalid display geometry.')
        areas = [tuple(a) for a in workareas if len(a) == 4 and min(a[2:]) > 0 and
                 overlap(rect, a) == a[2] * a[3]]
        # Zorin Taskbar uses vendor-serial, falling back to connector or logical index.
        connector, vendor, _, serial = specs[0]
        key = f'{vendor}-{serial}' if vendor and serial else str(i)
        if key in keys:
            key = connector if connector and connector not in keys else str(i)
        keys.add(key)
        result.append(Output(tuple(tuple(s) for s in specs), primary, rect,
                             max(areas, key=lambda a: a[2]*a[3]) if areas else rect,
                             scale, key, i))
    if not result:
        raise ValueError('No active displays.')
    return result


def match(original, current, previous):
    # Prefer full identities. Permit port changes only for a unique EDID identity.
    if len(original.specs) != 1:
        return None
    connector, vendor, product, serial = original.specs[0]
    candidates = [m for m in current if m.specs == original.specs]
    if len(candidates) == 1:
        return candidates[0]
    if not vendor or not serial or serial.lower() in ('0', 'unknown', '0x00000000'):
        return None
    def matches(monitors):
        return [m for m in monitors if len(m.specs) == 1 and m.specs[0][1:] == (vendor, product, serial)]
    old, new = matches(previous), matches(current)
    return new[0] if len(old) == len(new) == 1 else None


def fit(rect, original, target):
    x, y, w, h = rect
    a, b, c, d = original
    left, top, width, height = target
    w = max(1, min(width, round(w * width / c)))
    h = max(1, min(height, round(h * height / d)))
    x = left + round((x - a) * width / c)
    y = top + round((y - b) * height / d)
    return (min(max(left, x), left + width - w), min(max(top, y), top + height - h), w, h)


def reachable(rect, monitors):
    x, y, w, h = rect
    # Require a usable piece of the top of the window on at least one monitor.
    for left, top, width, height in (m.area for m in monitors):
        horizontal = min(x + w, left + width) - max(x, left)
        vertical = min(y + min(h, 32), top + height) - max(y, top)
        if horizontal >= min(64, w) and vertical >= min(20, h):
            return True
    return False


def eligible(row):
    return (row.get('type') == 0 and row.get('resizable') and row.get('id') is not None
            and row.get('pid', 0) > 0 and len(row.get('rect', ())) == 4 and min(row['rect'][2:]) > 0
            and not any(row.get(k) for k in ('maximized', 'fullscreen', 'sticky', 'skip', 'minimized'))
            and row.get('title') not in ('Zorin 11 Start', 'Zorin 11 Search', 'Quick settings', 'Notifications and calendar',
                                         'Task view', 'Snap layouts', 'Window switcher'))


def windows(snapshot):
    return {(r['id'], r['pid'], r.get('app'), r.get('workspace')): tuple(r['rect'])
            for r in snapshot['windows'] if eligible(r)}


def rescue(rect, monitors):
    target = next((m for m in monitors if m.primary), monitors[0])
    x, y, width, height = target.area
    w, h = min(width, rect[2]), min(height, rect[3])
    return (x + (width - w) // 2, y + (height - h) // 2, w, h)


class Tracker:
    """Only restore live windows that have not been rearranged while undocked."""
    def __init__(self):
        self.monitors = []
        self.frames = {}
        self.missing = {}

    def observe(self, monitors, rows, manual=False):
        previous = self.monitors
        topology = {item.specs for item in previous} != {item.specs for item in monitors}
        changed = {(m.specs, m.rect) for m in previous} != {(m.specs, m.rect) for m in monitors}
        moves = {}
        self.missing = {key: value for key, value in self.missing.items() if key in rows}
        if previous and topology:
            for key, rect in self.frames.items():
                if key not in rows or key in self.missing:
                    continue
                original = max(previous, key=lambda m: overlap(rect, m.area))
                if (len(original.specs) == 1 and overlap(rect, original.area)
                        and not match(original, monitors, previous)):
                    self.missing[key] = original, rect, previous
        for key, rect in rows.items():
            if key in self.missing:
                old, frame, connected = self.missing[key]
                target = match(old, monitors, connected)
                if target:
                    moves[key] = fit(frame, old.area, target.area)
                    del self.missing[key]
                elif not topology and self.frames.get(key) != rect:
                    # A user chose another location while the monitor was missing.
                    del self.missing[key]
            if ((manual or (previous and changed)) and key not in moves
                    and not reachable(rect, monitors)):
                moves[key] = rescue(rect, monitors)
        self.monitors = monitors
        self.frames = {**rows, **moves}
        return {key: rect for key, rect in moves.items() if rows[key] != rect}


def apply(moves, serial, initial):
    """Recheck eligibility and layout before moving. Never launch, maximize or focus apps."""
    count = 0
    for key, target in moves.items():
        if state()[0] != serial:
            break
        actual = windows(gnome_bridge.call('snapshot'))
        if actual.get(key) != initial.get(key) or key not in actual:
            continue
        try:
            gnome_bridge.call('window', id=key[0], action='move', rect=list(target))
            count += 1
        except GLib.Error:
            continue
    return count


def rescue_now():
    config = state()
    snapshot = gnome_bridge.call('snapshot')
    rows = windows(snapshot)
    screens = outputs(config, snapshot.get('workareas', []))
    requests = Tracker().observe(screens, rows, manual=True)
    return apply(requests, config[0], rows), len(requests)


def watch():
    tracker = Tracker()
    serial = None
    while True:
        try:
            config = state()
            if serial != config[0]:
                # Ignore transient intermediate states during a dock or mode switch.
                serial = config[0]
                time.sleep(1.25)
                continue
            snapshot = gnome_bridge.call('snapshot')
            if state()[0] != serial:
                continue
            monitors = outputs(config, snapshot.get('workareas', []))
            rows = windows(snapshot)
            moves = tracker.observe(monitors, rows)
            if moves:
                apply(moves, serial, rows)
        except (GLib.Error, ValueError, KeyError, TypeError):
            # Do not replay stale window handles across a Shell restart.
            tracker = Tracker()
            time.sleep(5)
        time.sleep(2)


if __name__ == '__main__':
    watch()
