"""Desktop profile preferences and explicit, rollback-safe activation."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from contextlib import contextmanager

from gi.repository import Gio, GLib

CONFIG = Path(os.environ.get('ZORIN11_CONFIG_DIR', str(Path.home()/'.config/zorin11-hub')))
PRIVATE = CONFIG/'profile-hide-recents'
STATE = CONFIG/'profile-state.json'
RULES = CONFIG/'profile-rules.json'
POWER = 'org.gnome.settings-daemon.plugins.power'
THUMBNAILS = 'zorin11-thumbnail-cache.timer'
KEYS = {
    'banners': ('org.gnome.desktop.notifications', 'show-banners'),
    'lock': ('org.gnome.desktop.notifications', 'show-in-lock-screen'),
    'icons': ('org.gnome.shell.extensions.zorin11-desktop', 'show-icons'),
    'animations': ('org.gnome.desktop.interface', 'enable-animations'),
    'sounds': ('org.gnome.desktop.sound', 'event-sounds'),
    'idle': ('org.gnome.desktop.session', 'idle-delay'),
    'sleep-ac': (POWER, 'sleep-inactive-ac-timeout'),
    'sleep-battery': (POWER, 'sleep-inactive-battery-timeout'),
    'dim': (POWER, 'idle-dim'),
    'idle-brightness': (POWER, 'idle-brightness'),
}
LABELS = {
    'banners': 'Notification banners', 'lock': 'Lock screen notifications',
    'icons': 'Desktop icons', 'animations': 'Animations', 'sounds': 'Event sounds',
    'idle': 'Blank screen after (seconds)', 'dim': 'Dim when idle',
    'sleep-ac': 'Automatic sleep on AC (seconds)', 'sleep-battery': 'Automatic sleep on battery (seconds)',
    'idle-brightness': 'Idle brightness (%)', 'power': 'Power mode',
    'eq': 'Playback equalizer', 'private': 'Hide recent items in the companion',
    'thumbnails': 'Scheduled photo previews for this session',
}
PROFILES = {
    'Work': {'banners': True, 'power': 'balanced'},
    'Gaming': {'banners': False, 'power': 'performance', 'animations': False, 'sounds': False, 'eq': 'gaming', 'thumbnails': False},
    'Media': {'banners': False, 'sounds': False, 'dim': True, 'eq': 'movies'},
    'Presentation': {'banners': False, 'lock': False, 'private': True, 'icons': False, 'dim': False,
                     'sleep-ac': 0, 'sleep-battery': 0},
    'Battery': {'power': 'power-saver', 'animations': False, 'dim': True, 'idle-brightness': 20, 'idle': 180, 'thumbnails': False},
    'Privacy': {'banners': False, 'lock': False, 'private': True, 'icons': False},
}


def watch_privacy(hub):
    """Hide recents at presentation time. Do not erase history or stop collection."""
    from gnome_bridge import active
    if not active():
        return
    hub.profile_private = PRIVATE.is_file()

    def changed(*_):
        value = PRIVATE.is_file()
        if hub.profile_private != value:
            hub.profile_private = value
            hub.refresh_recent_documents(invalidate=True)
            hub.broadcast()

    try:
        monitor = Gio.File.new_for_path(str(PRIVATE)).monitor_file(Gio.FileMonitorFlags.NONE, None)
        monitor.connect('changed', changed)
        hub.connect('shutdown', lambda *_: monitor.cancel())
        if RULES.is_file() and load(RULES, {}):
            start_watcher()
    except (OSError, GLib.Error, ValueError) as exc:
        print('Profile watcher unavailable:', exc, file=sys.stderr)


def restore_layout(hub, ident):
    from layout_startup import locked
    saved = hub.multitasking.saved_groups
    if locked() or not any(r['id'] == ident and r.get('kind') == 'layout' for r in saved.store.groups):
        return 1
    saved.restore(ident, hub.multitasking.layout_startup.notify)
    return 0


def layouts():
    from saved_groups import Recipes
    return {r['id']: r['name'] for r in Recipes(CONFIG/'snap-groups.json').groups if r.get('kind') == 'layout'}


def request_layout(ident):
    if ident not in layouts():
        raise ValueError('The saved layout is no longer available.')
    subprocess.run(['/usr/bin/python3', str(Path(__file__).with_name('app.py')), '--profile-layout', ident],
                   env=dict(os.environ, GDK_BACKEND='x11'), timeout=8, check=True)


def load(path, fallback):
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return fallback
    if not isinstance(data, dict):
        raise ValueError('Invalid profile file: '+path.name)
    return data


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def lock(name):
    CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (CONFIG/name).open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def start_watcher():
    Gio.Subprocess.new(['/usr/bin/python3', str(Path(__file__).with_name('ax_profiles_watch.py'))],
                       Gio.SubprocessFlags.NONE)


def settings(key):
    schema, field = KEYS[key]
    source = Gio.SettingsSchemaSource.get_default()
    if key == 'icons':
        folder = Path(GLib.get_user_data_dir())/'gnome-shell/extensions/zorin11-desktop@zorin-os-fixes/schemas'
        if (folder/'gschemas.compiled').is_file():
            source = Gio.SettingsSchemaSource.new_from_directory(str(folder), source, False)
    spec = source.lookup(schema, True)
    if not spec or not spec.get_path() or not spec.has_key(field):
        return None
    obj = Gio.Settings.new_full(spec, None, None)
    return obj if obj.is_writable(field) else None


def read(key, desired=None):
    if key == 'thumbnails':
        try:
            status = subprocess.run(['systemctl', '--user', 'show', THUMBNAILS,
                                     '-p', 'ActiveState', '-p', 'LoadState'],
                                    text=True, timeout=3, capture_output=True, check=True)
            state = dict(line.split('=', 1) for line in status.stdout.splitlines() if '=' in line)
            if state.get('LoadState') == 'loaded':
                return {'active': True, 'inactive': False}.get(state.get('ActiveState'))
        except (OSError, subprocess.SubprocessError):
            pass
        return None
    if key == 'private':
        return PRIVATE.is_file()
    if key == 'eq':
        import audio_effects
        return audio_effects.selection() if audio_effects.available() else None
    if key == 'power':
        import hardware_controls
        info = hardware_controls.power_snapshot()
        supported = {p['id'] for p in info['powerProfiles']}
        if (desired is None or desired in supported) and info['powerProfile'] in supported:
            return info['powerProfile']
        return None
    obj = settings(key)
    return obj.get_value(KEYS[key][1]).unpack() if obj else None


def write(key, value):
    if key == 'thumbnails':
        subprocess.run(['systemctl', '--user', 'start' if value else 'stop', THUMBNAILS],
                       timeout=10, capture_output=True, check=True)
    elif key == 'private':
        if value:
            save(PRIVATE, {'hidden': True})
        else:
            PRIVATE.unlink(missing_ok=True)
    elif key == 'eq':
        import audio_effects
        audio_effects.configure(value)
    elif key == 'power':
        import hardware_controls
        # Use the native service without replacing Quick Settings' previous-profile
        # record. This transaction maintains its own undo journal.
        with hardware_controls.POWER_LOCK, hardware_controls.connection() as bus:
            interface, props, data = hardware_controls.power_service(bus)
            if value not in hardware_controls.PROFILE_NAMES or not any(
                    item.get('Profile') == value for item in data.get('Profiles', [])):
                raise ValueError('Power mode unavailable')
            if value == 'performance' and data.get('PerformanceInhibited'):
                raise ValueError('Performance mode is temporarily unavailable.')
            props.Set(interface, 'ActiveProfile', hardware_controls.dbus.String(value), timeout=5)
            hardware_controls.wait_property(props, interface, 'ActiveProfile', value)
    else:
        settings_obj = settings(key)
        field = KEYS[key][1]
        if not settings_obj:
            raise RuntimeError('Setting unavailable: '+LABELS[key])
        variant = GLib.Variant(settings_obj.get_value(field).get_type_string(), value)
        if not settings_obj.props.settings_schema.get_key(field).range_check(variant) or not settings_obj.set_value(field, variant):
            raise RuntimeError('Could not change '+LABELS[key])
        Gio.Settings.sync()


def plan(profile, previous, reader):
    """Keep the pre-profile baseline across switches. Release manual overrides."""
    requested = PROFILES[profile] if profile else {}
    owned = previous.get('owned', {})
    edits, retained, skipped = {}, {}, []
    for key in dict.fromkeys([*requested, *owned]):
        if key not in LABELS:
            raise ValueError('Unknown profile preference')
        target = requested[key] if key in requested else owned[key][0]
        current = reader(key, target)
        if current is None:
            if key in owned:
                retained[key] = owned[key]
            skipped.append(LABELS[key]+' unavailable')
            continue
        baseline = current
        if key in owned:
            baseline, applied = owned[key]
            if current != applied:
                skipped.append(LABELS[key]+' kept your newer change')
                continue
        if key in ('idle', 'idle-brightness') and key in requested and current > 0:
            target = min(current, target)
        if target != current:
            edits[key] = [current, target]
        if target != baseline:
            retained[key] = [baseline, target]
    return dict(profile=profile, previous=previous, edits=edits, owned=retained, skipped=skipped)


def preview(profile):
    return plan(profile, load(STATE, {}), read)


def rollback(pending):
    failed = []
    for key, (old, desired) in reversed(list(pending.items())):
        try:
            current = read(key)
            if current is None:
                failed.append(key)
            elif current == desired:
                write(key, old)
                if read(key) != old:
                    failed.append(key)
        except Exception:
            failed.append(key)
    return failed


def commit(proposal):
    """Save an interruption journal before any action. Recover on explicit retry."""
    previous = proposal['previous']
    changes = proposal['edits']
    attempted = {}
    try:
        for key, (old, desired) in changes.items():
            if read(key) != old:
                raise RuntimeError('Settings changed. Preview again.')
            attempted[key] = [old, desired]
            save(STATE, dict(previous, interrupted=attempted))
            write(key, desired)
            if read(key) != desired:
                raise RuntimeError('Could not verify '+LABELS[key])
        save(STATE, dict(profile=proposal['profile'], owned=proposal['owned']))
    except Exception as error:
        failed = rollback(attempted)
        if failed:
            raise RuntimeError('Partial rollback. Retry recovery in Profiles: '+', '.join(failed)) from error
        save(STATE, previous)
        raise


def activate(proposal, rules=None):
    with lock('profile-switch.lock'):
        if rules is not None and rules != load(RULES, {}):
            raise RuntimeError('Rules changed. Automatic switch cancelled.')
        if 'interrupted' in proposal['previous']:
            raise RuntimeError('Recover the interrupted change first.')
        if proposal != preview(proposal['profile']):
            raise RuntimeError('Profile or desktop settings changed. Preview again.')
        commit(proposal)
    return proposal


def recover():
    with lock('profile-switch.lock'):
        data = load(STATE, {})
        failed = rollback(data.pop('interrupted', {}))
        if failed:
            raise RuntimeError('Still unavailable: '+', '.join(failed))
        save(STATE, data)
