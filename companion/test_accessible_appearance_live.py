"""Check live GNOME appearance changes in a disposable GTK/WebKit session."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

if __name__ != '__main__':
    import unittest
    raise unittest.SkipTest('Run this private GTK fixture directly.')

if '--private' not in sys.argv:
    env = dict(os.environ, GSETTINGS_BACKEND='memory', XDG_CURRENT_DESKTOP='GNOME',
               GDK_BACKEND='x11', GIO_USE_VFS='local')
    subprocess.run(['xvfb-run', '-a', 'dbus-run-session', '--', sys.executable,
                    __file__, '--private'], env=env, timeout=35, check=True)
    raise SystemExit
assert os.environ.get('GSETTINGS_BACKEND') == 'memory'

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GdkX11', '3.0')
gi.require_version('WebKit2', '4.1')
from gi.repository import Gtk, Gdk, GdkX11, Gio, WebKit2

base = Path(os.environ.get('ZORIN11_TEST_RUNTIME', Path(__file__).parent))
sys.path.insert(0, str(base))
import accessible_appearance
import ax_appearance
import ax_surface
import tempfile

private = tempfile.TemporaryDirectory()
ax_appearance.CONFIG = ax_surface.CONFIG = Path(private.name)/'ax-appearance.json'


def until(predicate):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        result = predicate()
        if result:
            return result
        time.sleep(.02)
    raise AssertionError('Timed out waiting for the appearance to update')


contrast = Gio.Settings.new('org.gnome.desktop.a11y.interface')
desktop = Gio.Settings.new('org.gnome.desktop.interface')
contrast.set_boolean('high-contrast', False)
desktop.set_boolean('enable-animations', True)


def original_surface(mode):
    surface = Gtk.Window()
    surface.mode = mode
    manager = WebKit2.UserContentManager()
    accessible_appearance.configure_web(surface, manager)
    assert surface.midnight_desktop
    view = WebKit2.WebView(user_content_manager=manager)
    surface.add(view)
    surface.show_all()
    return surface, view


start_window, start_web = original_surface('start')
explorer_window, explorer_web = original_surface('explorer')
window = Gtk.Window()
window.mode = 'quick'
window.set_default_size(420, 240)
window.get_style_context().add_class('z11-multitask')
provider = Gtk.CssProvider()
provider.load_from_path(str(base / 'multitasking.css'))
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 650)
accessible_appearance.configure_native(window)
manager = WebKit2.UserContentManager()
accessible_appearance.configure_web(window, manager)
web = WebKit2.WebView(user_content_manager=manager)
window.add(web)
window.show_all()
web.grab_focus()
loaded = []
web.connect('load-changed', lambda _view, event: loaded.append(event))
fixture = """
<style>
.control-flyout { background: #282828; }
.control-flyout::before { content: 'decoration'; }
.start-shell { background: rgba(20, 40, 60, .5); }
.start-shell::before { content: ''; background-image: linear-gradient(red, blue); }
.start-shell::after { content: ''; background: rgba(20, 30, 40, .25); }
button { transition: background 1s; }
</style>
<main class="control-flyout"><button>Quick settings</button><input aria-label="Search"></main>
<section class="start-shell">
    <span class="search-box" style="background: #222">Search</span>
    <div class="app-category" style="background: #333">Apps</div>
    <div class="session-menu" style="background: #444">Account</div>
</section>
<section class="explorer-shell" style="background: #123">
    <div class="explorer-sidebar" style="background: #234">Folders</div>
    <div class="file-item selected" style="background: #345">Report</div>
    <div class="explorer-menu context-menu" style="background: #456">Open</div>
</section>
"""
start_web.load_html(fixture, None)
explorer_web.load_html(fixture, None)
web.load_html(fixture, None)
until(lambda: not start_web.is_loading() and not explorer_web.is_loading())
until(lambda: WebKit2.LoadEvent.FINISHED in loaded)
window_id = GdkX11.X11Window.get_xid(window.get_window())
subprocess.run(['xdotool', 'windowfocus', '--sync', str(window_id)], check=True)
until(window.is_active)


def styles(view=web):
    result = []

    def finished(view, operation, _):
        result.append(json.loads(view.evaluate_javascript_finish(operation).to_json(0)))

    view.evaluate_javascript("""
document.querySelector('input').focus();
JSON.stringify([
    getComputedStyle(document.querySelector('main')).backgroundColor,
    getComputedStyle(document.querySelector('main'), '::before').display,
    getComputedStyle(document.querySelector('button')).transitionDuration,
    getComputedStyle(document.querySelector('input')).outlineColor,
    getComputedStyle(document.querySelector('.start-shell')).backgroundColor,
    getComputedStyle(document.querySelector('.start-shell'), '::before').backgroundImage,
    getComputedStyle(document.querySelector('.start-shell'), '::after').background,
    ...['.search-box', '.app-category', '.session-menu', '.explorer-shell',
        '.explorer-sidebar', '.file-item', '.explorer-menu'].map(selector =>
        getComputedStyle(document.querySelector(selector)).backgroundColor)
])
""", -1, None, None, None, finished, None)
    return json.loads(until(lambda: result)[0])


try:
    midnight = 'rgb(25, 42, 59)'
    assert styles()[:3] == [midnight, 'inline', '1s'], styles()
    explorer = ['rgb(17, 34, 51)', 'rgb(34, 51, 68)', 'rgb(51, 68, 85)', 'rgb(68, 85, 102)']
    # Start and File Explorer share the Settings finish by default.
    themed = styles(explorer_web)[-4:]
    assert themed != explorer and themed[0] == midnight, themed
    assert styles()[-4:] == themed
    start = styles(start_web)[4:10]
    assert start[0] == midnight and 'linear-gradient' in start[2], start
    assert window.midnight_desktop and window.get_style_context().has_class('z11-midnight')
    contrast.set_boolean('high-contrast', True)
    until(lambda: styles()[:3] == ['rgb(0, 0, 0)', 'none', '1s'])
    until(lambda: styles(start_web)[4] == 'rgb(0, 0, 0)')
    until(lambda: styles(explorer_web)[-4] == 'rgb(0, 0, 0)')
    contrast_styles = styles()
    assert contrast_styles[3] == 'rgb(255, 223, 117)', contrast_styles
    desktop.set_boolean('enable-animations', False)
    until(lambda: styles()[:4] == ['rgb(0, 0, 0)', 'none', '0s', 'rgb(255, 223, 117)'])
    assert window.get_style_context().has_class('z11-high-contrast')
    # Standard appearance and motion return without reloading the WebView.
    contrast.set_boolean('high-contrast', False)
    until(lambda: styles()[:3] == [midnight, 'inline', '0s'])
    desktop.set_boolean('enable-animations', True)
    until(lambda: styles()[:3] == [midnight, 'inline', '1s'])
    assert not window.get_style_context().has_class('z11-high-contrast')
    original = dict(ax_appearance.DEFAULT, midnight_desktop=False)
    ax_appearance.store(original, ax_appearance.DEFAULT)
    until(lambda: styles()[0] == 'rgb(40, 40, 40)')
    until(lambda: not window.get_style_context().has_class('z11-midnight'))
    assert not window.midnight_desktop
    # Switching the finish off returns each surface to its own controls.
    until(lambda: styles(start_web)[7:10] == ['rgb(34, 34, 34)', 'rgb(51, 51, 51)', 'rgb(68, 68, 68)'])
    until(lambda: styles(explorer_web)[-4:] == explorer)
    assert not start_window.midnight_desktop and not explorer_window.midnight_desktop
    # Update the material by atomic replacement, with the WebView still open.
    custom = dict(ax_appearance.DEFAULT, enabled=True, speed=220, material="solid")
    ax_appearance.store(custom, original)
    until(lambda: window.get_style_context().has_class('z11-solid'))
    until(lambda: styles()[0] == 'rgb(32, 52, 72)')
    until(lambda: styles(start_web)[2] == '0.22s')
    assert start_window.midnight_desktop and explorer_window.midnight_desktop
    until(lambda: styles()[2] == '0.22s')
    contrast.set_boolean('high-contrast', True)
    until(lambda: styles()[:3] == ['rgb(0, 0, 0)', 'none', '1s'])
    contrast.set_boolean('high-contrast', False)
    until(lambda: styles()[2] == '0.22s')
    ax_appearance.CONFIG.unlink()
    until(lambda: styles()[:3] == [midnight, 'inline', '1s'])
    until(lambda: styles(start_web)[4:10] == start)
    until(lambda: styles(explorer_web)[-4:] == themed)
    assert loaded.count(WebKit2.LoadEvent.FINISHED) == 1
    print('PASS: running GTK and WebKit surfaces follow both GNOME preferences live')
finally:
    explorer_window.destroy()
    start_window.destroy()
    window.destroy()
    private.cleanup()
