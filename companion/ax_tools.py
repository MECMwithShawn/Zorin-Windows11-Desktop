"""Axentra desktop utilities, launched on demand by the center or a shortcut."""
import argparse
import math
from pathlib import Path
import subprocess
import sys
import uuid

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gio, GLib, Gtk, Gdk

from ax_catalog import PAGES
import ax_tools_clipboard
import ax_tools_keys as keys


def spawn(action):
    subprocess.Popen(['/usr/bin/python3', str(keys.SCRIPT), action])


def build(ui):
    root = ui.box()
    for title, description, actions in [
        ('Quick access', 'Search applications and Settings pages or open a private, '
         'temporary text history. Collection stays off until you choose Start history.', ('palette', 'clipboard')),
        ('Screen tools', 'Sample a color with the desktop picker. Drag the ruler to measure '
         'logical pixels on one display. Press Esc to exit.', ('color', 'measure', 'pointer')),
        ('SnippingTool', 'For OCR, select an area and choose Text actions. Screenshots may auto-save '
         'according to your capture settings. Use Record screen again to stop.', ('ocr', 'record'))]:
        card = ui.card(root, title, description)
        row = ui.row()
        for action in actions:
            button = ui.button(keys.TOOLS[action], lambda a=action: spawn(a))
            row.pack_start(button, False, False, 0)
        card.pack_start(row, False, False, 0)
    keys.editor(ui, root)
    return root


def window(app, title):
    win = Gtk.ApplicationWindow(application=app, title=title)
    from accessible_appearance import configure_tool
    configure_tool(win)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.connect('key-press-event', lambda _, e: (win.destroy() or True) if e.keyval == Gdk.KEY_Escape else False)
    return win


def pointer(app):
    locator = keys.settings('org.gnome.desktop.interface')
    key = keys.settings('org.gnome.mutter').get_string('locate-pointer-key')
    win = window(app, 'Find pointer')
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=20)
    win.add(box)
    box.pack_start(Gtk.Label(label=f'Press and release {key} to highlight the pointer when enabled.'), False, False, 0)
    check = Gtk.CheckButton(label='Enable the GNOME pointer locator')
    locator.bind('locate-pointer', check, 'active', Gio.SettingsBindFlags.DEFAULT)
    box.pack_start(check, False, False, 0)
    return win


def filtered(items, query):
    parts = query.casefold().split()
    return [(name, fn) for name, fn in items if all(part in name.casefold() for part in parts)][:60]


def palette(app):
    win = window(app, 'Command palette')
    win.set_default_size(510, 470)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=14)
    entry = Gtk.SearchEntry(placeholder_text='Search apps, utilities and settings')
    results = Gtk.ListBox()
    scroll = Gtk.ScrolledWindow()
    scroll.add(results)
    box.pack_start(entry, False, False, 0)
    box.pack_start(scroll, True, True, 0)
    win.add(box)
    center = str(keys.SCRIPT.with_name('ax_center.py'))
    items = [(name, lambda a=a: spawn(a)) for a, name in keys.TOOLS.items() if a != 'palette']
    items.extend(('Settings   /   ' + title, lambda k=k: subprocess.Popen(['/usr/bin/python3', center, k]))
                 for k, title, *_ in PAGES)
    apps = [a for a in Gio.AppInfo.get_all() if a.should_show()]
    items.extend((a.get_display_name(), lambda a=a: a.launch([], None))
                 for a in sorted(apps, key=lambda a: a.get_display_name().casefold()))

    def search(*_):
        for row in results.get_children():
            row.destroy()
        for title, fn in filtered(items, entry.get_text()):
            row = Gtk.ListBoxRow()
            row.run = fn
            row.add(Gtk.Label(label=title, xalign=0, margin=8))
            results.add(row)
        results.show_all()
        results.select_row(results.get_row_at_index(0))
        scroll.get_vadjustment().set_value(0)

    def activate(_sender, row):
        if row:
            try:
                row.run()
            except (OSError, GLib.Error) as exc:
                win.set_title('Could not launch ' + str(exc))
                return
            win.destroy()

    entry.connect('changed', search)
    entry.connect('activate', lambda *_: activate(None, results.get_selected_row()))
    entry.connect('stop-search', lambda *_: win.destroy())
    results.connect('row-activated', activate)
    search()
    return win


def color_hex(rgb):
    if len(rgb) != 3 or not all(math.isfinite(v) and 0 <= v <= 1 for v in rgb):
        raise ValueError('Invalid color')
    return '#' + ''.join(f'{round(v * 255):02X}' for v in rgb)


def color(app):
    win = window(app, 'Color picker')
    box = Gtk.Box(spacing=12, border_width=20)
    win.add(box)
    result = Gtk.Label(label='Choose a pixel on your screen.', selectable=True)
    box.pack_start(result, False, False, 0)
    copy = Gtk.Button(label='Copy HEX', sensitive=False)
    copy.connect('clicked', lambda *_: Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(result.get_text(), -1))
    box.pack_start(copy, False, False, 0)
    bus = app.get_dbus_connection()
    if not bus:
        result.set_text('The desktop color picker needs a session bus.')
        return win
    token = 'axentra' + uuid.uuid4().hex
    sender = bus.get_unique_name().lstrip(':').replace('.', '_')
    request = f'/org/freedesktop/portal/desktop/request/{sender}/{token}'
    service = 'org.freedesktop.portal.Desktop'
    alive = True

    def response(_bus, _sender, _path, _interface, _signal, params):
        if alive:
            code, data = params.unpack()
            try:
                value = color_hex(data['color']) if not code else 'Selection cancelled'
                result.set_text(value)
                copy.set_sensitive(not code)
            except (KeyError, TypeError, ValueError):
                result.set_text('The portal returned no usable color.')

    def sent(bus, job):
        try:
            path, = bus.call_finish(job).unpack()
            if path != request and alive:
                result.set_text('This portal does not support the requested color picker.')
        except GLib.Error:
            if alive:
                result.set_text('Picker unavailable. Use the eyedropper in SnippingTool.')

    def close(*_):
        nonlocal alive
        alive = False
        bus.signal_unsubscribe(watch)

    watch = bus.signal_subscribe(service, 'org.freedesktop.portal.Request', 'Response', request, None,
                                 Gio.DBusSignalFlags.NONE, response)
    win.connect('destroy', close)
    options = {'handle_token': GLib.Variant('s', token)}
    bus.call(service, '/org/freedesktop/portal/desktop', 'org.freedesktop.portal.Screenshot',
             'PickColor', GLib.Variant('(sa{sv})', ('', options)), GLib.VariantType.new('(o)'),
             Gio.DBusCallFlags.NONE, 10000, None, sent)
    return win


def rect(x, y, right, bottom):
    return min(x, right), min(y, bottom), abs(right-x), abs(bottom-y)


def measure(app):
    win = window(app, 'Pixel ruler')
    win.set_decorated(False)
    win.set_app_paintable(True)
    visual = win.get_screen().get_rgba_visual()
    if not visual or not win.get_screen().is_composited():
        win.destroy()
        raise ValueError('A composited display is needed to measure through the overlay.')
    win.set_visual(visual)
    start = end = None

    def draw(_area, cr):
        cr.set_operator(1)  # Cairo SOURCE, including the translucent background
        cr.set_source_rgba(0, 0, 0, 0.16)
        cr.paint()
        text = 'Drag to measure   ·   Esc to close'
        if start and end:
            x, y, width, height = rect(*start, *end)
            cr.set_line_width(2)
            cr.set_source_rgba(.2, .8, 1, 1)
            cr.rectangle(x, y, width, height)
            cr.stroke()
            text = f'{width} × {height} logical px   ·   Esc to close'
        cr.set_source_rgba(.05, .09, .14, 1)
        cr.rectangle(18, 18, 400, 44)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.set_font_size(17)
        cr.move_to(32, 46)
        cr.show_text(text)
        return True

    def drag(_area, event):
        nonlocal start, end
        end = round(event.x), round(event.y)
        if event.type == Gdk.EventType.BUTTON_PRESS:
            start = end
        win.queue_draw()

    win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK |
                   Gdk.EventMask.BUTTON_RELEASE_MASK)
    for name in ('button-press-event', 'motion-notify-event', 'button-release-event'):
        win.connect(name, drag)
    win.connect_after('draw', draw)
    win.fullscreen()
    return win


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=list(keys.TOOLS))
    args = parser.parse_args()
    if args.action in ('ocr', 'record'):
        tool = Path.home()/'.local/bin/zorin11-snipping-tool'
        try:
            subprocess.Popen([str(tool), '--capture' if args.action == 'ocr' else '--record'])
            return 0
        except OSError:
            dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.CLOSE,
                                       text='Install Axentra SnippingTool to use this action.')
            dialog.run()
            dialog.destroy()
            return 1
    factories = {'palette': palette, 'clipboard': ax_tools_clipboard.window, 'measure': measure,
                 'color': color, 'pointer': pointer}
    app = Gtk.Application(application_id='local.axentra.tools.' + args.action)

    def activate(app):
        win = app.get_active_window()
        if not win:
            try:
                win = factories[args.action](app)
            except (ValueError, GLib.Error) as exc:
                win = window(app, keys.TOOLS[args.action])
                win.add(Gtk.Label(label=str(exc), margin=16))
            win.show_all()
        win.present()

    app.connect('activate', activate)
    return app.run([sys.argv[0]])


if __name__ == '__main__':
    raise SystemExit(main())
