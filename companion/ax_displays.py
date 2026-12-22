"""Displays, keyboard Start placement and per-output Zorin Taskbar controls."""
import json
from pathlib import Path
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk

import ax_displays_watch as watch
import gnome_bridge
import quick_controls


TASKBAR = 'org.gnome.shell.extensions.zorin-taskbar'
EDGES = ('BOTTOM', 'TOP', 'LEFT', 'RIGHT')


def diagram(screens, width, height):
    left = min(m.rect[0] for m in screens)
    top = min(m.rect[1] for m in screens)
    span = max(x + w for x, _, w, _ in (m.rect for m in screens)) - left
    rise = max(y + h for _, y, _, h in (m.rect for m in screens)) - top
    scale = min((width - 16) / span, (height - 16) / rise)
    return [((width - scale * span) / 2 + (x - left) * scale,
             (height - scale * rise) / 2 + (y - top) * scale, w * scale, h * scale)
            for x, y, w, h in (m.rect for m in screens)]


def panel_map(raw):
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError('Unrecognized taskbar preferences. Use Zorin Taskbar settings.')
    return data


def panel_values(settings, monitor):
    def get(key, fallback):
        data = panel_map(settings.get_string(key))
        return data.get(monitor.panel_id, data.get(str(monitor.index), fallback))
    edge = get('panel-positions', settings.get_string('panel-position'))
    size = get('panel-sizes', settings.get_int('panel-size'))
    if edge not in EDGES or type(size) is not int or not 16 <= size <= 128:
        raise ValueError('Unsupported taskbar values. Your current settings have been preserved.')
    return edge, size


def save_panel(settings, monitor, previous, edge, size):
    if edge not in EDGES or type(size) is not int or not 16 <= size <= 128:
        raise ValueError('Choose a valid taskbar edge and size.')
    if panel_values(settings, monitor) != previous:
        raise ValueError('Taskbar settings changed. Refresh this page first.')
    settings.delay()
    try:
        for key, old, new in zip(('panel-positions', 'panel-sizes'), previous, (edge, size)):
            if old != new:
                data = panel_map(settings.get_string(key))
                data[monitor.panel_id] = new
                if not settings.set_string(key, json.dumps(data)):
                    raise ValueError('Taskbar preference is locked.')
        settings.apply()
    except Exception:
        settings.revert()
        raise


def add(parent, widget, expand=False):
    parent.pack_start(widget, expand, expand, 0)
    return widget


def picture(outputs, selector):
    widget = Gtk.DrawingArea()
    widget.set_size_request(180, 150)
    widget.get_accessible().set_name('Displays in desktop coordinates. Choose a display using the list below.')
    widget.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

    def bounds():
        return diagram(outputs, widget.get_allocated_width(), widget.get_allocated_height())

    def draw(_widget, context):
        for i, (x, y, w, h) in enumerate(bounds()):
            selected = i == selector.get_active()
            context.rectangle(x + 2, y + 2, max(1, w-4), max(1, h-4))
            context.set_source_rgb(*((0.09, 0.38, 0.70) if selected else (0.29, 0.35, 0.44)))
            context.fill()
            context.set_source_rgb(1, 1, 1)
            context.set_font_size(max(8, min(26, w / 4, h / 3)))
            title = str(i + 1)
            tx, ty, tw, th, *_ = context.text_extents(title)
            context.move_to(x + (w-tw)/2 - tx, y + (h-th)/2 - ty)
            context.show_text(title)
            if outputs[i].primary:
                context.rectangle(x + w * .37, y + h - 8, w * .26, 2)
                context.fill()

    def click(_widget, event):
        if event.button == 1:
            for i, (x, y, w, h) in enumerate(bounds()):
                if x <= event.x < x + w and y <= event.y < y + h:
                    selector.set_active(i)
                    break
        return False

    widget.connect('draw', draw)
    widget.connect('button-press-event', click)
    selector.connect('changed', lambda *_: widget.queue_draw())
    return widget


def start_controls(ui, parent, outputs):
    settings = gnome_bridge.maximize_hover_settings()
    if not settings:
        add(parent, ui.label('Install the GNOME desktop extension to choose where Start opens.'))
        return
    schema = settings.props.settings_schema
    if not schema.has_key('start-at-pointer'):
        return
    fixed = schema.has_key('start-connector')
    connector = settings.get_string('start-connector') if fixed else ''
    options = [('', 'Main display'), ('@pointer', 'Display under pointer')]
    if fixed:
        options.extend((screen.connector, screen.connector) for screen in outputs)
        if connector and connector not in dict(options):
            options.append((connector, connector + ' (disconnected)'))
    row = add(parent, ui.row())
    choice = add(row, Gtk.ComboBoxText(), True)
    choice.get_accessible().set_name('Keyboard Start and Search display')
    for _, label in options:
        choice.append_text(label)
    current = connector or ('@pointer' if settings.get_boolean('start-at-pointer') else '')
    choice.set_active(next(i for i, (key, _) in enumerate(options) if key == current))

    def save():
        value = options[choice.get_active()][0]
        settings.delay()
        try:
            if value in ('', '@pointer') and not settings.set_boolean('start-at-pointer', value == '@pointer'):
                raise ValueError('Keyboard placement is locked.')
            if fixed and not settings.set_string('start-connector', '' if value == '@pointer' else value):
                raise ValueError('Connector preference is locked.')
            settings.apply()
        except Exception:
            settings.revert()
            raise
        ui.notify('Start and Search keyboard placement saved.')
    add(row, ui.button('Save placement', save))


def taskbar(ui, parent, screens, selector, serial):
    source = Gio.SettingsSchemaSource.get_default()
    if not source.lookup(TASKBAR, True):
        add(parent, ui.label('Zorin Taskbar is unavailable.'))
        return
    settings = Gio.Settings.new(TASKBAR)
    shared = Gio.Settings.new(TASKBAR)
    toggle = add(parent, Gtk.CheckButton(label='Show taskbars on all displays'))
    toggle.set_active(shared.get_boolean('multi-monitors'))
    toggle.set_sensitive(shared.is_writable('multi-monitors'))

    def change(button):
        actual = shared.get_boolean('multi-monitors')
        if button.get_active() != actual and not shared.set_boolean('multi-monitors', button.get_active()):
            button.set_active(actual)
            ui.notify('Taskbar setting is locked.')
    toggle.connect('toggled', change)
    controls = add(parent, ui.row())
    location = add(controls, Gtk.ComboBoxText())
    location.get_accessible().set_name('Taskbar edge')
    for edge in EDGES:
        location.append_text(edge.title())
    size = add(controls, Gtk.SpinButton.new_with_range(16, 128, 1))
    size.get_accessible().set_name('Taskbar size in pixels')
    add(controls, ui.label('px'))
    initial = []

    def change_monitor(*_):
        try:
            values = panel_values(settings, screens[selector.get_active()])
        except (ValueError, TypeError) as error:
            controls.set_sensitive(False)
            ui.notify(error)
            return
        initial[:] = values
        location.set_active(EDGES.index(values[0]))
        size.set_value(values[1])
        controls.set_sensitive(True)

    def save():
        screen = screens[selector.get_active()]
        edge, pixels, before = EDGES[location.get_active()], size.get_value_as_int(), tuple(initial)

        def apply(current):
            if serial != current[0] or screen != screens[selector.get_active()]:
                raise ValueError('The display selection changed. Refresh this page first.')
            save_panel(settings, screen, before, edge, pixels)
            initial[:] = (edge, pixels)
            ui.notify(f'Taskbar saved for {screen.connector}.')
        ui.run(watch.state, apply)

    add(controls, ui.button('Apply to display', save))
    selector.connect('changed', change_monitor)
    change_monitor()


def brightness(ui, parent, devices):
    if not devices:
        add(parent, ui.label('No adjustable backlight reported. Use the controls on the display.'))
    for device in devices:
        name = device['id']
        row = add(parent, ui.row())
        add(row, ui.label(name))
        slider = add(row, Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1), True)
        slider.get_accessible().set_name(name + ' brightness in percent')
        slider.set_value(device['value'])
        slider.set_digits(0)

        def save(ident=name, bar=slider):
            value = round(bar.get_value())
            ui.run(lambda: quick_controls.brightness(ident, value), lambda _: ui.notify('Brightness applied.'))
        add(row, ui.button('Apply', save))


def placements(ui, page):
    card = ui.card(page, 'Window recovery',
                   'When you reconnect a display, move eligible windows back unless you rearranged them. Only open, resizable windows are tracked. Positions stay in memory for this session.')
    status = add(card, ui.label('Checking automatic recovery…'))
    controls = add(card, ui.row())
    current = [False]

    def render(result):
        enabled, active = result
        current[0] = enabled or active
        status.set_text(('Running' if active else 'Stopped') + ' · ' +
                        ('Starts at sign-in' if enabled else 'Off at sign-in'))
        toggle.set_label('Turn off' if current[0] else 'Turn on')
        toggle.set_sensitive(True)

    def configure():
        desired = not current[0]
        if desired and not ui.confirm('Enable automatic window recovery?',
                                      'A user service will check for display changes while you are signed in. It will not launch apps or save window titles.'):
            return
        def update():
            try:
                return watch.set_service(desired)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                return str(error)

        def result(value):
            toggle.set_sensitive(True)
            if isinstance(value, str):
                ui.notify(value)
                ui.run(watch.service_status, render)
            else:
                render(value)

        toggle.set_sensitive(False)
        ui.run(update, result)

    def rescue():
        def done(counts):
            moved, total = counts
            ui.notify(f'Requested moves for {moved} of {total} off-screen windows.' if total else 'No eligible off-screen windows found.')
        ui.run(watch.rescue_now, done)

    toggle = add(controls, ui.button('Checking…', configure))
    toggle.set_sensitive(False)
    add(controls, ui.button('Bring off-screen windows back', rescue))
    ui.run(watch.service_status, render)


def build(ui):
    page = ui.box()
    displays = ui.card(page, 'Display arrangement', 'Select a display by number. The underline marks the main display.')
    row = add(displays, ui.row())
    add(row, ui.button('Arrange displays', lambda: subprocess.Popen(['gnome-control-center', 'display'])))
    add(row, ui.button('Color profiles', lambda: subprocess.Popen(['gnome-control-center', 'color'])))
    add(row, ui.button('Details', lambda: subprocess.Popen([sys.executable, str(Path(__file__).with_name('display_details.py'))])))
    info = add(displays, ui.label('Reading display settings…'))
    placements(ui, page)
    backlight = ui.card(page, 'Hardware brightness')
    def show_lights(devices):
        brightness(ui, backlight, devices)
        backlight.show_all()

    ui.run(quick_controls.backlights, show_lights)

    def received(config):
        screens = watch.outputs(config)
        selector = Gtk.ComboBoxText()
        selector.get_accessible().set_name('Selected display')
        for i, monitor in enumerate(screens):
            selector.append_text(f"{i+1}    {monitor.connector}" + ('   ·   Main' if monitor.primary else '') +
                                 ('   ·   Mirrored' if len(monitor.specs) > 1 else ''))
        selector.set_active(next((i for i, item in enumerate(screens) if item.primary), 0))
        add(displays, picture(screens, selector))
        add(displays, selector)

        def select(*_):
            monitor = screens[selector.get_active()]
            x, y, w, h = monitor.rect
            info.set_text(f'{monitor.connector}   ·   {w} × {h} desktop pixels   ·   {monitor.scale:.0%}   ·   Position {x}, {y}')

        selector.connect('changed', select)
        select()
        taskbar(ui, displays, screens, selector, config[0])
        start = ui.card(page, 'Keyboard Start and Search',
                        'A taskbar click always uses its own display. If a chosen connector disappears, shortcuts use the previous main or pointer rule.')
        start_controls(ui, start, screens)
        page.show_all()

    def read():
        try:
            return watch.state()
        except GLib.Error:
            return None
    def show(config):
        if not config:
            info.set_text('Display details require an active GNOME session.')
        else:
            received(config)
    ui.run(read, show)
    return page
