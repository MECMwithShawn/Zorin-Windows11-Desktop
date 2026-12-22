"""Give the GNOME Files window the same finish as Settings and File Explorer.

GTK 4 apps share one user stylesheet, so every rule is scoped to the Files
layout. Files reads the stylesheet when it starts; open windows keep their look
until they are reopened.
"""
import os
from pathlib import Path
import re
import tempfile

CSS = Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'gtk-4.0/gtk.css'
BLOCK = re.compile(r'/\* BEGIN Windows 11 Files \*/.*?/\* END Windows 11 Files \*/\n?', re.S)
ROOT = 'window.view overlay-split-view'
RULES = f'''/* BEGIN Windows 11 Files */
{ROOT} {{ background: linear-gradient(125deg, #233c53, #203448 48%, #192a3b); color: #f4f7fb; }}
{ROOT} > .content-pane, {ROOT} toolbarview, {ROOT} headerbar, {ROOT} tabbar .box,
{ROOT} placessidebar, {ROOT} .navigation-sidebar, {ROOT} .nautilus-list-view,
{ROOT} .nautilus-grid-view, {ROOT} columnview, {ROOT} columnview > listview, {ROOT} gridview {{ background: none; color: inherit; }}
{ROOT} > .sidebar-pane {{ background: #182d42; color: inherit; }}
{ROOT} columnview > header > button {{ background: #203448; color: #c1cdd9; }}
{ROOT} .navigation-sidebar row:selected {{ background: #ffffff1f; color: #ffffff; }}
{ROOT} columnview > listview > row:selected, {ROOT} gridview > child:selected {{ background: #ffffff1f; color: #ffffff; }}
{ROOT} #NautilusPathBar {{ background: #1b1c1e; }}
{ROOT} .floating-bar {{ background: #203448; color: #f4f7fb; }}
/* END Windows 11 Files */
'''


def css(content, enabled):
    content = BLOCK.sub('', content)
    if not enabled:
        return content
    return content + ('\n' if content and not content.endswith('\n') else '') + RULES


def sync(enabled, path=CSS):
    """Update only our block. Leave symlinked dotfiles alone."""
    if path.is_symlink():
        return False
    before = path.read_text() if path.exists() else ''
    return replace(path, before, css(before, enabled))


def replace(path, before, after):
    """Write atomically; an empty stylesheet is removed."""
    if after == before:
        return False
    if not after.strip():
        path.unlink(missing_ok=True)
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.zorin11-')
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(after)
        os.chmod(name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return True


def follow(widget):
    """Track the desktop finish switch and GNOME high contrast."""
    from ax_surface import desktop_state, watch
    from gi.repository import Gio
    import window_style
    interface = Gio.Settings.new('org.gnome.desktop.interface')

    plain = True

    def apply(disabled):
        nonlocal plain
        plain = disabled
        refresh()

    def refresh(*_):
        dark = interface.get_string('color-scheme') == 'prefer-dark'
        try:
            sync(dark and bool(desktop_state(plain)))
            window_style.sync(window_style.wanted(), CSS.parent.parent/'gtk-3.0/gtk.css')
        except (OSError, ValueError) as error:
            print('Files appearance:', error, flush=True)

    watch(widget, apply, require_config=False)
    signal = interface.connect('changed::color-scheme', refresh)
    widget.connect('destroy', lambda *_: interface.disconnect(signal))
