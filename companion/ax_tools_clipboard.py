"""Short-lived clipboard history in one visible process, never a background service."""
import time

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk


class History:
    def __init__(self, limit=25):
        self.limit = limit
        self.items = {}
        self.pins = set()
        self.enabled = False
        self.generation = 0
        self.minutes = 15

    def clear(self):
        self.generation += 1
        self.items.clear()
        self.pins.clear()

    def prune(self):
        cutoff = time.monotonic() - self.minutes * 60
        for text, stamp in list(self.items.items()):
            if stamp <= cutoff and text not in self.pins:
                del self.items[text]

    def add(self, text, generation):
        if not self.enabled or self.generation != generation or not text or len(text) > 4096:
            return
        self.prune()
        self.items.pop(text, None)
        if len(self.items) >= self.limit:
            first = next((t for t in self.items if t not in self.pins), None)
            if first is None:
                return
            del self.items[first]
        self.items[text] = time.monotonic()

    def pin(self, text):
        if text in self.pins:
            self.pins.remove(text)
        elif text in self.items:
            self.pins.add(text)
        self.prune()


def read_change(clip, _event, state, refresh):
    """Check advertised formats first, and ignore completions after pause/clear."""
    if not state.enabled:
        return
    state.generation += 1
    generation = state.generation

    def received(_clipboard, text, token):
        if state.enabled and token == state.generation:
            state.add(text, token)
            refresh()

    def targets(_clip, atoms, *_data):
        names = {a.name() for a in atoms or ()}
        if names.intersection({'x-kde-passwordManagerHint', 'application/x-kde-passwordManagerHint',
                               'org.nspasteboard.ConcealedType', 'application/x-keepassxc'}):
            return
        if state.enabled and state.generation == generation:
            clip.request_text(received, generation)
    clip.request_targets(targets, None)


def window(app):
    win = Gtk.ApplicationWindow(application=app, title='Clipboard history')
    from accessible_appearance import configure_tool
    configure_tool(win)
    win.set_default_size(560, 460)
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=16)
    win.add(root)
    label = Gtk.Label(label='Only new text up to 4,096 characters is collected, including sensitive text. '
                     'Close or pause to erase all entries. Pins last until cleared. Wayland may only '
                     'share changes when this window has focus.', xalign=0, wrap=True)
    label.set_max_width_chars(65)
    root.pack_start(label, False, False, 0)
    controls = Gtk.Box(spacing=8)
    enabled = Gtk.ToggleButton(label='Start history')
    duration = Gtk.ComboBoxText()
    for n in (1, 5, 15, 30, 60):
        duration.append(str(n), f'Expire after {n} min')
    duration.set_active_id('15')
    clear = Gtk.Button(label='Clear all')
    for child in enabled, duration, clear:
        controls.pack_start(child, False, False, 0)
    root.pack_start(controls, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    scroll.add(rows)
    root.pack_start(scroll, True, True, 0)
    state = History()
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

    def refresh():
        state.prune()
        for child in rows.get_children():
            child.destroy()
        for text in sorted(reversed(state.items), key=lambda t: t not in state.pins):
            row = Gtk.Box(spacing=8)
            button = Gtk.Button()
            preview = Gtk.Label(label=' '.join(text.split())[:68], xalign=0)
            preview.set_ellipsize(3)
            button.add(preview)
            button.set_tooltip_text('Copy this entry')
            button.connect('clicked', lambda _, t=text: clipboard.set_text(t, -1))
            pin = Gtk.Button(label='Unpin' if text in state.pins else 'Pin')
            pin.connect('clicked', lambda _, t=text: (state.pin(t), refresh()))
            row.pack_start(button, True, True, 0)
            row.pack_start(pin, False, False, 0)
            rows.pack_start(row, False, False, 0)
        if not state.items:
            msg = 'Copy text to add an entry.' if state.enabled else 'History is off.'
            rows.pack_start(Gtk.Label(label=msg), False, False, 16)
        rows.show_all()

    def toggle(button):
        state.enabled = button.get_active()
        button.set_label('Pause and erase' if state.enabled else 'Start history')
        state.clear()
        refresh()

    def tick():
        count = len(state.items)
        state.prune()
        if len(state.items) != count:
            refresh()
        return True

    def stop(*_):
        state.enabled = False
        state.clear()
        clipboard.disconnect(handler)
        GLib.source_remove(timer)

    enabled.connect('toggled', toggle)
    duration.connect('changed', lambda combo: (setattr(state, 'minutes', int(combo.get_active_id())), refresh()))
    clear.connect('clicked', lambda *_: (state.clear(), refresh()))
    handler = clipboard.connect('owner-change', read_change, state, refresh)
    timer = GLib.timeout_add_seconds(3, tick)
    win.connect('destroy', stop)
    refresh()
    return win
