"""Settings line icons for the native companion and compatibility with older backups."""
import json
import os
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from ax_catalog import PAGES

ROOT = Path(__file__).with_name('center-icons')
CONFIG = Path(os.environ.get('ZORIN11_CONFIG_DIR', Path.home()/'.config/zorin11-hub'))/'center-icons.json'
# Keep old snapshots readable without applying a saved theme to the desktop.
THEMES = frozenset(('outline', 'glass', 'mix', 'system'))
FALLBACK = {key: icon for key, _, icon, *_ in PAGES}
FALLBACK.update(settings='preferences-system', health='emblem-favorite', cpu='computer',
                memory='media-flash', gpu='video-display', storage='drive-harddisk')


def read_theme():
    try:
        if not CONFIG.exists():
            return 'mix'
        if CONFIG.is_symlink() or not CONFIG.is_file():
            return 'system'
        theme = json.loads(CONFIG.read_text())['theme']
        return theme if theme in THEMES else 'system'
    except (KeyError, TypeError, OSError, ValueError):
        return 'system'


def save_theme(theme):
    if theme not in THEMES:
        raise ValueError('Unknown icon theme')
    from ax_recovery_model import atomic_write
    atomic_write(CONFIG, (json.dumps({'theme': theme})+'\n').encode())


def family(theme, navigation):
    if theme == 'mix':
        return 'outline' if navigation else 'glass'
    return theme if theme in THEMES else 'system'


def pixbuf(style, key, pixels, light):
    # Increased contrast on a light GTK surface. Do not alter the SVGs on disk.
    data = (ROOT/style/(key+'.svg')).read_bytes()
    if light and style == 'outline':
        data = data.replace(b'#22d3ee', b'#006b88')
    return GdkPixbuf.Pixbuf.new_from_stream_at_scale(
        Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), pixels, pixels, True, None)


# Same 24-unit grid, stroke weight and category colours as src/settings.jsx,
# src/explorer.jsx (Glyph) and src/settings.css. Scale once at the GTK device scale.
GLYPHS = {
    'home': ('#66b8ed', 'm3 11 9-8 9 8v10H3ZM9 21v-8h6v8'),
    'displays': ('#66b8ed', 'M4 3h16q1 0 1 1v12q0 1-1 1H4q-1 0-1-1V4q0-1 1-1ZM12 17v4M8 21h8'),
    'privacy': ('#84b6f4', 'm12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6Zm-4 10 3 3 5-6'),
    'explorer': ('#e4bd69', 'M3 6h7l2 3h9v11H3ZM3 6V4h7l2 2h7v3'),
    'appearance': ('#c99aef', 'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2Z'
                   'M6 8a2 2 0 1 0 4 0 2 2 0 1 0-4 0M3 18l6-6 4 4 3-5 5 6'),
    'updates': ('#6caeea', 'M20 11a8 8 0 1 1-2.35-4.65L20 8M20 3v5h-5'),
    'tools': ('#84a9ff', 'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z'),
    'profiles': ('#6cc4e9', 'M8 8a4 4 0 1 0 8 0 4 4 0 1 0-8 0M4 22v-2a8 8 0 0 1 16 0v2'),
    'recovery': ('#adb7ec', 'M3 4v5h5M3 9a9 9 0 1 1 1 9M12 7v5l4 2'),
    'reliability': ('#90ce9c', 'M3 4h18v16H3ZM3 13h5l2-5 4 9 2-5h5'),
    'health': ('#90ce9c', 'M12 21 4 13C-2 6 7 0 12 6c5-6 14 0 8 7ZM4 13h5l2-4 3 7 2-3h4'),
    'cpu': ('#66b8ed', 'M5 5h14v14H5ZM9 9h6v6H9ZM9 2v3m6 0V2M9 19v3m6 0v-3M2 9h3m0 6H2M19 9h3m0 6h-3'),
    'gpu': ('#90ce9c', 'M2 4v16M2 6h19v12H2M6 18v2h8v-2M12 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M5 10h4M5 14h4'),
    'memory': ('#c99aef', 'M2 6h20v11H2ZM5 10v3m5-3v3m4-3v3m5-3v3M5 17v2m4-2v2m6-2v2m4-2v2'),
    'storage': ('#c8d2dc', 'M5 5h14q2 0 2 2v10q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM3 14h18M16 17h2'),
}


def settings_pixbuf(key, pixels):
    color, path = GLYPHS[key]
    data = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="1.45" stroke-linejoin="round" stroke-linecap="round">'
            f'<path d="{path}"/></svg>')
    return GdkPixbuf.Pixbuf.new_from_stream_at_scale(
        Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data.encode())), pixels, pixels, True, None)


class SettingsIcons:
    def __init__(self, ui):
        self.ui = ui
        self.images = {}
        self.contrast = Gio.Settings.new('org.gnome.desktop.a11y.interface')
        self.gtk = ui.window.get_settings()
        ui.window.connect('notify::scale-factor', self.refresh)
        ui.window.connect('destroy', lambda *_: self.images.clear())

    def high_contrast(self):
        return (self.contrast.get_boolean('high-contrast') or
                'highcontrast' in os.environ.get('GTK_THEME', '').lower() or
                'highcontrast' in self.gtk.get_property('gtk-theme-name').lower())

    def image(self, key, size):
        image = Gtk.Image()
        self.images[image] = key, size
        image.connect('destroy', lambda w: self.images.pop(w, None))
        self.draw(image)
        return image

    def draw(self, image):
        key, size = self.images[image]
        window = self.ui.window
        if key in GLYPHS and window.get_style_context().has_class('midnight') and not self.high_contrast():
            scale = window.get_scale_factor()
            try:
                icon = settings_pixbuf(key, size * scale)
                image.set_from_surface(Gdk.cairo_surface_create_from_pixbuf(icon, scale, None))
                return
            except GLib.Error:
                pass
        image.set_from_icon_name(FALLBACK[key]+'-symbolic', Gtk.IconSize.MENU)
        image.set_pixel_size(size)

    def refresh(self, *_):
        for image in list(self.images):
            self.draw(image)
