"""Check the real GTK picker on a private X display with a simulated target."""
if __name__ != '__main__':
    import unittest
    raise unittest.SkipTest('Run this GTK fixture directly.')

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock

if '--private' not in sys.argv:
    for desktop in ('XFCE', 'GNOME'):
        with tempfile.TemporaryDirectory() as home:
            subprocess.run(
                ['xvfb-run', '-a', 'dbus-run-session', '--', sys.executable, __file__, '--private'],
                env=dict(os.environ, HOME=home, GDK_BACKEND='x11', GSETTINGS_BACKEND='memory',
                         ZORIN11_CONFIG_DIR=home, XDG_CURRENT_DESKTOP=desktop, GTK_USE_PORTAL='0'),
                timeout=20, check=True)
    raise SystemExit

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk
base = Path(os.environ.get('ZORIN11_TEST_RUNTIME', Path(__file__).parent))
sys.path.insert(0, str(base))
from multitasking import Multitasking
from windowing import layouts, zone_rect

# Read final style colors without sampling an in-progress GTK transition.
Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
area = (0, 0, 1200, 800)
target = Mock()
target.get_geometry.return_value = (160, 20, 850, 550)
target.get_name.return_value = 'Home — File Explorer'
picker = Multitasking.__new__(Multitasking)
picker.hub = SimpleNamespace(surfaces={})
picker.windows = Mock(saved={})
picker.windows.active.return_value = target
picker.windows.minimum.return_value = (300, 180)
picker.area = lambda _: area
picker.preferences = {}
picker.window = picker.overlay = None
picker.generation = 0
css = Gtk.CssProvider()
css.load_from_path(str(base/'multitasking.css'))
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 650)

def pump():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)

def background(widget):
    return widget.get_style_context().get_property('background-color', Gtk.StateFlags.NORMAL).to_string()


try:
    win = picker.show_snap()
    pump()
    zone = picker.layout_buttons[1][0]
    assert win.get_style_context().has_class('z11-midnight') == (os.environ['XDG_CURRENT_DESKTOP'] == 'GNOME')
    themed = os.environ['XDG_CURRENT_DESKTOP'] == 'GNOME'
    assert background(win) == ('rgb(25,42,59)' if themed else 'rgb(36,36,36)'), background(win)
    assert background(zone) == ('rgb(61,80,98)' if themed else 'rgb(65,65,65)'), background(zone)
    assert not zone.get_tooltip_text()
    assert zone.get_accessible().get_name() == 'Wide left, zone 1'
    assert not picker.layout_buttons[5][0].get_sensitive()
    assert picker.layout_buttons[5][0].get_tooltip_text()
    before = tuple(win.get_size())
    zone.grab_focus()
    win.get_window().focus(Gdk.CURRENT_TIME)
    pump()
    if themed:
        focused = zone.get_style_context().get_property('background-color', Gtk.StateFlags.FOCUSED)
        assert focused.to_string() == 'rgb(96,205,255)', focused.to_string()
    hint = win.get_child().get_children()[1].get_children()[-1]
    rect = zone_rect(area, layouts()[1][1][0])
    assert hint.get_text() == f'Wide left · zone 1  ·  {rect[2]} × {rect[3]}', hint.get_text()
    assert tuple(win.get_size()) == before
    assert picker.overlay.get_window().is_shaped()
    assert not picker.overlay.get_accept_focus()
    win.get_child().get_children()[-1].get_children()[-1].grab_focus()
    pump()
    assert not hint.get_text() and picker.overlay is None
    if os.environ['XDG_CURRENT_DESKTOP'] == 'GNOME':
        for name in ('z11-taskview', 'z11-switcher', 'z11-saved-layouts'):
            win.get_style_context().add_class(name)
            pump()
            assert background(win) == 'rgb(25,42,59)', (name, background(win))
            win.get_style_context().remove_class(name)
        win.get_style_context().add_class('z11-solid')
        pump()
        assert background(win) == 'rgb(32,52,72)', background(win)
        win.get_style_context().remove_class('z11-solid')
        win.get_style_context().add_class('z11-high-contrast')
        pump()
        assert background(win) == 'rgb(0,0,0)', background(win)
    print('PASS GTK Snap picker geometry, visible zone hint, keyboard focus and preview cleanup')
finally:
    picker.close(False)
