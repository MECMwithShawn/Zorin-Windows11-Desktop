"""Update presentation on open WebKit and GTK windows without reloading content."""
import os
import re
from pathlib import Path

from gi.repository import Gio, GLib

CONFIG = Path(os.environ.get('ZORIN11_CONFIG_DIR', Path.home()/'.config/zorin11-hub'))/'ax-appearance.json'
RULES = {
    '--accent': r'#[a-fA-F0-9]{6}',
    '--ax-radius': r'\d{1,2}px',
    '--ax-panel': r'rgba\([0-9., ]{7,32}\)',
    '--ax-blur': r'\d{1,2}px',
    '--ax-menu-height': r'\d{1,2}px',
    '--ax-speed': r'\d{1,4}ms',
}


def stylesheet(values):
    if not values:
        return ''
    pairs = [f'{key}:{value}' for key, value in values.items()
             if key in RULES and isinstance(value, str) and re.fullmatch(RULES[key], value)]
    if not pairs:
        return ''
    return ':root{' + ';'.join(pairs) + '}' + """
    .settings-shell { --accent: inherit !important }
    button:focus-visible { outline-color: var(--accent) !important }
    input:focus, .search-box { border-bottom-color: var(--accent) !important }
    .setting-text-link, .search-box>svg { color: var(--accent) !important }
    .start-shell, .quick-shell, .notifications-shell, .session-menu,
    .context-menu, .explorer-menu, .setting-card, .file-modal form {
        border-radius: var(--ax-radius) !important;
    }
    .session-menu, .context-menu, .explorer-menu,
    .quick-shell::after, .start-shell::after {
        background-color: var(--ax-panel) !important;
        -webkit-backdrop-filter: blur(var(--ax-blur));
        backdrop-filter: blur(var(--ax-blur));
    }
    .start-shell::before, .quick-shell::before {
        filter: blur(var(--ax-blur)) saturate(1.15) !important;
    }
    .explorer-menu>button, .session-menu>button, .context-menu>button {
        min-height: var(--ax-menu-height) !important;
    }
    @media (prefers-reduced-motion: no-preference) {
        html:not([data-reduced-motion]) button { transition-duration: var(--ax-speed) !important }
    }
    """


def watch(widget, apply, *, require_config=True):
    """Atomic settings replaces can generate several directory events."""
    contrast = Gio.Settings.new('org.gnome.desktop.a11y.interface')
    pending = 0

    def reload():
        nonlocal pending
        pending = 0
        try:
            apply(contrast.get_boolean('high-contrast') or (require_config and not CONFIG.is_file()))
        except (OSError, ValueError, GLib.Error):
            apply(True)

    def schedule(*_):
        nonlocal pending
        if not pending:
            pending = GLib.timeout_add(125, reload)

    def changed(_monitor, file, other, _event):
        if any(f and f.get_path() == str(CONFIG) for f in (file, other)):
            schedule()

    def close(*_):
        if pending:
            GLib.source_remove(pending)
        contrast.disconnect(signal)
        if monitor:
            monitor.cancel()

    try:
        monitor = Gio.File.new_for_path(str(CONFIG.parent)).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        monitor.connect('changed', changed)
    except GLib.Error:
        monitor = None
    signal = contrast.connect('changed::high-contrast', schedule)
    widget.connect('destroy', close)
    reload()


def desktop_state(disabled):
    if disabled:
        return None
    from ax_appearance import read
    state = read()
    return state if state['midnight_desktop'] else None


def desktop_css(state):
    if not state:
        return ''
    folder = Path(__file__).with_name('midnight')
    css = (folder/'desktop.css').read_text()
    if state['enabled'] and state['material'] == 'solid':
        css += ':root { --midnight-base: #203448; --midnight-veil: none; --glass-image: none !important; }'
    elif state['enabled'] and state['material'] == 'frost':
        css += ':root { --midnight-veil: linear-gradient(125deg, #233c53bf, #203448cc 48%, #192a3bd1); }'
    return css


def configure_web(widget, manager):
    from gi.repository import WebKit2
    sheet = None

    def apply(disabled):
        nonlocal sheet
        if sheet:
            manager.remove_style_sheet(sheet)
            sheet = None
        widget.midnight_desktop = False
        if not disabled:
            from ax_appearance import web_style
            desktop = desktop_css(desktop_state(disabled))
            widget.midnight_desktop = bool(desktop)
            css = stylesheet(web_style()) + desktop
            if css:
                sheet = WebKit2.UserStyleSheet.new(
                    css, WebKit2.UserContentInjectedFrames.TOP_FRAME,
                    WebKit2.UserStyleLevel.USER, None, None)
                manager.add_style_sheet(sheet)

    watch(widget, apply, require_config=False)


def configure_center(window):
    from gi.repository import Gtk
    provider = Gtk.CssProvider()
    screen = window.get_screen()
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
    window.connect('destroy', lambda *_: Gtk.StyleContext.remove_provider_for_screen(screen, provider))

    def apply(disabled):
        if disabled:
            provider.load_from_data(b'')
        else:
            from ax_appearance import center_css
            provider.load_from_data(center_css().encode())
    watch(window, apply)
