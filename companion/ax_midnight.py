"""Window-local Midnight Acrylic surfaces for the native Control Center."""
from pathlib import Path

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

ART = Path(__file__).resolve().with_name('midnight')


def style(widget, name):
    widget.get_style_context().add_class(name)
    return widget


def flag(widget, name, active):
    ctx = widget.get_style_context()
    if active != ctx.has_class(name):
        (ctx.add_class if active else ctx.remove_class)(name)


def single(text, name):
    label = style(Gtk.Label(label=text, xalign=0), name)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    label.set_width_chars(1)
    label.set_tooltip_text(text)
    return label


def picture(path, size):
    if not path:
        return None
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), size, size, True)
    except (GLib.Error, OSError):
        return None


def account(ui):
    from ax_account import account_photo
    from ax_appearance import CONFIG
    import cairo
    import math
    name = GLib.get_real_name()
    if not name or name == 'Unknown':
        name = GLib.get_user_name()
    row = style(ui.row(14), 'profile')
    avatar = Gtk.Image.new_from_icon_name('avatar-default-symbolic', Gtk.IconSize.DIALOG)
    avatar.set_pixel_size(30)
    avatar.set_size_request(60, 60)
    avatar.set_valign(Gtk.Align.CENTER)
    row.pack_start(style(avatar, 'avatar'), False, False, 0)

    def show_photo(pix):
        if pix is None:
            return
        scale = max(1, avatar.get_scale_factor())
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 60 * scale, 60 * scale)
        surface.set_device_scale(scale, scale)
        cr = cairo.Context(surface)
        cr.arc(30, 30, 30, 0, 2*math.pi)
        cr.clip()
        cr.translate(30, 30)
        factor = 60 / min(pix.get_width(), pix.get_height())
        cr.scale(factor, factor)
        Gdk.cairo_set_source_pixbuf(cr, pix, -pix.get_width()/2, -pix.get_height()/2)
        cr.paint()
        avatar.set_from_surface(surface)

    ui.run(lambda: picture(account_photo(CONFIG.parent), 256), show_photo, window_scope=True)
    labels = ui.box(2)
    labels.set_valign(Gtk.Align.CENTER)
    labels.pack_start(single(name, 'account-name'), False, False, 0)
    labels.pack_start(single('Local account', 'secondary'), False, False, 0)
    row.pack_start(labels, True, True, 0)
    return row


def device_art(ui):
    """Use the local desktop background in the miniature display like Settings."""
    import gnome_wallpaper
    frame = style(Gtk.Box(), 'device')
    art = Gtk.DrawingArea()
    frame.pack_start(art, True, True, 0)
    art.get_accessible().set_name('Current desktop background')
    wallpaper = None

    def loaded(pix):
        nonlocal wallpaper
        wallpaper = pix
        art.queue_draw()

    def paint(widget, cr):
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        if wallpaper:
            cr.save()
            cr.rectangle(0, 0, width, height)
            cr.clip()
            cr.translate(width/2, height/2)
            factor = max(width/wallpaper.get_width(), height/wallpaper.get_height())
            cr.scale(factor, factor)
            Gdk.cairo_set_source_pixbuf(cr, wallpaper, -wallpaper.get_width()/2, -wallpaper.get_height()/2)
            cr.paint()
            cr.restore()
        cr.set_source_rgba(.06, .1, .16, .88)
        cr.rectangle(0, height-7, width, 7)
        cr.fill()
        for i, color in enumerate(((.32,.74,.95), (.97,.73,.28), (.48,.67,.9), (.87,.9,.95))):
            cr.set_source_rgb(*color)
            cr.rectangle(width/2 - 13 + i*7, height-6, 5, 5)
            cr.fill()

    art.connect('draw', paint)
    ui.run(lambda: picture(gnome_wallpaper.current_path(), 384), loaded)
    return frame


def attach(ui):
    from ax_appearance import read
    from ax_surface import watch
    win = ui.window
    provider = Gtk.CssProvider()
    screen = win.get_screen()
    try:
        provider.load_from_path(str(ART/'center.css'))
    except GLib.Error as exc:
        print('Unable to load Midnight Acrylic:', exc)
        return
    # The desktop caption rules are installed as GTK user CSS. Only this
    # window's scoped Settings selectors should supersede those global rules.
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    win.connect('destroy', lambda *_: Gtk.StyleContext.remove_provider_for_screen(screen, provider))
    # GTK 3 looks up this named color on the entry itself.
    placeholder = Gtk.CssProvider()
    placeholder.load_from_data(b'@define-color placeholder_text_color #deebff;')
    search = ui.search.get_style_context() if getattr(ui, 'search', None) else None

    def update(*_):
        try:
            enabled = read().get('midnight', True) is True
        except (OSError, ValueError):
            enabled = False
        acrylic = enabled and not ui.icons.high_contrast()
        flag(win, 'midnight', acrylic)
        if search:
            search.remove_provider(placeholder)
            if acrylic:
                search.add_provider(placeholder, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        ui.icons.refresh()

    def resize(_, rect):
        flag(win, 'compact', rect.width < 1050 or rect.height < 690)

    # Change spacing before the next GTK layout pass.
    win.connect('configure-event', resize)
    theme = win.get_settings()
    handler = theme.connect('notify::gtk-theme-name', update)
    win.connect('destroy', lambda *_: theme.disconnect(handler))
    watch(win, update)
