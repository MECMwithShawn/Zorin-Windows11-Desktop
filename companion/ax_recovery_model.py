"""Selective preference recovery. Never extract archives or install executable files."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile

from gi.repository import Gio, GLib

if not Path(__file__).with_name('desktop_backup.py').exists():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop_backup as backup


HOME = Path.home()
CONFIG = Path('.config/zorin11-hub')
SNAPSHOT = 'desktop-snapshot.tar.gz'
FILES = {
    'Start pins, groups and quick tiles': 'layout.json',
    'Start appearance and search': 'search-start.json',
    'Desktop motion': 'desktop-motion.json',
    'Control Center icon theme': 'center-icons.json',
}
PREFERENCES = {
    'Taskbar': ('org.gnome.shell.extensions.zorin-taskbar', {
        'panel-position', 'panel-size', 'panel-margin', 'panel-element-positions',
        'group-apps', 'dot-style-focused', 'dot-style-unfocused', 'global-border-radius',
        'trans-use-custom-opacity', 'trans-panel-opacity', 'panel-positions', 'panel-sizes',
        'progress-show-count', 'progress-show-bar', 'show-showdesktop-icon',
        'showdesktop-button-width', 'show-showdesktop-hover'}),
    'Theme and icons': ('org.gnome.desktop.interface', {
        'gtk-theme', 'icon-theme', 'cursor-theme', 'color-scheme', 'enable-animations'}),
    'Window controls': ('org.gnome.desktop.wm.preferences', {'button-layout'}),
}


def snapshots():
    folder = backup.configured_destination()
    return sorted((p for p in folder.iterdir() if re.fullmatch(
        r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_[0-9a-f]{8}', p.name)
        and not p.is_symlink() and p.is_dir()), reverse=True)


def atomic_write(path, data):
    if path.resolve() != path:
        raise RuntimeError('Refusing redirected configuration path')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def save_extensions(selected, home=HOME):
    if not set(selected).issubset(backup.extension_choices(home)):
        raise ValueError('Extension list changed. Refresh and try again.')
    atomic_write(home/backup.EXTRA_CONFIG, json.dumps(sorted(selected)).encode())


def read_preferences(folder):
    """Keep only verified, bounded, allowlisted JSON in the preview's memory."""
    archive = folder/SNAPSHOT
    sums = folder/'SHA256SUMS'
    if any(p.is_symlink() or not p.is_file() for p in (archive, sums)):
        raise ValueError('Incomplete snapshot or redirected file')
    checksum = sums.read_text().strip().split()
    if checksum != [backup.digest(archive), SNAPSHOT]:
        raise ValueError('Archive checksum mismatch')
    manifest = backup.verify_archive(archive)
    allowed = {'home/'+str(CONFIG/f) for f in FILES.values()} | {'profile/gnome-settings.json'}
    result = {}
    with tarfile.open(archive, 'r:gz') as stream:
        for entry in manifest['entries']:
            name = entry['path']
            if name not in allowed or entry['kind'] != 'file':
                continue
            member = stream.getmember(name)
            if not member.isfile() or member.size > 4 * 1024 * 1024:
                raise ValueError('Unsupported preference record')
            data = stream.extractfile(member).read()
            if hashlib.sha256(data).hexdigest() != entry['sha256']:
                raise ValueError('Archive changed while reading')
            result[name] = json.loads(data)
    return manifest, result


@dataclass
class Change:
    name: str
    before: object
    after: object

    def preview(self):
        if self.name in FILES:
            old = self.before or {}
            return ', '.join(sorted(k for k in self.after if old.get(k) != self.after[k]))
        return '\n'.join(f'{key}    {self.before[key][:70]}  →  {value[:70]}'
                         for key, value in self.after.items())


def read_live(path):
    if path.resolve() != path or (path.exists() and not path.is_file()):
        raise ValueError('Refusing redirected or irregular preference file')
    return json.loads(path.read_text()) if path.exists() else None


def file_change(name, value, home=HOME):
    path = home/CONFIG/FILES[name]
    before = read_live(path)
    if not isinstance(value, dict) or (before is not None and not isinstance(before, dict)):
        raise ValueError('Invalid preference file')
    if path.name == 'layout.json':
        if (value.get('version') != 1 or not isinstance(value.get('pins'), list)
                or not isinstance(value.get('groups'), list)):
            raise ValueError('Unsupported Start layout')
        # Preserve recent history and fields introduced after the backup.
        keys = {'version', 'pins', 'groups_visible', 'groups', 'start_folders', 'quick_tiles'}
        value = {k: v for k, v in value.items() if k in keys}
    elif path.name == 'search-start.json':
        import start_preferences
        start_preferences.paths(value['roots'])
        start_preferences.paths(value['exclusions'])
        if not isinstance(value['recentDocuments'], bool):
            raise ValueError('Invalid Start preferences')
        if 'tiles' in value:
            start_preferences.tiles(value['tiles'])
        if 'tabs' in value:
            start_preferences.start_tabs(value['tabs'])
    elif path.name == 'center-icons.json':
        from ax_icons import THEMES
        theme = value.get('theme')
        if not isinstance(theme, str) or theme not in THEMES:
            raise ValueError('Invalid Control Center icon theme')
        value = {'theme': theme}
    elif path.name == 'desktop-motion.json':
        if not isinstance(value.get('enabled'), bool) or type(value.get('duration')) is not int:
            raise ValueError('Invalid desktop motion settings')
    after = {**(before or {}), **value}
    if after != before:
        return Change(name, before, after)


def schema_for(name):
    spec = Gio.SettingsSchemaSource.get_default().lookup(PREFERENCES[name][0], True)
    if spec and spec.get_path():
        return Gio.Settings.new_full(spec, None, None)


def parse(settings, key, text):
    value = GLib.Variant.parse(settings.get_value(key).get_type(), text, None, None)
    spec = settings.props.settings_schema.get_key(key)
    if not settings.is_writable(key) or not spec.range_check(value):
        raise ValueError('Locked or incompatible preference: '+key)
    return value


def preference_change(name, records):
    schema, keys = PREFERENCES[name]
    settings = schema_for(name)
    if not settings:
        raise ValueError("Missing settings schema")
    before, after = {}, {}
    available = False
    for item in records:
        key = item['key']
        if item['schema'] != schema or key not in keys or not settings.props.settings_schema.has_key(key):
            continue
        available = True
        current = settings.get_value(key).print_(True)
        if current != item['value']:
            parse(settings, key, item['value'])
            before[key], after[key] = current, item['value']
    if not available:
        raise ValueError("Missing backup settings")
    if after:
        return Change(name, before, after)


def compare(folder, home=HOME):
    manifest, records = read_preferences(folder)
    changes, unavailable = [], []
    for name in (*FILES, *PREFERENCES):
        try:
            if name in FILES:
                change = file_change(name, records['home/'+str(CONFIG/FILES[name])], home)
            else:
                change = preference_change(name, records['profile/gnome-settings.json'])
            if change:
                changes.append(change)
        except (KeyError, ValueError, GLib.Error):
            unavailable.append(name)
    return len(manifest['entries']), changes, unavailable


def apply(change, home=HOME):
    """Take a fresh restore point and recheck live values before committing."""
    previous = backup.create_snapshot(extra={'purpose': 'before-selective-restore'})
    if change.name in FILES:
        path = home/CONFIG/FILES[change.name]
        if read_live(path) != change.before:
            raise RuntimeError('Preferences changed. Compare again.')
        atomic_write(path, (json.dumps(change.after, indent=2)+'\n').encode())
    else:
        settings = schema_for(change.name)
        if not settings:
            raise ValueError('Settings schema unavailable')
        settings.delay()
        for key, value in change.after.items():
            if key not in PREFERENCES[change.name][1] or settings.get_value(key).print_(True) != change.before[key]:
                raise RuntimeError('Preferences changed. Compare again.')
            if not settings.set_value(key, parse(settings, key, value)):
                raise RuntimeError('Preference rejected: '+key)
        settings.apply()
        Gio.Settings.sync()
        if any(settings.get_value(k).print_(True) != v for k, v in change.after.items()):
            raise RuntimeError('Some preferences were rejected. Previous snapshot: '+previous.name)
    return previous


def extension_status():
    records = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
        'org.gnome.Shell.Extensions', '/org/gnome/Shell/Extensions',
        'org.gnome.Shell.Extensions', 'ListExtensions', None, None, 0, 2500, None).unpack()[0]
    if not records:
        return 'The desktop did not report any extensions.'
    broken = [ident+' — '+str(record.get('error') or 'Incompatible version')[:120]
              for ident, record in sorted(records.items()) if record.get('state') in (3, 4)]
    return '\n'.join(broken) if broken else f'No errors reported across {len(records)} extensions.'


def shell():
    spec = Gio.SettingsSchemaSource.get_default().lookup('org.gnome.shell', True)
    if spec and spec.has_key('disable-user-extensions'):
        return Gio.Settings.new_full(spec, None, None)


def toggle_pause(expected):
    settings = shell()
    key = 'disable-user-extensions'
    if not settings or settings.get_boolean(key) != expected:
        raise RuntimeError('Extension state changed. Refresh first.')
    if not settings.set_boolean(key, not expected):
        raise RuntimeError('Extension setting is locked.')
    Gio.Settings.sync()
    return settings.get_boolean(key)
