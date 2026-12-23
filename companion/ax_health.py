"""Control Center overview and Reliability Monitor. Slow probes run off GTK."""
from collections import Counter
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time

import event_logs
import hardware_settings

HISTORY = Path('/var/lib/axentra-update-agent/history.json')
MISSING = 'Unavailable'


def _read(path, limit=8192):
    try:
        with path.open(errors='replace') as stream:
            return stream.read(limit).strip()
    except OSError:
        return ''


def _read_end(path, limit):
    """The newest part of a log. An entry cut in half at the start is skipped by update_events."""
    try:
        with path.open('rb') as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - limit))
            return stream.read(limit).decode(errors='replace').strip()
    except OSError:
        return ''


def _load(path, kind=dict):
    try:
        data = json.loads(_read(path, 262144))
        return data if isinstance(data, kind) else kind()
    except (ValueError, RecursionError):
        return kind()


def _query(*command):
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, errors='replace', check=True,
                              timeout=2, env=dict(os.environ, LC_ALL='C')).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def cpu_ticks(text):
    # Guest times are already included in user and nice.
    try:
        values = list(map(int, text.splitlines()[0].split()[1:9]))
        return sum(values), values[3] + values[4]
    except (ValueError, IndexError):
        return None


def utilization(before, after):
    if before and after:
        total, idle = after[0] - before[0], after[1] - before[1]
        if 0 <= idle <= total and total > 0:
            return round(100 * (total - idle) / total)
    return None


def memory(text):
    fields = dict(re.findall(r'^(MemAvailable|MemTotal):\s+(\d+)', text, re.M))
    total = int(fields.get('MemTotal', 0))
    available = int(fields.get('MemAvailable', -1))
    if total and 0 <= available <= total:
        return round(100 * (total - available) / total), f'{available / 1048576:.1f} GiB free'
    return None, MISSING


def sensors(root=Path('/sys/class/hwmon')):
    chips, fans = {}, set()
    for chip in root.glob('hwmon*'):
        if _read(chip / 'device/power/runtime_status') == 'suspended':
            continue
        name = _read(chip / 'name')
        if name in ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal', 'amdgpu', 'nouveau', 'nvme'):
            values = [_read(path) for path in chip.glob('temp*_input')]
            temps = [int(t) for t in values if t.isdecimal() and 0 < int(t) < 150000]
            if temps:
                label = {'nvme': 'SSD', 'amdgpu': 'GPU', 'nouveau': 'GPU'}.get(name, 'CPU')
                chips[label] = max(chips.get(label, 0), round(max(temps) / 1000))
        for path in chip.glob('fan*_input'):
            rpm = _read(path)
            if rpm.isdecimal() and 0 <= int(rpm) < 60000:
                fans.add(int(rpm))
    temps = '   ·   '.join(f'{key} {v} °C' for key, v in chips.items())
    fan = ' / '.join(map(str, sorted(fans))) + ' RPM' if fans else ''
    return temps or MISSING, fan or MISSING


def gpu(root=Path('/sys/class/drm')):
    for card in sorted(root.glob('card[0-9]*')):
        device = card / 'device'
        if '-' in card.name or _read(device / 'power/runtime_status') == 'suspended':
            continue
        if _read(device / 'vendor') == '0x10de' and _read(device / 'power/runtime_status') == 'active':
            line = _query('nvidia-smi', '--query-gpu=utilization.gpu,temperature.gpu',
                          '--format=csv,noheader,nounits').split('\n')[0]
            usage, _, temp = line.partition(',')
            if usage.isdecimal() and int(usage) <= 100:
                return int(usage), f'NVIDIA · {temp.strip()} °C' if temp.strip().isdecimal() else 'NVIDIA'
        raw = _read(device / 'gpu_busy_percent')
        if raw.isdecimal() and int(raw) <= 100:
            return int(raw), card.name
    return None, MISSING


def resources():
    before = cpu_ticks(_read(Path('/proc/stat')))
    time.sleep(.22)
    cpu = utilization(before, cpu_ticks(_read(Path('/proc/stat'))))
    total, _, free = shutil.disk_usage('/')
    return {'CPU': (cpu, f'{os.cpu_count()} threads' if cpu is not None else MISSING),
            'Memory': memory(_read(Path('/proc/meminfo'))),
            'System disk': (round(100 * (total - free) / total), f'{free / 2**30:.1f} GiB free'),
            'GPU': gpu()}


def _stamp(value):
    try:
        return datetime.fromtimestamp(float(value)).strftime('%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError, OverflowError, OSError):
        return ''


def dashboard(home=None):
    home = home or Path.home()
    config = home / '.config/zorin11-hub'
    updates = _load(config / 'update-status.json')
    firmware = _load(config / 'firmware-status.json')
    guard = _load(home / '.local/state/zorin11-update-guard/state.json')
    checks = []
    last_check = 'No recent package check'
    packages = 'No APT inventory yet'
    when = _stamp(updates.get('checked'))
    if when and isinstance(updates.get('count'), int):
        last_check = 'APT checked ' + friendly_time(datetime.fromtimestamp(float(updates['checked'])))
        packages = f"{updates['count']} pending APT updates · checked {when[:16]}"
        if isinstance(updates.get('security'), int) and time.time() - float(updates['checked']) < 86400:
            checks.append((updates['security'] == 0, 'Review pending security updates', 'updates'))
    devices = firmware.get('devices')
    fw = 'Firmware inventory unavailable'
    if isinstance(devices, list) and _stamp(firmware.get('checked')):
        n = sum(bool(d.get('update')) for d in devices if isinstance(d, dict))
        fw = f"Firmware · updates available: {n} · checked {_stamp(firmware['checked'])[:16]}"
    reboot = Path('/run/reboot-required').exists()
    checks.append((not reboot, 'Restart when your work is saved', 'updates'))
    checks.append((shutil.disk_usage('/').free > 5 * 2**30, 'Review system disk space', 'explorer'))
    stamp = _stamp(guard.get('created'))
    backup = 'No recorded pre-update snapshot'
    if stamp:
        backup = f"Last pre-update snapshot · {stamp[:16]} · {guard.get('status', 'unknown')}"
        checks.append((guard.get('status') != 'needs-review', 'Review desktop repair', 'recovery'))
    names = ('axentra-onedrive.service', 'axentra-proton-drive.service')
    states = _query('systemctl', '--user', 'show', '-p', 'ActiveState', '-p', 'LoadState',
                    *names).split('\n\n')
    drives = []
    for label, info in zip(('OneDrive', 'Proton Drive'), states):
        status = dict(s.split('=', 1) for s in info.splitlines() if '=' in s)
        if status.get('LoadState') == 'loaded':
            drives.append(f"{label} · {status.get('ActiveState', 'unknown')}")
    boot = _query('systemd-analyze', 'time').splitlines()
    slowest = _query('systemd-analyze', 'blame', '--no-pager').splitlines()
    return dict(checks=checks, packages=packages, last_check=last_check, firmware=fw, backup=backup,
                drives='   /   '.join(drives) or 'No sync service status available',
                boot=boot[0].split(' = ')[-1] if boot else MISSING,
                slowest=slowest[0].strip() if slowest else MISSING)


def latest_snapshot():
    """Inspect the published folder list without fetching online archives."""
    from ax_recovery_model import snapshots
    try:
        folders = snapshots()
        if not folders:
            return 'No desktop snapshots found'
        latest = folders[0]
        stamp = datetime.strptime(latest.name[:19], '%Y-%m-%d_%H-%M-%S')
        expected = {'SHA256SUMS', 'manifest.json', 'desktop-snapshot.tar.gz', 'RESTORE-README.txt'}
        if not expected.issubset(item.name for item in latest.iterdir()):
            return 'Latest snapshot is incomplete · check Recovery'
        summary = f'Latest snapshot · {stamp:%Y-%m-%d %H:%M}'
        try:
            status = os.getxattr(latest / 'desktop-snapshot.tar.gz', 'user.axentra.onedrive.status')
            if status in (b'syncing', b'error', b'paused'):
                summary += ' · OneDrive ' + status.decode('ascii')
        except OSError:
            pass
        return summary
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, AttributeError):
        return 'Snapshot folder unavailable · check Recovery'


def _pack(box, child, expand=False):
    box.pack_start(child, expand, expand, 0)
    return child


def device_name(product=Path('/sys/class/dmi/id/product_name')):
    name = ' '.join(_read(product, 256).split())
    if name.lower() in ('', 'system product name', 'default string', 'to be filled by o.e.m.'):
        return 'This PC'
    return name


def friendly_time(stamp, today=None):
    """Keep the date for older records, including snapshots from other years."""
    from explorer import clock_format
    today = today or date.today()
    clock = stamp.strftime(clock_format().replace('%I', '%-I'))
    day = 'today' if stamp.date() == today else stamp.strftime('%b %d, %Y')
    return f'{day} at {clock}'


def restore_label(status):
    prefix = 'Latest snapshot · '
    if not status.startswith(prefix):
        return status
    stamp, _, sync = status[len(prefix):].partition(' · ')
    try:
        when = friendly_time(datetime.strptime(stamp, '%Y-%m-%d %H:%M'))
    except ValueError:
        return status
    return 'Last restore point ' + when + (' · '+sync if sync else '')


def build(ui):
    from gi.repository import GLib, Gtk
    from ax_midnight import device_art, single, style
    page = style(ui.box(0), 'overview')

    def panel(name):
        group = style(ui.box(0), 'acrylic')
        return _pack(page, style(group, name))

    def caption(title):
        _pack(page, style(ui.label(title), 'section-heading'))

    def status(label, text):
        label.set_text(text)
        label.set_tooltip_text(text)

    hero = _pack(panel('device-card'), ui.row(0))
    illustration = _pack(hero, device_art(ui))
    model = _pack(hero, ui.box(2), True)
    model.set_valign(Gtk.Align.CENTER)
    model.set_margin_start(14)
    _pack(model, single(GLib.get_host_name() or 'This PC', 'model-name'))
    _pack(model, single(device_name(), 'os-name'))

    def device_info():
        subprocess.Popen(['/usr/bin/python3', str(Path(__file__).with_name('app.py')), '--settings', 'about'],
                         env=dict(os.environ, GDK_BACKEND='x11'))

    info = _pack(model, style(ui.button('Device information', device_info), 'device-info'))
    info.set_tooltip_text(GLib.get_os_info('PRETTY_NAME') or 'Linux')
    info.set_halign(Gtk.Align.START)
    divider = _pack(hero, Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
    divider.set_margin_top(15)
    divider.set_margin_bottom(15)
    health = _pack(hero, style(Gtk.MenuButton(), 'health'))
    health.set_tooltip_text('Review checks, temperatures, startup and service status')
    health.get_accessible().set_name('System health and details')
    heading = ui.row(10)
    health.add(heading)
    pulse = _pack(heading, ui.icons.image('health', 24))
    summary_box = _pack(heading, ui.box(2), True)
    summary_box.set_valign(Gtk.Align.CENTER)
    _pack(summary_box, style(Gtk.Label(label='System health', xalign=0), 'health-title'))
    badge = _pack(summary_box, style(Gtk.Label(label='Checking…', xalign=0), 'os-name'))

    # Keep the secondary diagnostics accessible without crowding the overview.
    popover = Gtk.Popover.new(health)
    details = ui.box(10)
    details.set_border_width(16)
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_min_content_width(340)
    scroller.set_min_content_height(350)
    scroller.add(details)
    popover.add(scroller)
    _pack(details, style(ui.label('System health'), 'subtitle'))
    score = _pack(details, ui.label('Checking your system…'))
    actions = _pack(details, ui.box(6))
    thermal = _pack(details, ui.label('Reading sensors…'))
    inventory = _pack(details, ui.label('Checking local records…'))
    _pack(details, style(ui.label('Startup'), 'subtitle'))
    timing = _pack(details, ui.label('Reading boot metrics…'))
    _pack(details, ui.button('Reliability monitor', lambda: ui.open('reliability')))
    scroller.show_all()
    health.set_popover(popover)

    caption('Live performance')
    perf = panel('performance')
    meters = {}
    for name, icon in [('CPU', 'cpu'), ('GPU', 'gpu'), ('Memory', 'memory'), ('System disk', 'storage')]:
        if meters:
            _pack(perf, Gtk.Separator())
        row = _pack(perf, style(ui.row(12), 'meter'))
        _pack(row, ui.icons.image(icon, 22))
        title = 'Storage' if name == 'System disk' else name
        _pack(row, style(Gtk.Label(label=title, xalign=0), 'meter-name'))
        bar = _pack(row, style(Gtk.ProgressBar(valign=Gtk.Align.CENTER), icon), True)
        bar.get_accessible().set_name(name)
        value = _pack(row, style(Gtk.Label(label='…', xalign=1), 'meter-value'))
        meters[name] = bar, value

    caption('Maintenance')
    protection = panel('maintenance')

    def maintenance(key, title, text, action):
        row = _pack(protection, style(ui.row(6), 'maintenance-row'))
        route = _pack(row, style(Gtk.Button(), 'route'), True)
        route.connect('clicked', lambda *_: ui.open(key))
        route.get_accessible().set_name('Open '+title)
        content = ui.row(14)
        route.add(content)
        _pack(content, ui.icons.image(key, 22))
        copy = _pack(content, ui.box(2), True)
        copy.set_valign(Gtk.Align.CENTER)
        _pack(copy, style(Gtk.Label(label=title, xalign=0), 'maintenance-title'))
        note = _pack(copy, single(text, 'maintenance-note'))
        button = _pack(row, style(ui.button(action, lambda: ui.open(key, primary=True)), 'task'))
        button.set_valign(Gtk.Align.CENTER)
        more = _pack(row, style(Gtk.Button.new_from_icon_name('go-next-symbolic', Gtk.IconSize.MENU), 'forward'))
        more.set_tooltip_text('Open '+title)
        more.get_accessible().set_name('Open '+title)
        more.connect('clicked', lambda *_: ui.open(key))
        return note

    latest = maintenance('recovery', 'Recovery Center', 'Looking up restore points…', 'Create restore point')
    _pack(protection, Gtk.Separator())
    update_note = maintenance('updates', 'Updates', 'Checking local records…', 'Check for updates')

    def adapt(_, rect):
        # Preserve readable labels before decorative artwork on small windows.
        illustration.set_visible(rect.width >= 640 and ui.window.get_style_context().has_class('midnight'))
        pulse.set_visible(rect.width >= 545)
    page.connect('size-allocate', adapt)

    def summary(data):
        failed = [(title, key) for passed, title, key in data['checks'] if not passed]
        total = len(data['checks'])
        badge.set_text('Review needed' if failed else 'All checks passed')
        if failed:
            style(badge, 'review')
        score.set_text(f'{round(100 * (total - len(failed)) / total)}%   ·   {total - len(failed)} of {total} available checks passed')
        for label, key in failed:
            _pack(actions, ui.button(label, lambda target=key: ui.open(target)))
        _pack(actions, ui.label('Checks cover disk space and restart status, plus repair and recent security inventory when available.'))
        actions.show_all()
        inventory.set_text('\n'.join([data['packages'], data['firmware'], data['backup'],
                                      'Sync services   ' + data['drives']]))
        timing.set_text(f"Boot time   {data['boot']}\nLongest activation   {data['slowest']}")
        status(update_note, data['last_check'])

    def update(result):
        if not page.get_mapped():
            return
        values, (temps, fans) = result
        lines = []
        for key, (bar, label) in meters.items():
            value, detail = values[key]
            bar.set_fraction((value or 0) / 100)
            label.set_text(f'{value}%' if value is not None else 'N/A')
            bar.get_accessible().set_description(detail)
            bar.get_parent().set_tooltip_text(detail)
            lines.append(f'{key}   {detail}')
        thermal.set_text('\n'.join(lines+[f'Peak sensors   {temps}', f'Fan speeds   {fans}']))
        timer[0] = GLib.timeout_add_seconds(4, sample)

    def sample(*_args):
        timer[0] = 0
        if page.get_mapped() and not busy[0]:
            busy[0] = True
            ui.run(lambda: (resources(), sensors()), finished)
        return False

    def finished(result):
        busy[0] = False
        update(result)

    def pause(*_args):
        if timer[0]:
            GLib.source_remove(timer[0])
            timer[0] = 0

    timer, busy = [0], [False]
    page.connect('map', sample)
    page.connect('unmap', pause)
    ui.run(dashboard, summary)
    ui.run(latest_snapshot, lambda result: status(latest, restore_label(result)))
    return page


# Categories are hints from local logs. No causal relationship is inferred.
GUIDE = {
    'Hardware': ('Review Hardware Health under Diagnostics. Export a report if the issue repeats.', None),
    'Desktop session crash': ('Compare the time with recent updates and extension changes. Check restore points before making changes.', 'recovery'),
    'Desktop shell process': ('Check whether a separate Shell session was running at this time. This record alone does not confirm a sign-out.', None),
    'Application crash': ('Check for an app update. Compare the crash time with recent package changes.', 'updates'),
    'Extension': ('Inspect the extension and compare the last known good snapshot before changing files.', 'recovery'),
    'Sleep or resume': ('Compare this event with nearby kernel errors and check device firmware.', 'updates'),
    'Driver or firmware': ('Review device updates and recent driver changes.', 'updates'),
    'Unexpected shutdown': ('Review boot and power errors. Verify that a recent desktop backup is available.', 'recovery'),
    'Resource pressure': ('Check current memory and storage use. Save work before closing demanding apps.', 'home'),
    'Update': ('Inspect the installation history and pending updates.', 'updates'),
    'System': ('Review nearby events for the same service in Event Viewer.', None),
}


def category(source, message):
    line = (source + ' ' + message).casefold()
    for label, terms in (
        ('Unexpected shutdown', ('unclean shutdown', 'unexpected shutdown', 'uncleanly shut down')),
        ('Resource pressure', ('out of memory', 'oom-kill', 'systemd-oomd', 'no space left on device', 'cpu throttled')),
        ('Application crash', ('segfault', 'segmentation fault', 'dumped core', 'systemd-coredump')),
        ('Extension', ('extension.js', 'extension error', 'gnome-shell/extension', 'js error: extension')),
        ('Sleep or resume', ('resume', 'suspend', 'hibernat', 'systemd-sleep')),
        ('Driver or firmware', ('firmware', 'fwupd', 'nvidia', 'nouveau', 'amdgpu', 'i915', 'nvrm', 'driver')),
        ('Update', ('axentra-update', 'unattended-upgrade', 'dpkg', 'apt-daily')),
    ):
        if any(term in line for term in terms):
            return label
    return 'System'


def update_events(history, apt_log):
    for record in history:
        if not isinstance(record, dict) or record.get('state') not in ('completed', 'failed', 'deferred', 'configured'):
            continue
        stamp = _stamp(record.get('time'))
        if stamp:
            yield (stamp, 'Update', 'Axentra Update', event_logs.text(record.get('message')),
                   record['state'] == 'failed')
    for block in apt_log.split('\n\n'):
        stamp = re.search(r'^Start-Date:\s*(\d{4}-\d\d-\d\d)\s+(\d\d:\d\d:\d\d)', block, re.M)
        if not stamp:
            continue
        changes = re.findall(r'^(Install|Upgrade|Downgrade|Remove|Purge|Error): (.*)', block, re.M)
        if changes:
            failed = any(key == 'Error' for key, _ in changes)
            body = '\n'.join(f'{key}: {value}' for key, value in changes)
            tag = 'Driver or firmware' if re.search(r'\b(nvidia|linux-firmware|linux-modules|mesa-|fwupd)', body, re.I) else 'Update'
            yield (' '.join(stamp.groups()), tag, 'APT', event_logs.text(body, 3600), failed)


def shell_crashes(first):
    """Find Shell exits even when noisy services fill the general error lists."""
    # Only this user's Shell journal metadata. Never open a core file or request
    # its contents, environment, command line or memory mappings.
    fields = 'MESSAGE,COREDUMP_USER_UNIT,COREDUMP_PID,COREDUMP_SIGNAL'
    argv = ['journalctl', '--no-pager', '--reverse', '--output=json', '--all', '--lines=32',
            '--output-fields=' + fields, '--since=' + first,
            'COREDUMP_EXE=/usr/bin/gnome-shell', f'COREDUMP_UID={os.getuid()}']
    data, warning = event_logs.capture(argv)
    events = {}
    for line in data.splitlines():
        rows, skipped = event_logs.parse(line)
        if skipped or not rows:
            warning = True
            continue
        row = rows[0]
        record = json.loads(line)
        unit = record.get('COREDUMP_USER_UNIT')
        session = {'org.gnome.Shell@wayland.service': 'Wayland',
                   'org.gnome.Shell@x11.service': 'X11'}.get(unit) if isinstance(unit, str) else None
        label = 'Desktop session crash' if session else 'Desktop shell process'
        source = f'Desktop shell ({session})' if session else 'Desktop shell (session unconfirmed)'
        # Inspect only the primary stack, since other threads and the list of
        # loaded libraries do not identify where the failure occurred.
        stack = row['message'].partition('Stack trace of thread ')[2].splitlines()[1:6]
        component = 'No recognized stack signature'
        if any('libatk-bridge-' in frame for frame in stack):
            component = 'Accessibility bridge in the crashing thread'
        elif stack and 'libshell-' in stack[0]:
            component = 'Desktop shell library at the top of the stack'
        signal = event_logs.text(record.get('COREDUMP_SIGNAL'), 16)
        pid = event_logs.text(record.get('COREDUMP_PID'), 16)
        detail = f'{component}\nProcess ID {pid} · Signal {signal}\nThe stack alone cannot identify the trigger.'
        events[row['id']] = (row['time'][:19], label, source, detail, True)
    return events, bool(warning or len(events) == 32)


def timeline(today=None, history=HISTORY, apt=Path('/var/log/apt/history.log')):
    today = today or date.today()
    first = (today - timedelta(days=6)).isoformat()
    records = list(update_events(_load(history, list), _read_end(apt, 1024 * 1024)))
    notes = []
    try:
        crashes, partial = shell_crashes(first)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        crashes, partial = {}, True
    if partial:
        notes.append('Partial Shell crash history')
    records.extend(crashes.values())
    hardware_seen = set()
    try:
        since = int(datetime.fromisoformat(first).timestamp())
        hardware = hardware_settings.incidents(since, 251)
        if len(hardware) > 250:
            notes.append('Partial hardware history')
        for tick, source, detail in hardware[:250]:
            stamp = datetime.fromtimestamp(tick).isoformat(' ')
            hardware_seen.add((stamp, detail))
            records.append((stamp, 'Hardware', source, detail, True))
    except (OSError, sqlite3.Error):
        notes.append('Hardware history unavailable')
    for scope in ('system', 'application'):
        argv = event_logs.command(scope, 'day', 'errors')
        argv[argv.index('--since=-24 hours')] = '--since=' + first
        try:
            data, warning = event_logs.capture(argv)
            rows, skipped = event_logs.parse(data)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            notes.append(f'{scope.title()} journal unavailable')
            continue
        if warning or skipped or len(rows) >= event_logs.LIMIT:
            notes.append(f'Partial {scope} journal')
        for row in rows:
            if row['id'] in crashes:
                continue
            if (row['time'][:19], row['message']) in hardware_seen:
                continue
            tag = category(row['source'], row['message'])
            records.append((row['time'][:19], tag, row['source'], event_logs.details(row), True))
    events = sorted((e for e in records if first <= e[0][:10] <= today.isoformat()), reverse=True)
    return today, events, ' · '.join(notes)


def reliability(ui):
    from gi.repository import Gtk
    page = ui.box()
    week = ui.card(page, 'Last seven days',
                   'Up to 250 errors per journal and 32 desktop shell crashes and 250 hardware events, plus recent updates.')
    status = _pack(week, ui.label('Reading local records…'))
    chart = _pack(week, ui.row())
    chart.set_homogeneous(True)
    panel = ui.card(page, 'Events')
    row = _pack(panel, ui.row())
    selector = _pack(row, Gtk.ComboBoxText())
    selector.get_accessible().set_name('Event type')
    selector.append_text('All events')
    for name in GUIDE:
        selector.append_text(name)
    selector.set_active(0)
    _pack(row, ui.button('Event Viewer', lambda: subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name('event_viewer.py'))])))
    listbox = _pack(panel, ui.box())
    state = dict(events=[], day=None, limit=12)

    def redraw(*_args):
        for widget in listbox.get_children():
            widget.destroy()
        name = selector.get_active_text()
        items = [row for row in state['events']
                 if (not state['day'] or row[0][:10] == state['day'])
                 and (not selector.get_active() or row[1] == name)]
        _pack(listbox, ui.label(f"{state['day'] or 'All days'}   ·   {len(items)} records"))
        for stamp, tag, source, text, error in items[:state['limit']]:
            heading = f"{stamp[5:16]}    {'Error' if error else 'Change'}   ·   {tag}"
            expander = _pack(listbox, Gtk.Expander(label=heading))
            box = ui.box()
            expander.add(box)
            _pack(box, ui.label(f'{source[:80]}   ·   {stamp}'))
            _pack(box, ui.label(text[:1600]))
            advice, page_name = GUIDE[tag]
            _pack(box, ui.label(advice))
            if page_name:
                _pack(box, ui.button('Review ' + {'updates': 'updates', 'recovery': 'recovery', 'home': 'performance'}[page_name],
                                     lambda key=page_name: ui.open(key)))
        if len(items) > state['limit']:
            _pack(listbox, ui.button('Show more', more))
        listbox.show_all()

    def more():
        state['limit'] += 12
        redraw()

    def filter_day(day):
        state.update(day=day, limit=12)
        redraw()

    def render(result):
        today, events, note = result
        state.update(events=events)
        counts = Counter(row[0][:10] for row in events if row[-1])
        status.set_text(f'{sum(counts.values())} recorded errors' + ('   ·   ' + note if note else ''))
        for index in range(6, -1, -1):
            day = today - timedelta(days=index)
            value = counts[day.isoformat()]
            button = ui.button(f"{day.strftime('%a')}\n{value}", lambda d=day: filter_day(d.isoformat()))
            button.set_tooltip_text(f'{day.isoformat()} · {value} recorded errors')
            column = _pack(chart, ui.box(4), True)
            _pack(column, button)
            graph = _pack(column, Gtk.ProgressBar(orientation=Gtk.Orientation.VERTICAL,
                                                  inverted=True, halign=Gtk.Align.CENTER))
            graph.get_accessible().set_name(button.get_tooltip_text())
            graph.set_size_request(8, 44)
            graph.set_fraction(value / max(1, max(counts.values(), default=0)))
        _pack(row, ui.button('All days', lambda: filter_day(None)))
        week.show_all()
        row.show_all()
        redraw()

    selector.connect('changed', redraw)
    ui.run(timeline, render)
    return page
