"""Opt-in GNOME custom accelerators. Never take over an existing binding."""
from pathlib import Path
import re
import shlex

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gio, Gtk, Gdk, GLib

BASE = 'org.gnome.settings-daemon.plugins.media-keys'
CUSTOM = BASE + '.custom-keybinding'
LIST = 'custom-keybindings'
PREFIX = '/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/axentra-tools-'
SCRIPT = Path(__file__).resolve().with_name('ax_tools.py')
TOOLS = {'clipboard': 'Clipboard history', 'palette': 'Command palette', 'color': 'Pick a color',
         'ocr': 'Extract text', 'record': 'Record screen', 'measure': 'Pixel ruler', 'pointer': 'Find pointer'}
# Include the bundled shell shortcuts even while a new shell session is pending.
RESERVED = ('<Control>Escape', '<Super>v', '<Super>m', '<Super>Tab', '<Super>space',
            '<Super><Control>d', '<Super><Control>t', '<Super><Control>Left',
            '<Super><Control>Right', '<Super><Control>F4', '<Super><Shift>f',
            '<Alt>Tab', '<Alt><Shift>Tab', '<Control><Alt>t',
            *('<Super>' + x for x in 'seianzt'))


def spec(action):
    name = TOOLS[action]
    return {'command': shlex.join(['/usr/bin/python3', str(SCRIPT), action]), 'name': 'Axentra · ' + name}


def normalize(text):
    """Canonicalize GTK names and familiar Win+Shift+X notation."""
    text = text.strip()
    if '+' in text and '<' not in text:
        *mods, key = [piece.strip() for piece in text.split('+')]
        aliases = {'win': 'Super', 'super': 'Super', 'ctrl': 'Control', 'control': 'Control',
                   'shift': 'Shift', 'alt': 'Alt'}
        if any(m.lower() not in aliases for m in mods):
            return ''
        text = ''.join('<' + aliases[m.lower()] + '>' for m in mods) + key
    if not re.fullmatch(r'(?i)(<(super|control|primary|ctrl|alt|shift|mod1)>)+[a-z0-9_]+', text):
        return ''
    aliases = {'primary': 'Control', 'ctrl': 'Control', 'mod1': 'Alt'}
    mods = {aliases.get(m.lower(), m.title()) for m in re.findall(r'<(\w+)>', text)}
    name = text.rsplit('>', 1)[1]
    key = Gdk.keyval_from_name('space' if name.casefold() == 'space' else name)
    if key in (0, Gdk.KEY_VoidSymbol) or not mods - {'Shift'}:
        return ''
    name = Gdk.keyval_name(Gdk.keyval_to_lower(key))
    if name.endswith(('_L', '_R')) or name in ('Caps_Lock', 'Num_Lock'):
        return ''
    return ''.join('<' + mod + '>' for mod in ('Control', 'Alt', 'Shift', 'Super') if mod in mods) + name


def settings(schema, path=None):
    source = Gio.SettingsSchemaSource.get_default()
    found = source.lookup(schema, True) if source else None
    if not found:
        raise ValueError('GNOME custom keyboard shortcuts are unavailable.')
    return Gio.Settings.new_full(found, None, path)


def path_for(action):
    return PREFIX + action + '/'


def known_paths(media):
    paths = media.get_strv(LIST)
    if any(not re.fullmatch(r'/([a-zA-Z0-9_.-]+/)+', p) for p in paths):
        raise ValueError('A custom shortcut path needs review in Keyboard settings.')
    return paths


def bindings(media, own):
    for accel in RESERVED:
        yield accel, 'a desktop shortcut'
    for path in known_paths(media):
        if path != own:
            custom = settings(CUSTOM, path)
            yield custom.get_string('binding'), custom.get_string('name') or 'another custom shortcut'
    source = Gio.SettingsSchemaSource.get_default()
    for identity in ('org.gnome.desktop.wm.keybindings', 'org.gnome.mutter.keybindings',
                     'org.gnome.mutter.wayland.keybindings', 'org.gnome.shell.keybindings', BASE):
        schema = source.lookup(identity, True)
        if not schema or not schema.get_path():
            continue
        group = Gio.Settings.new_full(schema, None, None)
        for key in schema.list_keys():
            if key != LIST and schema.get_key(key).get_value_type().dup_string() == 'as':
                for value in group.get_strv(key):
                    yield value, key


def current(action):
    media = settings(BASE)
    path = path_for(action)
    custom = settings(CUSTOM, path)
    before = {k: custom.get_string(k) for k in ('name', 'command', 'binding')}
    if path in known_paths(media):
        if any(before[k] != v for k, v in spec(action).items()):
            raise ValueError('A different shortcut uses this path. Open GNOME Keyboard settings.')
        return before['binding']
    if any(before.values()):
        raise ValueError('An unlisted shortcut uses this path. Its values have been preserved.')
    return ''


def assign(action, value, expected):
    media = settings(BASE)
    path = path_for(action)
    custom = settings(CUSTOM, path)
    paths = known_paths(media)
    if value:
        canonical = normalize(value)
        if not canonical:
            raise ValueError('Use Win, Ctrl or Alt with a key, for example Win+Alt+P.')
        conflict = next((who for accel, who in bindings(media, path) if normalize(accel) == canonical), None)
        if conflict:
            raise ValueError('Already assigned to ' + conflict + '. Choose another shortcut.')
    else:
        canonical = ''
    if current(action) != expected or known_paths(media) != paths:
        raise ValueError('Shortcuts changed. Reload the page before editing.')
    if canonical == expected:
        return expected
    values = dict(spec(action), binding=canonical)
    if not media.is_writable(LIST) or any(not custom.is_writable(k) for k in values):
        raise ValueError('Keyboard shortcuts are managed by an administrator.')
    # Publish a new shortcut only after all three fields are committed.
    custom.delay()
    if canonical:
        if not all(custom.set_string(k, v) for k, v in values.items()):
            custom.revert()
            raise ValueError('Could not save this shortcut.')
        custom.apply()
        if path not in paths and not media.set_strv(LIST, paths + [path]):
            for key in values:
                custom.reset(key)
            custom.apply()
            raise ValueError('Could not enable this shortcut.')
    else:
        if not media.set_strv(LIST, [p for p in paths if p != path]):
            raise ValueError('Could not remove this shortcut.')
        for key in values:
            custom.reset(key)
        custom.apply()
    Gio.Settings.sync()
    return current(action)


def editor(ui, parent):
    card = ui.card(parent, 'Global shortcuts',
                   'Choose a tool and enter a combination such as Win+Alt+P. Existing GNOME and '
                   'desktop shortcuts stay in place. Other apps may reserve additional keys.')
    actions = Gtk.ComboBoxText()
    for key, title in TOOLS.items():
        actions.append(key, title)
    entry = Gtk.Entry(placeholder_text='Win+Alt+P', width_chars=18)
    entry.get_accessible().set_name('Keyboard shortcut')
    status = ui.label('')
    expected = None

    def reload(*_):
        nonlocal expected
        expected = None
        try:
            expected = current(actions.get_active_id())
            entry.set_text(expected)
            status.set_text('Current shortcut   ·   ' + (expected or 'Unassigned'))
        except (ValueError, GLib.Error) as exc:
            entry.set_text('')
            status.set_text(str(exc))
        save.set_sensitive(expected is not None)
        remove.set_sensitive(bool(expected))

    def change(removing):
        value = '' if removing else entry.get_text().strip()
        if not removing and not value:
            ui.notify('Enter a shortcut first.')
            return
        try:
            assign(actions.get_active_id(), value, expected)
        except (ValueError, GLib.Error) as exc:
            ui.notify(str(exc))
            return
        reload()
        ui.notify('Shortcut removed.' if removing else 'Shortcut saved.')

    row = ui.row()
    save = ui.button('Assign', lambda: change(False))
    remove = ui.button('Remove', lambda: change(True))
    for child in actions, entry, save, remove:
        row.pack_start(child, child == entry, True, 0)
    card.pack_start(row, False, False, 0)
    card.pack_start(status, False, False, 0)
    actions.connect('changed', reload)
    actions.set_active(0)
