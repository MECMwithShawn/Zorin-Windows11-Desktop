"""Opt-in appearance for Control Center, the desktop companion and GNOME Shell."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import unquote, urlparse
import uuid

from gi.repository import Gio, GLib

CONFIG = Path(os.environ.get('ZORIN11_CONFIG_DIR', Path.home()/'.config/zorin11-hub'))/'ax-appearance.json'
DAMAGED = 'ax-appearance-damaged-'
MATERIALS = {'solid': (1.0, 0), 'satin': (0.90, 12), 'frost': (0.79, 26)}
DEFAULT = dict(midnight=True, midnight_desktop=True, enabled=False, accent='#60cdff', wallpaper=False, material='satin', radius=10,
               height=34, speed=140, osd='default', schedule='off', light=420, dark=1200)
INTERFACE = 'org.gnome.desktop.interface'
MOTION = 'org.gnome.shell.extensions.zorin11-motion'
SOUNDS = 'org.gnome.shell.extensions.desktop-sounds'


def validated(values):
    if not isinstance(values, dict):
        raise ValueError('Invalid appearance preferences')
    state = {**DEFAULT, **values}
    # Respect an earlier opt-out until the two switches are saved independently.
    if 'midnight_desktop' not in values:
        state['midnight_desktop'] = state['midnight']
    if (type(state['midnight_desktop']) is not bool
            or type(state['midnight']) is not bool or type(state['enabled']) is not bool or type(state['wallpaper']) is not bool
            or not isinstance(state['accent'], str) or not re.fullmatch('#[0-9a-fA-F]{6}', state['accent'])
            or state['material'] not in tuple(MATERIALS)
            or state['osd'] not in ('default', 'compact', 'large')
            or state['schedule'] not in ('off', 'clock', 'night-light')):
        raise ValueError('Unsupported appearance option')
    for key, choices in [('radius', range(21)), ('height', (28, 34, 40)), ('speed', (0, 100, 140, 220)),
                         ('light', range(1440)), ('dark', range(1440))]:
        if type(state[key]) is not int or state[key] not in choices:
            raise ValueError('Invalid '+key)
    if state['schedule'] == 'clock' and state['light'] == state['dark']:
        raise ValueError('Choose different light and dark times.')
    return state


def read():
    if not CONFIG.is_file():
        return DEFAULT.copy()
    try:
        return validated(json.loads(CONFIG.read_text()))
    except ValueError as error:
        # Keep the damaged file for recovery, and start from the defaults.
        aside = CONFIG.with_name(time.strftime(DAMAGED+'%Y%m%d-%H%M%S.json'))
        try:
            os.replace(CONFIG, aside)
            print(f'Appearance: {error} The file was kept as {aside.name}.', file=sys.stderr, flush=True)
        except OSError:
            pass  # Another window did it first, or the folder is read-only.
        return DEFAULT.copy()


def store(values, previous):
    data = validated(values)
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=CONFIG.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        if read() != previous or CONFIG.is_symlink():
            raise RuntimeError('Appearance changed elsewhere. Refresh before applying.')
        os.replace(name, CONFIG)
    finally:
        Path(name).unlink(missing_ok=True)


def settings(schema):
    source = Gio.SettingsSchemaSource.get_default()
    extension = {MOTION: 'zorin11-motion@zorin-os-fixes', SOUNDS: 'desktop-sounds@*'}.get(schema)
    if extension:
        root = Path.home()/'.local/share/gnome-shell/extensions'
        for compiled in sorted(root.glob(extension+'/schemas/gschemas.compiled')):
            if compiled.is_file():
                local = Gio.SettingsSchemaSource.new_from_directory(str(compiled.parent), source, False)
                if local.lookup(schema, False):
                    source = local
                    break
    spec = source.lookup(schema, True)
    return Gio.Settings.new_full(spec, None, None) if spec and spec.get_path() else None


def active():
    try:
        values = read()
        if values['enabled']:
            contrast = settings('org.gnome.desktop.a11y.interface')
            if not contrast or not contrast.get_boolean('high-contrast'):
                return values
    except (ValueError, OSError, GLib.Error):
        pass
    return None


def web_style():
    state = active()
    if not state:
        return {}
    opacity, blur = MATERIALS[state['material']]
    return {'--accent': state['accent'], '--ax-radius': f"{state['radius']}px",
            '--ax-panel': f'rgba(33, 35, 40, {opacity})', '--ax-blur': f'{blur}px',
            '--ax-menu-height': f"{state['height']}px", '--ax-speed': f"{state['speed']}ms"}


def center_css():
    state = active()
    if not state:
        return ''
    accent = state['accent']
    opacity, _ = MATERIALS[state['material']]
    background = '#263b50' if state['midnight'] else '@theme_base_color'
    return (f"#center .tile, #center .acrylic {{ border-radius: {state['radius']}px; "
            f"background-color: alpha({background},{opacity}); }}"
            f"#center .navigation row:selected {{ background: alpha({accent},.18); "
            f"box-shadow: inset 3px 0 {accent}; }}"
            f"#center progressbar progress {{ background: {accent}; }}"
            f"#center button:focus {{ outline-color: {accent}; }}")


def wallpaper_accent(uri):
    from PIL import Image
    parsed = urlparse(uri)
    path = Path(unquote(parsed.path))
    if (parsed.scheme != 'file' or parsed.netloc not in ('', 'localhost')
            or not path.is_absolute() or not path.is_file() or path.stat().st_size > 32*1024*1024):
        raise ValueError('Choose a local wallpaper image up to 32 MiB first.')
    with Image.open(path, formats=('JPEG', 'PNG', 'WEBP', 'BMP')) as source:
        if source.width * source.height > 48_000_000:
            raise ValueError('Choose a wallpaper up to 48 megapixels.')
        source.thumbnail((80, 80))
        colors = source.convert('RGB').quantize(colors=12).convert('RGB').getcolors()
    # Favour prominent, colourful regions and lift very dark colours for dark panels.
    _, color = max(colors, key=lambda item: item[0] * (max(item[1])-min(item[1])+12))
    lift = max(0, 136 - sum(color)/3)
    return '#%02x%02x%02x' % tuple(min(255, round(channel+lift)) for channel in color)


def sample():
    dark = settings(INTERFACE).get_string('color-scheme') == 'prefer-dark'
    wall = settings('org.gnome.desktop.background')
    return wallpaper_accent(wall.get_string('picture-uri-dark' if dark else 'picture-uri'))


def refresh_wallpaper():
    state = read()
    if state['enabled'] and state['wallpaper']:
        accent = sample()
        if state['accent'] != accent:
            store(dict(state, accent=accent), state)


def time_value(text):
    if not re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]', text):
        raise ValueError('Enter a 24-hour time like 07:30.')
    return int(text[:2])*60 + int(text[-2:])


def set_options(obj, values):
    """Preflight all settings, then commit as a single change for this schema."""
    spec = obj.props.settings_schema
    prepared = {}
    for key, value in values.items():
        if not spec.has_key(key) or not obj.is_writable(key):
            raise ValueError('Unavailable setting: '+key)
        item = spec.get_key(key)
        variant = GLib.Variant(item.get_value_type().dup_string(), value)
        if not item.range_check(variant):
            raise ValueError('Unsupported option: '+key)
        prepared[key] = variant
    obj.delay()
    try:
        for key, variant in prepared.items():
            if not obj.set_value(key, variant):
                raise ValueError('Unable to apply '+key)
        obj.apply()
        Gio.Settings.sync()
    finally:
        obj.revert()


def build(ui):
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, Gdk

    def pack(parent, widget, expand=False):
        parent.pack_start(widget, expand, expand, 0)
        return widget

    def line(card, title):
        row = pack(card, ui.row())
        pack(row, ui.label(title), True)
        return row

    def options(card, title, choices, selected):
        control = pack(line(card, title), Gtk.ComboBoxText())
        control.get_accessible().set_name(title)
        for key, label in choices.items():
            control.append(str(key), label)
        control.set_active_id(str(selected))
        return control

    def clock(card, label, minutes):
        entry = pack(line(card, label), Gtk.Entry(width_chars=6, max_length=5))
        entry.set_text(f'{minutes//60:02}:{minutes%60:02}')
        entry.get_accessible().set_name(label)
        return entry

    page = ui.box()
    state = read()
    aside = sorted(CONFIG.parent.glob(DAMAGED+'*'))
    if aside and not CONFIG.exists():
        pack(page, ui.label('Your saved appearance could not be read, so these are the defaults. '
                            f'The old file is kept as {aside[-1]}.'))
    card = ui.card(page, 'Desktop surfaces',
                   'Preview changes here before applying them. High contrast takes precedence.')
    preview = pack(card, ui.row())
    preview.set_name('appearance-preview')
    pack(preview, ui.label('Start    /    Settings    /    Explorer'), True)
    meter = pack(preview, Gtk.ProgressBar(fraction=.63))
    meter.get_accessible().set_name('Volume preview')
    css = Gtk.CssProvider()
    for widget in (preview, meter):
        widget.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    midnight = pack(line(card, 'Midnight Acrylic in advanced Settings panels'), Gtk.Switch(active=state['midnight']))
    midnight.get_accessible().set_name('Midnight Acrylic in advanced Settings panels')
    desktop = pack(line(card, 'Midnight Acrylic on desktop'), Gtk.Switch(active=state['midnight_desktop']))
    desktop.get_accessible().set_name('Midnight Acrylic on desktop')
    enabled = pack(line(card, 'Use custom surfaces'), Gtk.Switch(active=state['enabled']))
    enabled.get_accessible().set_name('Use custom surfaces')
    row = line(card, 'Accent')
    automatic = pack(row, Gtk.CheckButton(label='Follow wallpaper', active=state['wallpaper']))
    picker = pack(row, Gtk.ColorButton(title='Desktop accent'))
    picker.get_accessible().set_name('Accent color')

    def set_color(text):
        color = Gdk.RGBA()
        color.parse(text)
        picker.set_rgba(color)
        update()

    def accent():
        color = picker.get_rgba()
        return '#%02x%02x%02x' % tuple(round(v*255) for v in (color.red, color.green, color.blue))

    material = options(card, 'Material', {'solid':'Solid', 'satin':'Satin', 'frost':'Frosted'}, state['material'])
    radius = pack(line(card, 'Corner radius'), Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 20, 1))
    radius.set_size_request(190, -1)
    radius.set_value(state['radius'])
    radius.get_accessible().set_name('Corner radius')
    height = options(card, 'Menu spacing', {28:'Compact', 34:'Balanced', 40:'Spacious'}, state['height'])
    speed = options(card, 'Button transitions', {0:'Off', 100:'Fast', 140:'Standard', 220:'Relaxed'}, state['speed'])
    osd = options(card, 'Volume and brightness overlay',
                  {'default':'System', 'compact':'Compact', 'large':'Large'}, state['osd'])

    def update(*_):
        tint = accent()
        opacity = MATERIALS[material.get_active_id()][0]
        css.load_from_data((f'#appearance-preview {{ background: linear-gradient(125deg, '
                            f'alpha({tint},.25), alpha(@theme_base_color,{opacity})); '
                            f'border-radius: {int(radius.get_value())}px; border: 1px solid {tint}; '
                            f'padding: {int(height.get_active_id())-16}px; }}'
                            f'progressbar progress {{ background: {tint}; }}').encode())
        picker.set_sensitive(not automatic.get_active())

    def sampled(result):
        automatic.set_sensitive(True)
        if isinstance(result, Exception):
            automatic.set_active(False)
            ui.notify(str(result))
        elif automatic.get_active():
            set_color(result)

    def follow(*_):
        update()
        if automatic.get_active():
            def worker():
                try:
                    return sample()
                except Exception as error:
                    return error
            automatic.set_sensitive(False)
            ui.run(worker, sampled)

    picker.connect('color-set', update)
    material.connect('changed', update)
    radius.connect('value-changed', update)
    height.connect('changed', update)
    automatic.connect('toggled', follow)
    set_color(state['accent'])
    schedule_card = ui.card(page, 'Light and dark schedule',
        'Switch the system color preference and matching app themes. '
        'Follow Night Light for sunset and sunrise when its automatic schedule is active. '
        'Scheduling and native overlays require the desktop extension.')
    schedule = options(schedule_card, 'Switch themes', {'off':'Off', 'clock':'Custom times',
                        'night-light':'Follow Night Light'}, state['schedule'])
    light = clock(schedule_card, 'Light from', state['light'])
    dark = clock(schedule_card, 'Dark from', state['dark'])

    def time_sensitive(*_):
        for entry in (light, dark):
            entry.set_sensitive(schedule.get_active_id() == 'clock')

    schedule.connect('changed', time_sensitive)
    time_sensitive()

    def save():
        if not automatic.get_sensitive():
            raise ValueError('Wait for the wallpaper preview to finish.')
        mode = schedule.get_active_id()
        auto = settings('com.zorin.desktop.auto-theme')
        if mode != 'off' and auto and auto.get_boolean('enabled'):
            raise ValueError('Turn off the schedule in Colors and themes first to avoid competing changes.')
        if mode == 'night-light':
            source = settings('org.gnome.settings-daemon.plugins.color')
            if not source or not source.get_boolean('night-light-enabled'):
                raise ValueError('Enable Night Light in Displays or use custom times.')
        data = dict(state, midnight=midnight.get_active(), midnight_desktop=desktop.get_active(),
                    accent=accent(), enabled=enabled.get_active(), wallpaper=automatic.get_active(),
                    material=material.get_active_id(), radius=int(radius.get_value()),
                    height=int(height.get_active_id()), speed=int(speed.get_active_id()),
                    osd=osd.get_active_id(), schedule=mode)
        if mode == 'clock':
            data.update(light=time_value(light.get_text()), dark=time_value(dark.get_text()))
        store(data, state)
        state.update(data)
        ui.notify('Saved surface and schedule preferences.')

    actions = pack(schedule_card, ui.row())
    pack(actions, ui.button('Apply surfaces and schedule', save))
    pack(actions, ui.button('Discard changes', lambda: ui.open('appearance')))

    motion = settings(MOTION)
    card = ui.card(page, 'Motion', 'Taskbar effects respect the system animation preference.')
    interface = settings(INTERFACE)
    if interface:
        animation = pack(line(card, 'System animations'), Gtk.Switch(active=interface.get_boolean('enable-animations')))
        animation.get_accessible().set_name('System animations')
        pack(card, ui.button('Apply system animations',
                             lambda: apply(interface, {'enable-animations':animation.get_active()})))

    def apply(obj, values):
        set_options(obj, values)
        ui.notify('Preferences applied.')

    if motion:
        preset = options(card, 'Taskbar effect', {p:p.title() for p in ('off','aurora','breathe','sweep','edge','halo')},
                         motion.get_string('preset'))
        match = pack(card, Gtk.CheckButton(label='Copy preview accent to taskbar'))
        def save_motion():
            values = {'preset':preset.get_active_id(), 'activation-request':str(uuid.uuid4())}
            if match.get_active():
                values['accent'] = accent()
            apply(motion, values)
        pack(card, ui.button('Apply taskbar effect', save_motion))

    card = ui.card(page, 'Sound schemes')
    sound = settings('org.gnome.desktop.sound')
    if sound:
        themes = {d.parent.name:d.parent.name.title() for d in Path('/usr/share/sounds').glob('*/index.theme')}
        current = sound.get_string('theme-name')
        themes.setdefault(current, current)
        theme = options(card, 'System events', {'off':'Muted', **themes},
                        current if sound.get_boolean('event-sounds') else 'off')

        def save_sound():
            selected = theme.get_active_id()
            values = {'event-sounds':selected != 'off'}
            if selected != 'off':
                values['theme-name'] = selected
            apply(sound, values)
        pack(card, ui.button('Apply system sounds', save_sound))
    sounds = settings(SOUNDS)
    if sounds:
        style = options(card, 'Window effects', {'off':'Muted','glass':'Glass','future':'Future','warm':'Warm'},
                        sounds.get_string('style') if sounds.get_boolean('enabled') else 'off')
        def save_effects():
            selected = style.get_active_id()
            values = {'enabled':selected != 'off'}
            if selected != 'off':
                values['style'] = selected
            apply(sounds, values)
        pack(card, ui.button('Apply window sounds', save_effects))
    return page


if __name__ == '__main__' and sys.argv[1:] == ['--refresh-wallpaper']:
    refresh_wallpaper()
