"""Explorer's two-pane tools. Explicit user actions only, with in-window history."""
from base64 import b64decode
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

import ax_explorer_model as files
import file_preview


def pack(box, widget, expand=False):
    box.pack_start(widget, expand, expand, 0)
    return widget


def quantity(number):
    return f"{number} item" + ('' if number == 1 else 's')


def combo(values, selected=None):
    menu = Gtk.ComboBoxText()
    for item in values:
        menu.append_text(item)
    menu.set_active(list(values).index(selected) if selected in values else 0)
    return menu


def scroll(widget, height=285):
    view = Gtk.ScrolledWindow()
    view.set_min_content_height(height)
    view.set_shadow_type(Gtk.ShadowType.IN)
    view.add(widget)
    return view


def text_panel(text, height=235):
    view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                        left_margin=10, right_margin=10, top_margin=8, bottom_margin=8)
    view.get_buffer().set_text(text)
    return scroll(view, height)


def dialog(ui, title, content, apply=None, width=540):
    box = Gtk.Dialog(title=title, transient_for=ui.window, modal=True, destroy_with_parent=True)
    box.set_default_size(width, -1)
    box.add_button('Cancel' if apply else 'Close', Gtk.ResponseType.CANCEL)
    if apply:
        box.add_button(apply, Gtk.ResponseType.OK)
    box.get_content_area().set_border_width(16)
    pack(box.get_content_area(), content, True)
    box.show_all()
    try:
        return box.run() == Gtk.ResponseType.OK
    finally:
        # Detach the content so callers can still read the controls on return.
        box.get_content_area().remove(content)
        box.destroy()


def preview(ui, item):
    if not item.regular:
        ui.notify('Choose a regular file to preview.')
        return

    def display(result):
        if result['kind'] == 'image':
            loader = GdkPixbuf.PixbufLoader.new_with_type('png')
            loader.write(b64decode(result['image'].split(',', 1)[1]))
            loader.close()
            pic = loader.get_pixbuf()
            factor = max(1, pic.get_width() / 620, pic.get_height() / 420)
            pic = pic.scale_simple(max(1, int(pic.get_width() / factor)),
                                   max(1, int(pic.get_height() / factor)), GdkPixbuf.InterpType.BILINEAR)
            content = ui.box()
            pack(content, Gtk.Image.new_from_pixbuf(pic))
            if result.get('note'):
                pack(content, ui.label(result['note']))
        elif result['kind'] == 'text':
            content = text_panel(result['text'] + ('\n… Preview truncated' if result.get('truncated') else ''), 365)
        else:
            ui.notify(result['message'])
            return
        dialog(ui, item.path.name, content, width=650)

    def read():
        files.check_entry(item)
        return file_preview.read(str(item.path))
    ui.run(read, display)


class Pane:
    def __init__(self, work, box, side, folder):
        self.work = work
        self.ui = ui = work.ui
        self.folder = None
        self.serial = 0
        self.side = side
        self.view = {}
        outer = pack(box, ui.box(7), True)
        line = pack(outer, ui.row(4))
        up = pack(line, Gtk.Button.new_from_icon_name('go-up-symbolic', Gtk.IconSize.MENU))
        up.set_tooltip_text('Parent folder')
        up.get_accessible().set_name('Parent folder')
        up.connect('clicked', lambda *_: self.folder and self.load(self.folder.parent))
        self.address = pack(line, Gtk.Entry(), True)
        self.address.set_width_chars(8)
        self.address.set_tooltip_text('Folder path · Ctrl+L')
        self.address.get_accessible().set_name(side + ' folder path')
        self.address.connect('activate', self.enter)
        pack(line, ui.button('View', self.options))
        self.store = Gtk.ListStore(str, str, str, str, str, str, object)
        tree = self.tree = Gtk.TreeView(model=self.store)
        tree.get_accessible().set_name(side + ' files')
        tree.set_search_column(1)
        tree.set_tooltip_column(5)
        name = Gtk.TreeViewColumn(side)
        icon = Gtk.CellRendererPixbuf()
        name.pack_start(icon, False)
        name.add_attribute(icon, 'icon-name', 0)
        color = Gtk.CellRendererText()
        name.pack_start(color, False)
        name.set_cell_data_func(color, self.color)
        label = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.MIDDLE)
        name.pack_start(label, True)
        name.add_attribute(label, 'text', 1)
        name.set_expand(True)
        name.set_min_width(100)
        tree.append_column(name)
        for title, key, width in [('Tag', 2, 60), ('Size', 3, 74), ('Sync', 4, 73)]:
            column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END), text=key)
            column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            column.set_fixed_width(width)
            column.set_resizable(True)
            tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        tree.connect('row-activated', self.activate)
        tree.connect('focus-in-event', self.focus)
        tree.connect('key-press-event', self.key)
        pack(outer, scroll(tree), True)
        self.summary = pack(outer, ui.label('Loading…'))
        tree.get_selection().connect('changed', self.count)
        self.load(folder)

    @staticmethod
    def color(_column, cell, model, it, _data):
        color = model[it][6].color
        cell.set_property('text', '●' if color else '')
        cell.set_property('foreground', color or None)

    def focus(self, *_):
        self.work.side.set_active(0 if self.side == 'Left' else 1)
        return False

    def selected(self):
        model, indices = self.tree.get_selection().get_selected_rows()
        return [model[i][6] for i in indices]

    def count(self, selector):
        selected = selector.count_selected_rows()
        self.summary.set_text(f'{selected} selected' if selected else quantity(len(self.store)))

    def key(self, _tree, event):
        if event.keyval == Gdk.KEY_space and not event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
            items = self.selected()
            if len(items) == 1:
                preview(self.ui, items[0])
            return True
        return False

    def activate(self, _tree, path, _column):
        entry = self.store[path][6]
        if entry.folder:
            self.load(entry.path)
        else:
            preview(self.ui, entry)

    def enter(self, *_):
        try:
            folder = Path(self.address.get_text()).expanduser()
            if not folder.is_absolute():
                raise ValueError('Enter an absolute folder path.')
            self.load(folder)
        except (RuntimeError, ValueError) as exc:
            self.ui.notify(str(exc))

    def load(self, folder):
        self.serial += 1
        serial = self.serial
        self.folder = None
        self.address.set_text(str(folder))
        self.address.set_position(-1)
        self.store.clear()
        self.summary.set_text('Waiting for folder…')

        def apply(result):
            if serial != self.serial:
                return
            if isinstance(result, str):
                self.summary.set_text(result[:155])
                return
            self.folder, entries, self.view, skipped, clipped = result
            self.address.set_text(str(self.folder))
            self.address.set_position(-1)
            self.tree.set_model(None)
            for item in entries:
                icon = 'folder' if item.folder else ('text-x-generic' if item.regular else 'emblem-symbolic-link')
                size = GLib.format_size(item.version[3]) if item.regular else ''
                self.store.append((icon, item.path.name, item.tag, size, item.sync,
                                   f'{item.path.name}\n{item.tag}   {size}   {item.sync}'.strip(), item))
            self.tree.set_model(self.store)
            self.tree.get_column(1).set_visible(any(item.tag for item in entries))
            self.tree.get_column(3).set_visible(any(item.sync for item in entries))
            note = ' · list limited to 5,000' if clipped else ''
            self.summary.set_text(quantity(len(entries)) + note + (f' · {skipped} skipped' if skipped else ''))

        def read():
            try:
                return files.listing(folder)
            except (OSError, ValueError, RuntimeError) as error:
                return str(error)
        self.ui.run(read, apply)

    def options(self):
        if not self.folder:
            raise ValueError('Open a valid folder first.')
        form = self.ui.box()
        pack(form, self.ui.label('Sort this folder by'))
        order = pack(form, combo(files.SORT, self.view.get('sort')))
        hidden = pack(form, Gtk.CheckButton(label='Show hidden items'))
        hidden.set_active(bool(self.view.get('hidden')))
        if dialog(self.ui, 'Folder view', form, 'Save', 360):
            files.save('views', [self.folder], dict(sort=order.get_active_text(), hidden=hidden.get_active()))
            self.work.reload()


class Workbench:
    def __init__(self, ui):
        self.ui = ui
        self.page = ui.box()
        if not hasattr(ui, 'file_history'):
            ui.file_history = []
        self.history = ui.file_history
        controls = pack(self.page, ui.row())
        self.side = pack(controls, combo(('Left', 'Right')))
        self.side.get_accessible().set_name('Source pane')
        for label, callback in [('Copy across', lambda: self.transfer('Copy')),
                                ('Move across', lambda: self.transfer('Move')),
                                ('Rename', self.rename), ('Tag', self.tag)]:
            pack(controls, ui.button(label, callback))
        panes = pack(self.page, ui.row(12))
        panes.set_homogeneous(True)
        first = getattr(ui, 'folder', None) or Path.home()
        self.panes = (Pane(self, panes, 'Left', first), Pane(self, panes, 'Right', Path.home()))
        self.side.connect('changed', self.highlight)
        self.highlight()
        handler = ui.window.connect('key-press-event', self.key)
        self.page.connect('destroy', lambda *_: ui.window.disconnect(handler))
        pack(self.page, ui.label('Select a source pane. Press Space to preview or Ctrl+L to enter a folder path.'))
        card = ui.card(self.page, 'Folder tools')
        line = pack(card, ui.row())
        pack(line, ui.button('Disk usage', lambda: self.analyze(False)))
        pack(line, ui.button('Find duplicates', lambda: self.analyze(True)))
        pack(line, ui.button('Network favorites', self.network))
        line = pack(card, ui.row())
        pack(line, ui.button('History', self.log))
        self.undo_button = pack(line, ui.button('Undo last item', self.undo))
        self.undo_button.set_sensitive(bool(self.history))
        self.status = pack(line, ui.label('History lasts until you close this window.'), True)

    def highlight(self, *_):
        for index, pane in enumerate(self.panes):
            active = index == self.side.get_active()
            pane.tree.get_column(0).set_title(pane.side + (' · Source' if active else ''))

    def key(self, _window, event):
        if (event.state & Gdk.ModifierType.CONTROL_MASK and
                Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_l):
            field = self.panes[self.side.get_active()].address
            field.grab_focus()
            field.select_region(0, -1)
            return True
        return False

    def reload(self):
        for pane in self.panes:
            if pane.folder:
                pane.load(pane.folder)

    def current(self):
        pane = self.panes[self.side.get_active()]
        if not pane.folder or pane.address.get_text() != str(pane.folder):
            raise ValueError('Press Enter to load the source folder first.')
        return pane

    def selected(self):
        items = self.current().selected()
        if not items:
            raise ValueError('Select one or more items in the source pane.')
        return items

    def transfer(self, action):
        items = self.selected()
        target = self.panes[1 - self.side.get_active()]
        if not target.folder or target.address.get_text() != str(target.folder):
            raise ValueError('Press Enter to load the destination first.')
        if self.current().folder == target.folder:
            raise ValueError('Choose a different destination folder.')
        detail = f'From {self.current().folder}\nTo {target.folder}\n\n'
        detail += '\n'.join(item.path.name for item in items[:6])
        if len(items) > 6:
            detail += f'\n… plus {len(items) - 6} more'
        detail += '\n\nExisting items are never replaced. Cloud items may download or sync.'
        if self.ui.confirm(f'{action} {quantity(len(items))}?', detail):
            self.apply(action, [(item, target.folder / item.path.name) for item in items])

    def rename(self):
        items = self.selected()
        form = self.ui.box()
        entries = []
        for title in ('Add prefix', 'Find text', 'Replace with'):
            field = pack(form, Gtk.Entry(placeholder_text=title))
            field.get_accessible().set_name(title)
            entries.append(field)
        review = pack(form, text_panel('', 180))
        text = review.get_child().get_buffer()
        def update(*_):
            try:
                changes = files.rename_plan(items, *(field.get_text() for field in entries))
                text.set_text('\n'.join(f'{src.path.name}   →   {dst.name}' for src, dst in changes))
            except ValueError as exc:
                text.set_text(str(exc))
        for field in entries:
            field.connect('changed', update)
        update()
        pack(form, self.ui.label('Preview includes extensions. Existing files will never be overwritten.'))
        if dialog(self.ui, 'Bulk rename', form, 'Rename'):
            self.apply('Rename', files.rename_plan(items, *(field.get_text() for field in entries)))

    def tag(self):
        items = self.selected()
        form = self.ui.box()
        pack(form, self.ui.label('Colors and tags are saved on this computer by path. Leave both blank to clear.'))
        color = next((name for name, value in files.COLORS.items() if value == items[0].color), 'None')
        colors = pack(form, combo(files.COLORS, color))
        label = pack(form, Gtk.Entry(placeholder_text='Tag', max_length=64))
        label.set_text(items[0].tag)
        if dialog(self.ui, 'Color and tag', form, 'Apply', 410):
            value = dict(color=colors.get_active_text(), tag=label.get_text().strip())
            files.save('tags', [item.path for item in items],
                       value if value['color'] != 'None' or value['tag'] else None)
            self.reload()

    def pending(self, title):
        # Keep the operation's history intact while the worker owns the selection.
        busy = Gtk.Dialog(title=title, transient_for=self.ui.window, modal=True,
                          deletable=False, destroy_with_parent=True)
        body = busy.get_content_area()
        body.set_border_width(18)
        pack(body, self.ui.label('Checking files and preserving changes…'))
        spinner = pack(body, Gtk.Spinner())
        spinner.start()
        busy.show_all()
        return busy

    def apply(self, action, changes):
        busy = self.pending(action)

        def finish(result):
            completed, error = result
            self.history.extend(completed)
            busy.destroy()
            self.undo_button.set_sensitive(bool(self.history))
            self.status.set_text(f'{action} · {len(completed)} of {len(changes)} completed')
            if error:
                self.ui.notify(error)
            self.reload()
        def worker():
            try:
                return files.batch(action, changes)
            except Exception as error:
                return [], str(error)
        self.ui.run(worker, finish)

    def log(self):
        lines = [f'{op.action}   {op.original.path}\n    → {op.result.path}' for op in reversed(self.history)]
        dialog(self.ui, 'Pending undo history', text_panel('\n\n'.join(lines) or 'No operations in this window.'))

    def undo(self):
        if not self.history:
            return
        op = self.history[-1]
        detail = (f'Move the copy to Trash?\n{op.result.path}' if op.action == 'Copy'
                  else f'Move {op.result.path} back to\n{op.original.path}?')
        if not self.ui.confirm('Undo ' + op.action.lower(), detail):
            return
        busy = self.pending('Undo')

        def worker():
            try:
                files.undo(op)
            except Exception as error:
                return str(error)

        def done(error):
            busy.destroy()
            if error:
                self.ui.notify(error)
                return
            self.history.pop()
            self.status.set_text('Undone')
            self.undo_button.set_sensitive(bool(self.history))
            self.reload()
        self.ui.run(worker, done)

    def analyze(self, duplicates):
        source = self.current().folder

        def display(result):
            sizes, groups, skipped, partial = result
            form = self.ui.box()
            pack(form, self.ui.label(f'{source}\nVisible local files only. Links, hidden items and other filesystems are excluded.'))
            if partial or skipped:
                pack(form, self.ui.label(f'Partial scan · {skipped} unavailable. Limits are 20,000 items, 1 GiB of hashing and 12 seconds.'))
            if duplicates:
                lines = [f'{GLib.format_size(size)} each\n' + '\n'.join(str(p.relative_to(source)) for p in paths)
                         for size, paths in groups]
                pack(form, text_panel('\n\n'.join(lines) or 'No identical nonempty files found.'))
            else:
                total = sum(size for _, size in sizes)
                pack(form, self.ui.label(f'{GLib.format_size(total)} logical size · largest 10 items'))
                for name, size in sizes[:10]:
                    row = pack(form, self.ui.row())
                    label = pack(row, self.ui.label(name), True)
                    label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
                    label.set_max_width_chars(26)
                    label.set_tooltip_text(name)
                    bar = pack(row, Gtk.ProgressBar(valign=Gtk.Align.CENTER))
                    bar.set_fraction(size / max(1, total))
                    pack(row, self.ui.label(GLib.format_size(size)))
            dialog(self.ui, 'Duplicate files' if duplicates else 'Disk usage', form, width=640)
        self.ui.run(lambda: files.scan(source, duplicates), display)

    def network(self):
        form = self.ui.box()
        pack(form, self.ui.label('Choose a saved address to open in Files. Add an address without sign-in details.'))
        address = pack(form, Gtk.Entry(placeholder_text='smb://server/share'))
        choices = [entry for entry in files.preferences().get('network', []) if isinstance(entry, str)]
        saved = pack(form, combo(choices))
        if choices:
            address.set_text(choices[0])
        saved.connect('changed', lambda widget: address.set_text(widget.get_active_text() or ''))
        def toggle(*_):
            try:
                uri = files.network_uri(address.get_text())
                button.set_label('Remove favorite' if uri in choices else 'Save favorite')
                button.set_sensitive(True)
            except ValueError:
                button.set_sensitive(False)
        def change():
            uri = files.network_uri(address.get_text())
            files.save('network', [], uri)
            choices.clear()
            choices.extend(files.preferences().get('network', []))
            saved.remove_all()
            for entry in choices:
                saved.append_text(entry)
            address.set_text(uri)
            toggle()
        button = pack(form, self.ui.button('Save favorite', change))
        address.connect('changed', toggle)
        toggle()
        if dialog(self.ui, 'Network favorites', form, 'Open in Files'):
            Gio.AppInfo.launch_default_for_uri(files.network_uri(address.get_text()), None)


def build(ui):
    return Workbench(ui).page
