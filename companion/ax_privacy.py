"""Local privacy overview. Never persist journal, media or hardware observations."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from gi.repository import Gio, GLib

import event_logs


def _text(path):
    try:
        with path.open(errors='replace') as source:
            return source.read(16384)
    except OSError:
        return None


def _command(*args):
    """Bound running time and output, including an oversized PipeWire graph."""
    if not shutil.which(args[0]):
        return None
    try:
        data, warning = event_logs.capture(list(args), timeout=3, limit=8 * 1024 * 1024)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return None
    return None if warning else data.decode('utf-8', 'replace')


def _clean(value):
    return ' '.join(''.join(c for c in str(value) if c.isprintable()).split())[:72]


def media_activity(raw):
    """Only count running capture clients. Source nodes can serve output monitors."""
    clients = {'Audio': set(), 'Video': set()}
    try:
        graph = json.loads(raw)
        if not isinstance(graph, list):
            return None
        for node in graph:
            if node.get('type') != 'PipeWire:Interface:Node':
                continue
            info = node.get('info') or {}
            props = info.get('props') or {}
            stream = props.get('media.class')
            if info.get('state') != 'running' or stream not in ('Stream/Input/Audio', 'Stream/Input/Video'):
                continue
            name = _clean(props.get('application.name') or props.get('node.name') or '')
            clients[stream.split('/')[-1]].add(name or 'Unnamed client')
    except (AttributeError, ValueError, TypeError):
        return None
    return clients


def media_summary():
    clients = media_activity(_command('pw-dump'))
    schema = Gio.SettingsSchemaSource.get_default()
    spec = schema.lookup('org.gnome.desktop.privacy', True) if schema else None
    settings = Gio.Settings.new_full(spec, None, None) if spec else None
    lines = []
    for kind, device in [('Audio', 'Microphone'), ('Video', 'Camera')]:
        key = 'disable-' + device.lower()
        policy = 'policy unavailable'
        if spec and spec.has_key(key):
            policy = 'blocked in GNOME' if settings.get_boolean(key) else 'allowed in GNOME'
        if clients is None:
            detail = 'PipeWire status unavailable'
        else:
            names = sorted(clients[kind])
            detail = ', '.join(names[:4]) or 'no active capture stream reported'
            if len(names) > 4:
                detail += f' and {len(names) - 4} more'
        lines.append(f'{device}   ·   {policy}\n{kind} input   ·   {detail}')
    return '\n'.join(lines)


def storage_layers(raw, home):
    """Follow all reported paths to the deepest mount covering system and home."""
    try:
        devices = json.loads(raw)['blockdevices']
        paths = {}
        def visit(node, encrypted=False):
            encrypted = encrypted or node.get('type') == 'crypt' or node.get('fstype') == 'crypto_LUKS'
            for mount in node.get('mountpoints') or ():
                if isinstance(mount, str) and mount.startswith('/'):
                    paths.setdefault(Path(mount), set()).add(encrypted)
            for child in node.get('children') or ():
                visit(child, encrypted)
        for node in devices:
            visit(node)
    except (AttributeError, ValueError, TypeError, KeyError, RecursionError):
        return 'Block device information unavailable'
    lines = []
    for label, directory in [('System', Path('/')), ('Home', Path(home))]:
        mount = next((p for p in [directory, *directory.parents] if p in paths), None)
        levels = paths.get(mount, set())
        if not levels:
            result = 'backing device unknown'
        elif levels == {True}:
            result = 'encryption layer detected'
        elif levels == {False}:
            result = 'no encryption layer reported by lsblk'
        else:
            result = 'mixed backing devices, inspect in Disks'
        lines.append(f'{label}   ·   {result}')
    return '\n'.join(lines)


def firewall(conf, service):
    flag = re.search(r'^\s*ENABLED\s*=\s*(yes|no)\s*$', conf or '', re.M | re.I)
    boot = {'yes': 'enabled', 'no': 'disabled'}.get(flag[1].lower() if flag else '', 'unknown')
    state = dict(row.split('=', 1) for row in (service or '').splitlines() if '=' in row)
    active = state.get('ActiveState') if state.get('LoadState') == 'loaded' else None
    return f'UFW at startup   ·   {boot}\nUFW service   ·   {active or "unavailable"}'


def usb_overview(root=Path('/sys/bus/usb/devices'), pam=Path('/etc/pam.d')):
    try:
        devices = [p for p in root.iterdir() if ':' not in p.name and not p.name.startswith('usb')]
        vendors = [(_text(p/'idVendor') or '').strip().lower() for p in devices]
        products = [_clean(_text(p/'product') or 'USB device') for p in devices]
        connected = f'{len(devices)} devices and external hubs'
        if products:
            connected += '\n' + ', '.join(sorted(products)[:8])
        keys = f'{vendors.count("1050")} Yubico USB devices reported'
    except OSError:
        connected = keys = 'USB inventory unavailable'
    states = []
    for name, rule in [('Sign-in', 'gdm-password'), ('sudo', 'sudo'), ('Admin dialogs', 'polkit-1')]:
        data = _text(pam/rule)
        configured = any(re.search(r'\bpam_u2f\.so\b', line.partition('#')[0])
                         for line in (data or '').splitlines())
        status = 'unknown' if data is None else ('present' if configured else 'not found')
        states.append(f'{name} {status}')
    return connected, keys + '\nDirect PAM U2F rules   ·   ' + ', '.join(states)


_SEARCHES = {
    'usb': (['_TRANSPORT=kernel'], r'usb [0-9.-]+: (Product: |USB disconnect|new .*USB device number)'),
    'auth': ([], r'pam_[a-z0-9_]+\([^)]*\): (authentication failure|session opened|session closed)'),
}


def event_summary(kind, row):
    """Omit account names, addresses, command lines, serial numbers and raw messages."""
    msg = row['message']
    if kind == 'usb':
        if ': Product: ' in msg:
            return _clean(msg.split(': Product: ', 1)[1])
        if 'USB disconnect' in msg:
            return 'USB disconnected'
        if 'USB device number' in msg:
            return 'USB connected'
    else:
        m = re.search(r'pam_\w+\(([\w-]+):\w+\): (authentication failure|session opened|session closed)', msg)
        if m:
            return f'{m[1][:32]}   ·   {m[2]}'
    return None


def history(kind):
    filters, pattern = _SEARCHES[kind]
    args = ['journalctl', '--system', '--since=-24 hours', '--output=json', '--no-pager',
            '--output-fields=MESSAGE,__REALTIME_TIMESTAMP', '--lines=30', '--reverse',
            '--grep=' + pattern, *filters]
    raw = _command(*args)
    if raw is None:
        # journalctl --grep can return 1 when there are no matches.
        return 'No readable matches. Journal access may be restricted.'
    rows, _ = event_logs.parse(raw.encode())
    lines = []
    for row in rows:
        detail = event_summary(kind, row)
        if detail:
            lines.append(f'{row["time"][5:16]}   ·   {detail}')
    return '\n'.join(lines[:7]) or 'No matching events in the accessible journal.'


def face_status(pam=Path('/etc/pam.d')):
    """Describe visible PAM wiring. Never touch cameras, templates or secrets."""
    lines = []
    for service, title in (('gdm-password', 'Sign-in and unlock'), ('polkit-1', 'Graphical administration'),
                           ('sudo', 'Terminal sudo'), ('common-auth', 'Shared authentication')):
        raw = _text(pam/service)
        if raw is None:
            result = 'unavailable'
        elif any(re.match(r'^\s*auth\s+.*?(?:/|\s)pam_howdy\.so(?:\s|$)', line.partition('#')[0])
                 for line in raw.splitlines()):
            result = 'direct Howdy rule'
        else:
            result = 'no direct Howdy rule'
        lines.append(f'{title}   ·   {result}')
    return '\n'.join(lines)


def overview():
    service = _command('systemctl', 'show', '-p', 'LoadState', '-p', 'ActiveState', 'ufw.service')
    disks = _command('lsblk', '--json', '--tree', '--output', 'TYPE,MOUNTPOINTS,FSTYPE')
    usb, key = usb_overview()
    return {'disk': storage_layers(disks, Path.home()), 'keys': key, 'face': face_status(),
            'firewall': firewall(_text(Path('/etc/ufw/ufw.conf')), service),
            'auth': history('auth'), 'usb': usb + '\n\n' + history('usb')}


def launch(ui, *args):
    try:
        subprocess.Popen(list(args), stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        ui.notify(f'Unable to open {args[0]}. Check whether it is installed.')


def manage_key(ui):
    for name in ('yubico-authenticator', 'ykman-gui'):
        if shutil.which(name):
            launch(ui, name)
            return
    app = Gio.DesktopAppInfo.new('com.yubico.yubioath.desktop')
    if app:
        try:
            app.launch([], None)
        except GLib.Error:
            ui.notify('Unable to launch Yubico Authenticator.')
    elif ui.confirm('Get Yubico Authenticator?', 'Open the Yubico download page in your browser?'):
        launch(ui, 'xdg-open', 'https://www.yubico.com/products/yubico-authenticator/')


def build(ui):
    root = ui.box()
    labels = {}
    alive = True

    def section(key, title, help_text, actions):
        card = ui.card(root, title, help_text)
        if key:
            labels[key] = ui.label('Checking…')
            card.pack_start(labels[key], False, False, 0)
        buttons = ui.row()
        for name, action in actions:
            buttons.pack_start(ui.button(name, action), False, False, 0)
        card.pack_start(buttons, False, False, 0)

    def panel(name, *parts):
        return name, lambda: launch(ui, 'gnome-control-center', *parts)

    section('media', 'Camera and microphone',
            'Live PipeWire streams can include screen and system audio capture. Direct device access may be invisible.',
            [panel('Privacy controls', 'privacy'), panel('App permissions', 'applications')])
    section('firewall', 'Firewall', 'Open the firewall to inspect current rules. Startup status alone cannot verify them.',
            [('Open firewall', lambda: launch(ui, 'gufw'))])
    section('disk', 'Disk encryption', 'Checks visible block device layers. File and hardware encryption may be invisible.',
            [('Open Disks', lambda: launch(ui, 'gnome-disks'))])
    section('keys', 'YubiKey', 'Presence and sign-in configuration only. No key is challenged.',
            [('Manage keys', lambda: manage_key(ui)), panel('User accounts', 'system', 'users')])
    section('face', 'Face authentication',
            'Shows direct sign-in rules. Enrollment, identity matches and inherited policy are not checked.',
            [('User accounts', lambda: launch(ui, 'gnome-control-center', 'system', 'users'))])
    section('auth', 'Sign-in activity', 'Latest visible PAM events in the past 24 hours, including admin sessions.',
            [('Event Viewer', lambda: launch(ui, sys.executable, str(Path(__file__).with_name('event_viewer.py'))))])
    section('usb', 'USB devices', 'Connected now and recent kernel events from the past 24 hours.',
            [('Device Manager', lambda: launch(ui, sys.executable, str(Path(__file__).with_name('device_manager.py'))))])
    section(None, 'Clipboard', 'Review local history and expiration settings.',
            [('Clipboard controls', lambda: ui.open('tools'))])

    def update(values):
        if alive:
            for key, text in values.items():
                labels[key].set_text(text)

    def sample():
        if alive and root.get_mapped():
            ui.run(media_summary, lambda text: update({'media': text}))
        return alive

    def stop(*_):
        nonlocal alive
        alive = False
        GLib.source_remove(timer)

    timer = GLib.timeout_add_seconds(8, sample)
    root.connect('destroy', stop)
    ui.run(media_summary, lambda text: update({'media': text}))
    ui.run(overview, update)
    return root
