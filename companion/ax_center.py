"""Native, lazy-loaded companion pages. No resident process is required."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib
from pathlib import Path
import sys
import subprocess
import os

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

from ax_catalog import PAGES, LEGACY
from ax_icons import SettingsIcons
import ax_midnight

STYLE = b"""
#center { background: @theme_bg_color; }
#center .sidebar-box { background: alpha(@theme_fg_color, .034);
                       border-right: 1px solid alpha(@theme_fg_color, .09); }
#center .navigation, #center .navigation row { background: transparent; }
#center .navigation row { padding: 10px 12px; margin: 2px 0; border-radius: 7px; }
#center .navigation row:hover { background: alpha(@theme_fg_color,.06); }
#center .navigation row:selected { background: alpha(@theme_selected_bg_color,.18);
    color: @theme_fg_color; box-shadow: inset 3px 0 @theme_selected_bg_color; }
#center .navigation row:selected label { color: @theme_fg_color; }
#center .heading { font-size: 19pt; font-weight: 700; }
#center .kicker { font-weight: bold; font-size: 9pt; letter-spacing: 1px; }
#center .tile { background: alpha(@theme_base_color,.6); padding: 17px 19px;
    border: 1px solid alpha(@theme_fg_color,.09); border-radius: 11px; }
#center .subtitle { font-weight: 600; font-size: 12pt; }
#center .secondary { color: alpha(@theme_fg_color,.75); }
#center button { border-radius: 6px; }
#center .tile button { padding: 6px 12px; }
#center progressbar trough, #center progressbar progress { min-height: 5px; border-radius: 5px; }
"""


def styled(widget, name):
    widget.get_style_context().add_class(name)
    return widget


def matches(query, entry):
    key, title, _, _, _, aliases = entry
    index = f'{key} {title} {aliases}'.casefold()
    return all(word in index for word in query.casefold().split())


class SettingsContent(Gtk.Box):
    """Keep the page centred without increasing the window's minimum width."""
    def do_size_allocate(self, rect):
        if rect.width > 1080:
            rect = rect.copy()
            rect.x += (rect.width - 1080) // 2
            rect.width = 1080
        Gtk.Box.do_size_allocate(self, rect)


class PageHost:
    """Own native widgets and worker lifetimes for one Settings window."""
    def setup(self, window):
        self.window = window
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='center')
        self.closed = False
        self.pending = 0
        self.running_actions = set()
        self.folder = None
        self.current = None
        self.generation = 0
        self.timeout = 0
        self.window.connect('destroy', self.close)

    def clear_page(self):
        self.generation += 1
        self.current = None
        self.note.set_reveal_child(False)
        previous = self.scroll.get_child()
        if previous:
            # A viewport can detach its child without destroying it while
            # dashboard workers still hold references to that page.
            if isinstance(previous, Gtk.Viewport) and previous.get_child():
                previous.get_child().destroy()
            previous.destroy()

    def render(self, page, primary=False):
        self.clear_page()
        self.current = page
        _, title, _, module, method, _ = next(row for row in PAGES if row[0] == page)
        try:
            view = getattr(importlib.import_module(module), method)(self)
        except Exception as exc:
            view = self.label(f'Unable to load {title}. {exc}')
            print(view.get_text(), file=sys.stderr)
        self.scroll.add(view)
        self.scroll.show_all()
        self.scroll.get_vadjustment().set_value(0)
        if primary and hasattr(view, 'primary_action'):
            view.primary_action()

    def run(self, worker, done, *, key=None, window_scope=False):
        if key is not None:
            if key in self.running_actions:
                return False
            self.running_actions.add(key)
        generation = self.generation
        self.pending += 1
        self.spinner.start()

        def finish(job):
            self.running_actions.discard(key)
            if self.closed:
                return
            self.pending -= 1
            if not self.pending:
                self.spinner.stop()
            try:
                value = job.result()
                if window_scope or generation == self.generation:
                    done(value)
            except Exception as exc:
                self.notify(str(exc) or 'The operation could not be completed.')

        try:
            job = self.pool.submit(worker)
        except Exception:
            self.running_actions.discard(key)
            self.pending -= 1
            if not self.pending:
                self.spinner.stop()
            raise
        job.add_done_callback(lambda job: GLib.idle_add(finish, job))
        return True

    def close(self, *_):
        self.closed = True
        if self.timeout:
            GLib.source_remove(self.timeout)
        self.pool.shutdown(wait=False, cancel_futures=True)

    def notify(self, text):
        self.message.set_text(str(text)[:650])
        self.note.set_reveal_child(True)
        if self.timeout:
            GLib.source_remove(self.timeout)

        def hide():
            self.timeout = 0
            self.note.set_reveal_child(False)
        self.timeout = GLib.timeout_add_seconds(10, hide)

    def confirm(self, title, detail):
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True,
                                   message_type=Gtk.MessageType.QUESTION, text=title)
        dialog.format_secondary_text(detail)
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        dialog.add_button('Continue', Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        try:
            return dialog.run() == Gtk.ResponseType.OK
        finally:
            dialog.destroy()

    @staticmethod
    def box(spacing=12):
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)

    @staticmethod
    def row(spacing=8):
        return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)

    @staticmethod
    def label(text):
        label = Gtk.Label(label=str(text), xalign=0, wrap=True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_max_width_chars(65)
        return label

    def button(self, text, callback):
        button = Gtk.Button.new_with_label(text)

        def clicked(*_):
            try:
                callback()
            except Exception as exc:
                self.notify(str(exc))
        button.connect('clicked', clicked)
        return button

    def card(self, parent, title, description='', icon=None):
        card = styled(self.box(9), 'tile')
        parent.pack_start(card, False, False, 0)
        heading = styled(self.label(title), 'subtitle')
        if icon:
            row = self.row(10)
            row.pack_start(self.icons.image(icon, 22), False, False, 0)
            row.pack_start(heading, True, True, 0)
            heading = row
        card.pack_start(heading, False, False, 0)
        if description:
            card.pack_start(styled(self.label(description), 'secondary'), False, False, 0)
        return card


class Center(PageHost):
    """Independent rescue console for systems where WebKit cannot start."""
    def __init__(self, app):
        self.window = w = Gtk.ApplicationWindow(application=app)
        w.set_name('center')
        w.set_default_size(1152, 730)
        w.set_icon_name('preferences-system')
        self.setup(w)
        bar = Gtk.HeaderBar(show_close_button=True, has_subtitle=False)
        bar.set_custom_title(Gtk.Box())
        w.set_titlebar(bar)
        w.set_title('Desktop Recovery')
        self.icons = SettingsIcons(self)
        self.history = []
        self.back = Gtk.Button.new_from_icon_name('go-previous-symbolic', Gtk.IconSize.MENU)
        self.back.set_sensitive(False)
        self.back.set_tooltip_text('Back (Alt+Left)')
        self.back.get_accessible().set_name('Back')
        self.back.connect('clicked', self.go_back)
        bar.pack_start(self.back)
        bar.pack_start(styled(Gtk.Label(label='Desktop Recovery'), 'caption'))
        self.spinner = Gtk.Spinner()

        refresh = Gtk.Button.new_from_icon_name('view-refresh-symbolic', Gtk.IconSize.BUTTON)
        refresh.set_tooltip_text('Reload page (Ctrl+R)')
        refresh.get_accessible().set_name('Reload page')
        refresh.connect('clicked', lambda *_: self.open(self.current))
        refresh.get_image().set_pixel_size(16)
        styled(refresh, 'reload')
        split = self.row(0)
        w.add(split)
        sidebar = styled(self.box(0), 'sidebar-box')
        sidebar.set_size_request(218, -1)
        split.pack_start(sidebar, False, False, 0)
        inner = self.box(18)
        inner.set_border_width(0)
        sidebar.pack_start(inner, True, True, 0)
        inner.pack_start(ax_midnight.account(self), False, False, 0)
        self.search = Gtk.SearchEntry(placeholder_text='Find a setting')
        self.search.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, None)
        self.search.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, 'system-search-symbolic')
        self.search.set_width_chars(12)
        self.search.get_accessible().set_name('Find a setting')
        inner.pack_start(self.search, False, False, 0)
        self.nav = styled(Gtk.ListBox(), 'navigation')
        self.nav.set_activate_on_single_click(True)
        navscroll = Gtk.ScrolledWindow()
        navscroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        navscroll.add(self.nav)
        inner.pack_start(navscroll, True, True, 0)
        self.items = {}
        for entry in PAGES:
            key, title = entry[:2]
            line = self.row(15)
            line.pack_start(self.icons.image(key, 20), False, False, 0)
            line.pack_start(Gtk.Label(label=title, xalign=0), True, True, 0)
            item = Gtk.ListBoxRow()
            item.entry = entry
            item.add(line)
            self.nav.add(item)
            self.items[key] = item
        self.nav.set_filter_func(lambda r: matches(self.search.get_text(), r.entry))
        self.nav.connect('row-activated', lambda _, row: self.open(row.entry[0]))

        def searching(entry):
            self.back.set_sensitive(bool(entry.get_text() or self.history))
            self.nav.invalidate_filter()
            if not entry.get_text():
                entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, 'system-search-symbolic')

        self.search.connect('changed', searching)
        self.search.connect('activate', self.find)
        self.search.connect('stop-search', lambda *_: self.search.set_text(''))
        content = styled(SettingsContent(orientation=Gtk.Orientation.VERTICAL), 'content')
        content.set_border_width(16)
        split.pack_start(content, True, True, 0)
        self.title = styled(self.label(''), 'heading')
        titlebar = styled(self.row(), 'page-title')
        titlebar.pack_start(self.title, True, True, 0)
        titlebar.pack_end(refresh, False, False, 0)
        titlebar.pack_end(self.spinner, False, False, 0)
        content.pack_start(titlebar, False, False, 0)
        self.note = Gtk.Revealer()
        self.message = styled(self.label(''), 'secondary')
        self.note.add(self.message)
        content.pack_start(self.note, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        content.pack_start(self.scroll, True, True, 0)
        w.connect('key-press-event', self.key)
        ax_midnight.attach(self)
        w.show_all()
        self.items['home'].grab_focus()

    def go_back(self, *_):
        if self.search.get_text():
            self.search.set_text('')
        elif self.history:
            self.open(self.history.pop(), remember=False)

    def key(self, _window, event):
        if event.state & Gdk.ModifierType.MOD1_MASK and event.keyval == Gdk.KEY_Left:
            self.go_back()
            return True
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            key = Gdk.keyval_to_lower(event.keyval)
            if key == Gdk.KEY_f:
                self.search.grab_focus()
                return True
            if key == Gdk.KEY_r:
                self.open(self.current)
                return True
        return False

    def find(self, entry):
        for row in self.items.values():
            if matches(entry.get_text(), row.entry):
                self.open(row.entry[0])
                return
        self.notify('No matching page')

    def open(self, page, *, primary=False, remember=True):
        if page not in self.items:
            self.notify('This component is unavailable.')
            return
        if remember and self.current and page != self.current:
            self.history = self.history[-49:] + [self.current]
        self.search.set_text('')
        self.back.set_sensitive(bool(self.history))
        self.nav.select_row(self.items[page])
        self.title.set_text(self.items[page].entry[1])
        self.render(page, primary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', nargs='?', choices=[row[0] for row in PAGES], default='home')
    parser.add_argument('--folder', type=Path, help='Initial folder for the file tools page')
    parser.add_argument('--standalone-recovery', action='store_true',
                        help='Open recovery tools independently of the Settings host')
    args = parser.parse_args()
    if not args.standalone_recovery:
        command = [sys.executable, str(Path(__file__).with_name('app.py')),
                   '--settings', LEGACY.get(args.page, args.page)]
        if args.page == 'explorer' and args.folder and args.folder.is_absolute():
            command.extend(['--folder', str(args.folder)])
        return subprocess.call(command, env=dict(os.environ, GDK_BACKEND='x11'))
    args.page = 'recovery'
    app = Gtk.Application(application_id='local.zorin11.Recovery', flags=Gio.ApplicationFlags.NON_UNIQUE)

    def activate(app):
        css = Gtk.CssProvider()
        css.load_from_data(STYLE)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        app.center = Center(app)
        from ax_surface import configure_center
        configure_center(app.center.window)
        app.center.open(args.page)
        app.center.window.present()

    app.connect('activate', activate)
    return app.run([sys.argv[0]])


if __name__ == '__main__':
    raise SystemExit(main())
