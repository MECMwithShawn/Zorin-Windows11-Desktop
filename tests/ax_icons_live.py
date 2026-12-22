"""Exercise Settings navigation, icon rendering and appearance in a private GTK session."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.environ.get('TEST_CENTER_RUNTIME', str(Path(__file__).resolve().parents[1]/'companion')))
import ax_center
import ax_icons
from ax_center import Gtk, Gio, Gdk
from ax_center_live import pump
if os.environ.get("TEST_CENTER_RUNTIME"):
    sys.path.insert(0, os.environ["TEST_CENTER_RUNTIME"])
import ax_appearance
import ax_surface
import ax_account
import ax_health


def capture(ui, name):
    pump(.25)
    output = os.environ.get('ZORIN11_TEST_OUTPUT')
    if output:
        rect = ui.window.get_allocation()
        pix = Gdk.pixbuf_get_from_window(ui.window.get_window(), 0, 0, rect.width, rect.height)
        pix.savev(str(Path(output)/(name+'.png')), 'png', [], [])


def descendants(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from descendants(child)


def exercise_overview(ui):
    context = ui.window.get_style_context()
    assert context.has_class('midnight')
    art, = [w for w in descendants(ui.scroll) if isinstance(w, Gtk.DrawingArea)]
    assert art.get_mapped()
    link, = [w for w in descendants(ui.scroll) if isinstance(w, Gtk.Button)
             and w.get_label() == 'Device information']
    with patch.object(ax_health.subprocess, 'Popen') as launch:
        link.clicked()
        assert launch.call_args.args[0][-2:] == ['--settings', 'about']
    health, = [w for w in descendants(ui.scroll) if isinstance(w, Gtk.MenuButton)]
    health.set_active(True)
    pump(.3)
    assert health.get_popover().get_mapped()
    health.set_active(False)
    with patch.object(ui, 'open') as navigate:
        buttons = [w for w in descendants(ui.scroll) if isinstance(w, Gtk.Button)]
        for key, title in [('recovery', 'Create restore point'), ('updates', 'Check for updates')]:
            next(w for w in buttons if w.get_label() == title).clicked()
            navigate.assert_called_with(key, primary=True)
    for width, height in [(1450, 880), (820, 600), (1152, 730)]:
        ui.window.resize(width, height)
        pump(.6)
        assert min(460, width - 360) <= ui.scroll.get_allocated_width() <= 1080
        if width == 820:
            assert ui.window.get_allocated_width() < 900
        scroll = ui.scroll.get_hadjustment()
        assert scroll.get_upper() <= scroll.get_page_size(), width
    assert art.get_mapped()
    for enabled in (False, True):
        before = ax_appearance.read()
        ax_appearance.store(dict(before, midnight=enabled), before)
        pump(.45)
        assert context.has_class('midnight') == enabled
        assert art.get_mapped() == enabled
    with patch.dict(os.environ, GTK_THEME='HighContrastInverse'):
        ui.window.get_settings().notify('gtk-theme-name')
        pump(.3)
        assert not context.has_class('midnight') and not art.get_mapped()
        assert all(i.get_storage_type() == Gtk.ImageType.ICON_NAME for i in ui.icons.images)
    ui.window.get_settings().notify('gtk-theme-name')
    pump(.3)
    assert context.has_class('midnight') and art.get_mapped()
    print('PASS: responsive layout, health, action routing, preference change and contrast')


def smoke():
    app = Gtk.Application(application_id='local.Center.IconTest', flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.register()
    provider = Gtk.CssProvider()
    provider.load_from_data(ax_center.STYLE)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    ui = ax_center.Center(app)
    ui.open('home')
    pump(.25)
    exercise_overview(ui)
    icons = ui.icons
    assert len(icons.images) == 17
    assert all(i.get_storage_type() == Gtk.ImageType.SURFACE for i in icons.images)
    assert not ui.back.get_sensitive()
    assert not hasattr(ui, 'icon_menu')
    assert {key for key, size in icons.images.values() if size == 20} == set(ui.items)
    ui.search.set_text('Restore')
    ui.back.clicked()
    assert not ui.search.get_text() and ui.current == 'home'
    ui.open('recovery')
    ui.open('recovery')
    ui.back.clicked()
    assert ui.current == 'home' and not ui.back.get_sensitive()
    ui.open('appearance')
    pump(.2)
    desktop, = [w for w in descendants(ui.scroll) if isinstance(w, Gtk.Switch)
                and w.get_accessible().get_name() == 'Midnight Acrylic on desktop']
    apply, = [w for w in descendants(ui.scroll) if isinstance(w, Gtk.Button)
              and w.get_label() == 'Apply surfaces and schedule']
    assert desktop.get_active()
    for enabled in (False, True):
        desktop.set_active(enabled)
        apply.clicked()
        pump(.35)
        assert ax_appearance.read()['midnight_desktop'] == enabled, ui.message.get_text()
        assert ui.window.get_style_context().has_class('midnight')
    assert not any(isinstance(w, Gtk.Label) and 'Control Center icons' in w.get_text()
                   for w in descendants(ui.scroll))
    with patch.object(ax_icons, 'settings_pixbuf', side_effect=ax_icons.GLib.Error('bad data')):
        icons.refresh()
        assert all(i.get_storage_type() == Gtk.ImageType.ICON_NAME for i in icons.images)
    icons.refresh()
    ui.back.clicked()
    pump(.35)
    assert len(icons.images) == 17
    assert all(i.get_storage_type() == Gtk.ImageType.SURFACE for i in icons.images)
    assert ax_icons.CONFIG.read_bytes() == b'{"theme":"glass"}'
    avatar, = [w for w in descendants(ui.window) if isinstance(w, Gtk.Image)
               and w.get_style_context().has_class('avatar')]
    assert avatar.get_storage_type() == Gtk.ImageType.SURFACE
    ui.window.destroy()
    pump(.1)
    assert not icons.images
    print('PASS Settings navigation, legacy preference preservation, account picture and icon fallback')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        appearance = Path(tmp)/'ax-appearance.json'
        (Path(tmp)/'center-icons.json').write_bytes(b'{"theme":"glass"}')
        image = ax_icons.GdkPixbuf.Pixbuf.new(ax_icons.GdkPixbuf.Colorspace.RGB, True, 8, 120, 80)
        image.fill(0x3a885eff)
        image.savev(str(Path(tmp)/'demo.png'), 'png', [], [])
        with (patch.object(ax_account, 'account_photo', return_value=Path(tmp)/'demo.png'),
              patch.object(ax_icons, 'CONFIG', Path(tmp)/'center-icons.json'),
              patch.object(ax_appearance, 'CONFIG', appearance), patch.object(ax_surface, 'CONFIG', appearance)):
            smoke()
