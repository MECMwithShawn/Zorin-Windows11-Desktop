"""Exercise each live GTK page on an isolated display without applying actions."""
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'companion'))
import ax_center as center
from ax_center import Gtk, Gdk, Gio, PAGES


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.01)


def labels(widget):
    if isinstance(widget, Gtk.Label):
        yield widget.get_text()
    if isinstance(widget, Gtk.Container):
        for w in widget.get_children():
            yield from labels(w)


def smoke():
    app = Gtk.Application(application_id='local.axentra.Center.Test', flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.register()
    provider = Gtk.CssProvider()
    provider.load_from_data(center.STYLE)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    ui = center.Center(app)
    assert ui.window.get_title() == 'Desktop Recovery'
    ui.window.resize(1000, 720)
    ui.search.set_text('Restore point')
    ui.search.emit('activate')
    assert ui.current == 'recovery'
    for key, title, *_ in PAGES:
        ui.open(key)
        pump(.25)
        deadline = time.monotonic() + 18
        while ui.pending and time.monotonic() < deadline:
            pump(.1)
        pump(.08)
        assert ui.current == key and ui.title.get_text() == title
        items = list(labels(ui.scroll))
        assert not any('Unable to load' in s for s in items), items[:2]
        assert len(items) >= 2, (key, items)
        assert not ui.pending, key
        view = ui.scroll.get_hadjustment()
        print(key, len(items), 'labels', 'horizontal overflow', round(view.get_upper()-view.get_page_size()),
              'notice', ui.message.get_text() if ui.note.get_reveal_child() else '-', flush=True)
        where = os.environ.get('ZORIN11_TEST_OUTPUT')
        if where:
            geom = ui.window.get_allocation()
            image = Gdk.pixbuf_get_from_window(ui.window.get_window(), 0, 0, geom.width, geom.height)
            image.savev(str(Path(where)/(key+'.png')), 'png', [], [])
    ui.window.destroy()
    pump(.1)


if __name__ == '__main__':
    smoke()
