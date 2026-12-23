"""Windows 11-inspired appearance using Zorin's existing GNOME extensions."""
import json
import os
from pathlib import Path
import tempfile

BACKUP = Path.home() / '.config/zorin11-gnome/integration-backup.json'
TASKBAR = 'org.gnome.shell.extensions.zorin-taskbar'
LAYOUT = ('panel-positions', 'panel-sizes', 'panel-element-positions')
# Zorin's window suggestions, which our extension switches on where nobody has chosen.
SUGGESTIONS = ('org.gnome.shell.extensions.zorin-tiling-shell', 'enable-snap-assistant-windows-suggestions')
# What an install switches on, and undo off again: ours, and Zorin's own Jelly Mode.
EXTENSIONS = tuple(f'zorin11{part}@zorin-os-fixes' for part in ('', '-desktop', '-motion', '-lockscreen', '-glass', '-audio'))
JELLY = 'zorin-window-move-effect@zorinos.com'
# Pinned apps an install swaps for their Windows 11 counterparts.
PINS = {'org.gnome.Nautilus.desktop': 'zorin11-explorer.desktop',
        'org.gnome.SystemMonitor.desktop': 'io.missioncenter.MissionCenter.desktop'}
REQUIRED_EXTENSIONS = (
    'zorin-taskbar@zorinos.com',
    'zorin-menu@zorinos.com',
    'user-theme@gnome-shell-extensions.gcampax.github.com',
)


def bindings():
    from gi.repository import Gio, GLib
    return Gio, GLib


def monitor_ids():
    """Use connector/serial identities understood by Zorin Taskbar."""
    Gio, GLib = bindings()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    result = bus.call_sync(
        'org.gnome.Mutter.DisplayConfig', '/org/gnome/Mutter/DisplayConfig',
        'org.gnome.Mutter.DisplayConfig', 'GetCurrentState', None, None,
        Gio.DBusCallFlags.NONE, 5000, None).unpack()
    ids=[]
    for index,logical in enumerate(result[2]):
        connector,vendor,product,serial=logical[5][0]
        ident=f'{vendor}-{serial}' if vendor and serial else str(index)
        if ident in ids:ident=connector if connector not in ids else str(index)
        ids.append(ident)
    return ids


def appearance(monitors):
    center = ['leftBox', 'showAppsButton', 'activitiesButton', 'taskbar']
    right = ['centerBox', 'rightBox', 'systemMenu', 'dateMenu', 'desktopButton']
    positions = [dict(element=name, visible=name not in ('showAppsButton','activitiesButton'),
                      position='centerMonitor' if name in center else 'stackedBR')
                 for name in center + right]
    return {
        'org.gnome.desktop.interface': {
            'gtk-theme': 'ZorinBlue-Dark', 'color-scheme': 'prefer-dark',
            'icon-theme': 'Win11-dark'},
        'org.gnome.desktop.wm.preferences': {
            'button-layout': 'appmenu:minimize,maximize,close'},
        'org.gnome.shell.extensions.user-theme': {'name': 'ZorinBlue-Dark'},
        'com.zorin.desktop.auto-theme': {'enabled': False},
        TASKBAR: {
            'panel-position': 'BOTTOM', 'panel-size': 48, 'panel-margin': 0,
            'panel-positions': json.dumps({m: 'BOTTOM' for m in monitors}),
            'panel-sizes': json.dumps({m: 48 for m in monitors}),
            'panel-element-positions': json.dumps({m: positions for m in monitors}),
            'group-apps': True, 'dot-style-focused': 'METRO',
            'dot-style-unfocused': 'DOTS', 'global-border-radius': 6,
            'progress-show-count': True, 'progress-show-bar': True,
            'show-showdesktop-icon': False, 'showdesktop-button-width': 8,
            'show-showdesktop-hover': True,
            'trans-use-custom-opacity': True, 'trans-panel-opacity': 0.95},
        'org.gnome.shell.extensions.zorin-menu': {'super-hotkey': True},
    }


def plan(changes):
    """Validate every setting before writing any desktop configuration."""
    Gio, GLib = bindings()
    source = Gio.SettingsSchemaSource.get_default()
    records = []
    for schema, values in changes.items():
        spec = source.lookup(schema, True)
        if spec is None:
            raise RuntimeError(f'Missing Zorin GNOME settings schema: {schema}')
        settings = Gio.Settings.new(schema)
        for key, value in values.items():
            if not spec.has_key(key) or not settings.is_writable(key):
                raise RuntimeError(f'Missing or locked setting: {schema} {key}')
            old = settings.get_value(key)
            new = GLib.Variant(old.get_type_string(), value)
            if not spec.get_key(key).range_check(new):
                raise RuntimeError(f'Unsupported setting value: {schema} {key}')
            records.append(dict(schema=schema, key=key, old=old.print_(True),
                                new=new.print_(True)))
    return records


def check():
    if os.geteuid() == 0:
        raise RuntimeError('Run as your desktop user, without sudo.')
    if 'GNOME' not in os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':'):
        raise RuntimeError('Run inside your Zorin GNOME desktop session.')
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    if release.get('ID', '').strip('"') != 'zorin' or release.get('VERSION_ID', '').strip('"') != '18':
        raise RuntimeError('The GNOME adaptation supports Zorin OS 18.')
    Gio, GLib = bindings()
    shell = Gio.Settings.new('org.gnome.shell')
    enabled = shell.get_strv('enabled-extensions')
    disabled = shell.get_strv('disabled-extensions')
    missing = [name for name in REQUIRED_EXTENSIONS if name not in enabled or name in disabled]
    if shell.get_boolean('disable-user-extensions') or missing:
        raise RuntimeError('Enable Zorin Taskbar, Zorin Menu and User Themes in Extensions before installing.')
    for path in ('/usr/share/themes/ZorinBlue-Dark', '/usr/share/gnome-shell/theme/ZorinBlue-Dark'):
        if not Path(path).is_dir():
            raise RuntimeError(f'Missing standard Zorin theme: {path}')
    import gi,importlib.util,shutil
    for name,version in [('Gtk','3.0'),('WebKit2','4.1'),('Wnck','3.0'),('Atspi','2.0'),('Gdm','1.0')]:gi.require_version(name,version)
    missing=[name for name in ('dbus','cairo','PIL') if importlib.util.find_spec(name) is None]
    missing += [name for name in ('gjs','glib-compile-schemas','update-desktop-database','git','flatpak','pactl','nmcli','Xwayland') if not shutil.which(name)]
    import subprocess
    if shutil.which('flatpak') and subprocess.run(['flatpak','info','io.missioncenter.MissionCenter'],capture_output=True).returncode:
        missing.append('Mission Center (Flatpak)')
    missing += build_tools_missing()
    if missing:raise RuntimeError('Missing dependencies: '+', '.join(missing)+'. Run ./install-system-deps.sh')
    changes=appearance(monitor_ids())
    # Preserve settings for disconnected monitors, while overriding connected ones.
    for key in LAYOUT:
        old=json.loads(Gio.Settings.new(TASKBAR).get_string(key))
        new=json.loads(changes[TASKBAR][key])
        # Updates keep each taskbar's icon size, position and layout, and only add new monitors.
        if completed():new.update(old)
        old.update(new);changes[TASKBAR][key]=json.dumps(old)
    monitors={(TASKBAR,key) for key in LAYOUT}
    records = plan(changes)
    kept = keep_choices(records)
    records = [r for r in records if r in kept or (r['schema'],r['key']) in monitors]
    if not BACKUP.exists():records += chosen_suggestions()
    print('Ready: Zorin 18 GNOME, existing taskbar/menu, dark theme; X11 or Wayland.')
    return records


def chosen_suggestions():
    """A record of Zorin's window suggestions, if they have been set by hand or by our extension.

    Only written down before the first install, when it can't have been ours yet. Without a record,
    which includes everything installed by earlier versions, undo takes "on" for ours."""
    Gio, _ = bindings()
    schema, key = SUGGESTIONS
    spec = Gio.SettingsSchemaSource.get_default().lookup(schema, True)
    settings = Gio.Settings.new(schema) if spec and spec.has_key(key) else None
    value = settings.get_user_value(key) if settings and settings.is_writable(key) else None
    return [] if value is None else [dict(schema=schema, key=key, old=value.print_(True), new=value.print_(True))]


def journal(path=BACKUP):
    try:
        return {(r['schema'], r['key']): r for r in json.loads(path.read_text())}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def completed(path=BACKUP):
    """True once an install has finished: its very last step records these shortcuts."""
    return ('org.gnome.shell.keybindings', 'toggle-application-view') in journal(path)


def keep_choices(records, path=BACKUP):
    """On an update, leave settings that were changed after the last install alone."""
    # After an interrupted install, a different value was never applied rather than chosen.
    previous = journal(path) if completed(path) else {}
    return [item for item in records
            if (item['schema'], item['key']) not in previous
            or previous[item['schema'], item['key']].get('pending')
            or item['old'] == previous[item['schema'], item['key']]['new']]


def build_tools_missing():
    """Everything install needs after the settings are applied is checked before."""
    import importlib.util, shutil, subprocess
    missing = []
    if not (shutil.which('cargo') or (Path.home()/'.cargo/bin/cargo').is_file()):
        missing.append('cargo')
    if not shutil.which('cc'):
        missing.append('build-essential')
    if not shutil.which('pkg-config'):
        missing.append('pkg-config')
    elif subprocess.run(['pkg-config', '--exists', 'gtk+-3.0'], capture_output=True).returncode:
        missing.append('libgtk-3-dev')
    if importlib.util.find_spec('ensurepip') is None:
        missing.append('python3-venv')
    return missing


def save(records, path=BACKUP):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.backup-')
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(records, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def merge_original(records, previous):
    original = {(r['schema'], r['key']): r for r in previous}
    merged = dict(original)
    for item in records:
        identity = item['schema'], item['key']
        merged[identity] = dict(item, old=original.get(identity, item)['old'])
        if original.get(identity, {}).get('pending') and 'pending' not in item:
            merged[identity]['pending'] = True
    return list(merged.values())


def write(values):
    """Change many settings, given as (schema, key, value), with as few announcements as possible.

    GNOME Shell can freeze for good if a setting is announced at the very moment it throws away old
    settings objects, which it does while the taskbar rebuilds itself. So each schema is announced
    once and not key by key, and the taskbar comes last. Returns what could not be set."""
    Gio, _ = bindings()
    schemas, refused = {}, []
    for schema, key, value in values:
        schemas.setdefault(schema, []).append((key, value))
    for schema in sorted(schemas, key=lambda name: name == TASKBAR):
        settings = Gio.Settings.new(schema)
        settings.delay()
        refused += [(schema, key) for key, value in schemas[schema] if not settings.set_value(key, value)]
        settings.apply()
    Gio.Settings.sync()
    return refused


def install(records, path=BACKUP):
    Gio, GLib = bindings()
    previous = json.loads(path.read_text()) if path.exists() else []
    # Marked until they are applied, so a retry doesn't mistake them for the user's own choices.
    save(merge_original([dict(item, pending=True) for item in records], previous), path)
    refused = write([(r['schema'], r['key'], GLib.Variant.parse(None, r['new'], None, None)) for r in records])
    if refused:
        raise RuntimeError(f"Could not apply {refused[0][1]}; recovery record: {path}")
    for item in records:
        actual = Gio.Settings.new(item['schema']).get_value(item['key']).print_(True)
        if actual != item['new']:
            raise RuntimeError(f"Setting did not persist: {item['key']}")
    save(merge_original([dict(item, pending=False) for item in records], json.loads(path.read_text())), path)
    print(f'Applied and verified {len(records)} settings. Recovery record: {path}')
    print('GNOME appearance settings applied.')


# People change the next four kinds of settings too, so undo only takes our own part out of them.
# An update writes them down as it finds them, which makes the user's changes part of a record's
# "new". Only "old", from before the first install, shows what was there without us.

def without_ours(item, current):
    """An extension list as it is now, without the ones an install switched on."""
    old, kept = strings(item['old']), [name for name in current if name not in EXTENSIONS]
    if item['key'] == 'disabled-extensions':
        return kept + [JELLY] * (JELLY in old and JELLY not in kept)
    return [name for name in kept if name != JELLY or name in old]


def own_pins(item, current):
    """The pinned apps as they are now, with the ones an install swapped put back."""
    old, before = strings(item['old']), {ours: [theirs] for theirs, ours in PINS.items()}
    # Our Explorer is gone after undo. Mission Center is an app of its own, so it goes only
    # where it took System Monitor's place, and not if it was pinned as well.
    mission = PINS['org.gnome.SystemMonitor.desktop']
    if 'org.gnome.SystemMonitor.desktop' not in old:
        del before[mission]
    elif mission in old:
        before[mission].append(mission)
    return list(dict.fromkeys(pin for name in current for pin in before.get(name, [name])))


def own_layout(item, current):
    """The taskbar layout as it is now, with ours replaced by what each display had before.

    Compares contents, because the taskbar writes these texts its own way at sign-in. If
    appearance() ever gets another layout, this has to recognise the present one as well."""
    text = strings(item['old'])
    old = json.loads(text)
    ours = lambda display: json.loads(appearance([display])[TASKBAR][item['key']])[display]
    theirs = {display: value for display, value in json.loads(current).items() if value not in (ours(display), old.get(display))}
    if theirs:
        print('Preserving later change:', item['key'])
    return json.dumps({**old, **theirs}) if theirs else text


def own_menu(item, current):
    """The taskbar's own menu entries, without Taskbar motion."""
    from motion_install import MENU_COMMAND, MENU_TITLE
    return [text for text in current if text not in (MENU_COMMAND, MENU_TITLE)]


SHARED = {('org.gnome.shell', 'enabled-extensions'): without_ours, ('org.gnome.shell', 'disabled-extensions'): without_ours,
          ('org.gnome.shell', 'favorite-apps'): own_pins,
          **{(TASKBAR, key): own_layout for key in LAYOUT},
          (TASKBAR, 'panel-context-menu-commands'): own_menu, (TASKBAR, 'panel-context-menu-titles'): own_menu}


def strings(text):
    return bindings()[1].Variant.parse(None, text, None, None).unpack()


def restore(path=BACKUP):
    if os.geteuid() == 0:
        raise RuntimeError('Run as your desktop user, without sudo.')
    if not path.exists():
        print('No GNOME recovery record found; nothing to restore.')
        return
    Gio, GLib = bindings()
    remaining, values = [], []
    records = json.loads(path.read_text())
    recorded = {(r['schema'], r['key']) for r in records}
    if ('org.gnome.shell', 'enabled-extensions') in recorded and SUGGESTIONS not in recorded:
        for item in chosen_suggestions():
            if item['new'] == 'true':  # Nobody chose this before, so our extension did.
                Gio.Settings.new(item['schema']).reset(item['key'])
    for item in records:
        try:
            source = Gio.SettingsSchemaSource.get_default()
            spec = source.lookup(item['schema'], True)
            if spec is None or not spec.has_key(item['key']):
                raise RuntimeError('Schema/key unavailable in this session')
            settings = Gio.Settings.new(item['schema'])
            current = settings.get_value(item['key'])
            value = GLib.Variant.parse(None, item['old'], None, None)
            own = SHARED.get((item['schema'], item['key']))
            if own:
                value = GLib.Variant(current.get_type_string(), own(item, current.unpack()))
            elif current.print_(True) not in (item['new'], item['old']):
                print('Preserving later change:', item['key'])
                continue
            if not settings.is_writable(item['key']):
                raise RuntimeError('Setting is not writable')
            values.append((item['schema'], item['key'], value))
        except Exception as error:
            print('Could not restore', item['key'], ':', error)
            remaining.append(item)
    refused = write(values)
    remaining += [item for item in records if (item['schema'], item['key']) in refused]
    if remaining:
        save(remaining, path)
        raise RuntimeError('Some settings could not be restored; their recovery records were retained.')
    path.unlink()
    print('Previous GNOME settings restored. Downloaded icon themes remain available.')
