"""Apply GNOME accessibility preferences to the companion's custom surfaces."""

from pathlib import Path

from gi.repository import Gio

from gnome_bridge import active as is_gnome


_CONTRAST = 'org.gnome.desktop.a11y.interface'
_MOTION = 'org.gnome.desktop.interface'
_REDUCED_MOTION = """
*, *::before, *::after {
    animation: none !important;
    transition: none !important;
    scroll-behavior: auto !important;
}
"""


def _watch(widget, schema, key, apply):
    settings = Gio.Settings.new(schema)

    def changed(*_):
        apply(settings.get_boolean(key))

    changed()
    handler = settings.connect('changed::' + key, changed)
    widget.connect('destroy', lambda *_: settings.disconnect(handler))


def configure_web(widget, manager):
    if not is_gnome():
        return
    from gi.repository import WebKit2

    def follow(schema, key, css, enabled):
        sheet = WebKit2.UserStyleSheet.new(
            css, WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserStyleLevel.USER, None, None)
        installed = False

        def update(value):
            nonlocal installed
            wanted = value == enabled
            if wanted and not installed:
                manager.add_style_sheet(sheet)
            elif installed and not wanted:
                manager.remove_style_sheet(sheet)
            installed = wanted

        _watch(widget, schema, key, update)

    from ax_surface import configure_web as apply_material
    apply_material(widget, manager)
    contrast_css = Path(__file__).with_name('high-contrast.css').read_text()
    follow(_CONTRAST, 'high-contrast', contrast_css, True)
    follow(_MOTION, 'enable-animations', _REDUCED_MOTION, False)


def configure_native(widget):
    if not is_gnome():
        return
    context = widget.get_style_context()

    def update(high_contrast):
        if high_contrast:
            context.add_class('z11-high-contrast')
        else:
            context.remove_class('z11-high-contrast')

    _watch(widget, _CONTRAST, 'high-contrast', update)

    from ax_surface import desktop_state, watch

    def material(disabled):
        state = desktop_state(disabled)
        for name, enabled in (
            ('z11-midnight', bool(state)),
            ('z11-solid', state and state['enabled'] and state['material'] == 'solid'),
        ):
            if enabled:
                context.add_class(name)
            else:
                context.remove_class(name)

    watch(widget, material, require_config=False)


# Scope these rules to desktop utilities. System apps and authentication dialogs
# must continue to use their own theme, even in the same GTK process.
_TOOL_STYLE = b"""
.z11-tool.z11-midnight {
    background: linear-gradient(125deg, #233c53, #203448 48%, #192a3b);
    color: #f4f7fb;
}
.z11-tool.z11-midnight.z11-solid { background: #203448; }
.z11-tool.z11-midnight headerbar { background: linear-gradient(110deg, #2b445c, #1a2f43); color: #f4f7fb; }
.z11-tool.z11-midnight .muted { color: #c1cdd9; }
.z11-tool.z11-midnight .card, .z11-tool.z11-midnight list,
.z11-tool.z11-midnight treeview, .z11-tool.z11-midnight textview text {
    background: #293e51;
    color: #f4f7fb;
    border-color: rgba(255,255,255,.12);
}
.z11-tool.z11-midnight paned separator, .z11-tool.z11-midnight .dialog-action-area {
    background: #1a2f43;
}
.z11-tool.z11-midnight button:not(.titlebutton):not(.suggested-action):not(.destructive-action):not(:disabled) {
    background: rgba(255,255,255,.07);
    color: #f4f7fb;
    border-color: rgba(255,255,255,.14);
}
.z11-tool.z11-midnight button:not(.titlebutton):not(.suggested-action):not(.destructive-action):hover,
.z11-tool.z11-midnight row:hover { background: rgba(255,255,255,.12); }
.z11-tool.z11-midnight button:not(.titlebutton):disabled {
    background: rgba(255,255,255,.04);
    border-color: rgba(255,255,255,.08);
    color: #95a8ba;
}
.z11-tool.z11-midnight treeview:selected, .z11-tool.z11-midnight row:selected {
    background: #3d566d;
    color: #fff;
}
.z11-tool.z11-midnight entry { background: #1b1c1e; color: #f4f7fb; }
.z11-tool.z11-midnight entry:focus { border-bottom-color: #60cdff; }
"""


def configure_tool(window):
    if not is_gnome():
        return
    from gi.repository import Gtk
    provider = Gtk.CssProvider()
    provider.load_from_data(_TOOL_STYLE)
    screen = window.get_screen()
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
    window.connect('destroy', lambda *_: Gtk.StyleContext.remove_provider_for_screen(screen, provider))
    window.get_style_context().add_class('z11-tool')
    configure_native(window)
