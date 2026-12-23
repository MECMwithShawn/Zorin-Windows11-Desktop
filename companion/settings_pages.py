"""Settings owns navigation. Mount native tools only while their page is visible."""
import json
import os
import tempfile
import time

from gi.repository import Gdk, Gtk, GLib

import accessible_appearance
import ax_health
import hardware_settings
import ax_midnight
import ax_surface
from ax_catalog import PANELS, LEGACY
from ax_center import PageHost, STYLE, styled
from ax_icons import SettingsIcons
from unified_search import CATALOG

ROUTES = frozenset(item[0] for item in CATALOG['sections'] + CATALOG['subpages'])
OVERVIEW = {'home', 'diagnostics', 'performance'}
# The background of .settings-shell in the page, in each of its looks.
BEHIND = b"""
box { background: linear-gradient(125deg, #202329, #202020 48%); }
box.z11-midnight { background: linear-gradient(125deg, #223a50, #1f3347 48%, #192a3b); }
box.z11-solid { background: #203448; }
box.z11-high-contrast { background: #000; }
"""


class Navigation:
    """Store known page IDs only. Never save queries, file paths or journal text."""
    def __init__(self, path):
        self.path = path
        try:
            state = json.loads(path.read_text())
        except (OSError, ValueError):
            state = {}
        self.favorites = self.clean(state, 'favorites')
        self.recent = self.clean(state, 'recent')[:5]

    @staticmethod
    def clean(state, key):
        rows = state.get(key) if isinstance(state, dict) else None
        if not isinstance(rows, list):
            return []
        return list(dict.fromkeys(k for k in rows if isinstance(k, str) and k in ROUTES and k != 'home'))

    def update(self, action, page, private=False):
        favorites, recent = self.favorites.copy(), self.recent.copy()
        if action == 'clear':
            recent = []
        elif not isinstance(page, str) or page not in ROUTES:
            raise ValueError('Unknown Settings page.')
        elif page == 'home':
            return
        elif action == 'favorite':
            if page in favorites:
                favorites.remove(page)
            else:
                favorites.append(page)
        elif action == 'visit':
            if private:
                return
            recent = [page] + [p for p in recent if p != page][:4]
        else:
            raise ValueError('Unknown navigation action.')
        if (favorites, recent) == (self.favorites, self.recent):
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, mode='w', delete=False) as f:
            try:
                json.dump(dict(favorites=favorites, recent=recent), f)
                f.flush()
                os.replace(f.name, self.path)
            except Exception:
                os.unlink(f.name)
                raise
        self.favorites, self.recent = favorites, recent


class SettingsPages(PageHost):
    def __init__(self, window, config):
        self.setup(window)
        self.nav = Navigation(config / 'settings-navigation.json')
        self.active = None
        self.summary = {}
        self.refresh_at = 0
        self.sampling = set()
        self.hardware_busy = False
        self.overlay = Gtk.Overlay()
        self.overlay.add(window.web)
        window.add(self.overlay)
        self.overlay.connect('get-child-position', self.position)
        self.panel = self.box(4)
        self.panel.set_no_show_all(True)
        self.overlay.add_overlay(self.panel)
        self.bounds = None
        self.behind = Gtk.Box()  # Never shown. It only carries the colors for paint_behind.
        css = Gtk.CssProvider()
        css.load_from_data(BEHIND)
        self.behind.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        accessible_appearance.configure_native(self.behind)
        self.icons = SettingsIcons(self)
        self.spinner = Gtk.Spinner()
        self.note = Gtk.Revealer()
        line = self.row()
        self.message = styled(self.label(''), 'secondary')
        line.pack_start(self.spinner, False, False, 0)
        line.pack_start(self.message, True, True, 0)
        self.note.add(line)
        self.panel.pack_start(self.note, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.panel.pack_start(self.scroll, True, True, 0)
        self.note.show_all()
        self.scroll.show()
        window.set_name('center')
        css = Gtk.CssProvider()
        css.load_from_data(STYLE)
        screen = window.get_screen()
        priority = Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        Gtk.StyleContext.add_provider_for_screen(screen, css, priority)
        window.connect('destroy', lambda *_: Gtk.StyleContext.remove_provider_for_screen(screen, css))
        ax_midnight.attach(self)
        ax_surface.configure_center(window)
        window.connect('key-press-event', self.key)
        self.timer = GLib.timeout_add_seconds(4, self.sample)

    def key(self, window, event):
        if not self.current or window.get_focus() == window.web:
            return False
        if event.state & Gdk.ModifierType.MOD1_MASK and event.keyval == Gdk.KEY_Left:
            self.send('back')
        elif event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            window.web.grab_focus()
            self.send('find')
        else:
            return False
        return True

    def close(self, *_):
        GLib.source_remove(self.timer)
        self.behind.destroy()
        super().close()

    def private(self):
        return not self.window.hub.recent_history_allowed()

    def payload(self):
        return dict(favorites=self.nav.favorites, recent=[] if self.private() else self.nav.recent,
                    overview=self.summary)

    def send(self, command, **fields):
        if self.window.ready and not self.closed:
            self.window.send(dict(type='settings-navigation', command=command, **fields))

    def open(self, page, **_):
        # Native actions such as Discard reload their own page. All navigation
        # across pages goes through the same React history and breadcrumb trail.
        if page == self.current:
            self.render(page)
        else:
            self.send('go', page=LEGACY.get(page, page))

    def position(self, overlay, child, rect):
        if child != self.panel or not self.bounds:
            return False
        x, y, w, h, vw, vh = self.bounds
        sx, sy = overlay.get_allocated_width()/vw, overlay.get_allocated_height()/vh
        rect.x, rect.y = round(x*sx), round(y*sy)
        rect.width, rect.height = max(1, round(w*sx)), max(1, round(h*sy))
        return True

    def mount(self, page, bounds):
        if page != self.active or page not in PANELS:
            return
        if not isinstance(bounds, list) or len(bounds) != 6 or any(
                type(v) is not int or not 0 <= v <= 32768 for v in bounds):
            raise ValueError('Invalid panel bounds.')
        x, y, w, h, vw, vh = bounds
        if x < 100 or y < 35 or min(w, h) < 1 or x+w > vw+1 or y+h > vh+1:
            return
        self.bounds = bounds
        self.overlay.queue_resize()
        self.panel.show()

    def paint_behind(self, cr):
        """Paint the page's background below a native page. Without 3D graphics WebKit can leave part of
        the page unpainted when a native control changes, and the desktop would show through there."""
        if not self.panel.get_mapped():
            return
        x, y = self.panel.translate_coordinates(self.window, 0, 0)
        rect = self.panel.get_allocation()
        cr.save()
        cr.rectangle(x, y, rect.width, rect.height)
        cr.clip()
        Gtk.render_background(self.behind.get_style_context(), cr, 0, 0,
                              self.window.get_allocated_width(), self.window.get_allocated_height())
        cr.restore()

    def leave(self):
        self.panel.hide()
        self.bounds = None
        if self.current:
            self.clear_page()
        self.active = None

    def handle(self, msg):
        action, page = msg['action'], msg.get('page')
        if action == 'settings-bounds':
            self.mount(page, msg.get('bounds'))
        elif action == 'settings-navigation' and msg.get('operation') in ('cpu-profile','hardware-export'):
            self.hardware_action(page, msg)
        elif action == 'settings-navigation':
            self.nav.update(msg.get('operation'), page, self.private())
            self.window.update()
        elif action == 'settings-page':
            if page is not None and (not isinstance(page, str) or page not in ROUTES):
                raise ValueError('Unknown Settings page.')
            self.leave()
            self.active = page
            if not page:
                return
            if page in PANELS:
                self.render(PANELS[page], primary=page in ('recovery', 'update-management')
                            and msg.get('primary') is True)
            if page in OVERVIEW or page in ('hardware','power','about'):
                self.refresh_at = 0
                self.sample()
            self.nav.update('visit', page, self.private())
            self.window.update()

    def hardware_action(self, page, msg):
        export = msg['operation'] == 'hardware-export'
        if page != self.active or page != ('hardware' if export else 'power') or self.hardware_busy:
            self.send('hardware-result', page=page, message='Reopen the page and try again.')
            return
        self.hardware_busy = True

        def run():
            if export:
                return 'Report saved in ' + str(hardware_settings.export())
            state = hardware_settings.select(msg.get('value'))
            return state['saved'].title() + ' applied and saved for startup.'

        def finish(text):
            self.hardware_busy = False
            self.send('hardware-result', page=page, message=str(text))
            if not self.closed:
                self.sample()

        self.window.hub.background(run, finish, finish)

    def hardware_sample(self, page):
        if page in self.sampling:
            return
        self.sampling.add(page)

        def fetch():
            if page == 'about':
                return dict(support=hardware_settings.support())
            if page == 'power':
                return dict(power=hardware_settings.power())
            return dict(readings=hardware_settings.snapshot())

        def finish(result):
            self.sampling.discard(page)
            if self.active == page:
                self.send('hardware', page=page, data=result)

        self.window.hub.background(fetch, finish, lambda _: finish(dict(readings={})))

    def sample(self):
        if self.closed:
            return False
        if self.active in ('hardware','power','about') and self.window.get_mapped():
            self.hardware_sample(self.active)
            return True
        if self.active not in OVERVIEW or not self.window.get_mapped():
            return True

        def submit(key, work):
            if key in self.sampling:
                return
            self.sampling.add(key)

            def finish(result):
                self.sampling.discard(key)
                if not self.closed:
                    self.summary[key] = result
                    if self.active in OVERVIEW:
                        self.send('sample', overview=self.summary)

            self.window.hub.background(work, finish, lambda _: finish(None))

        submit('meters', lambda: dict(resources=ax_health.resources(), sensors=ax_health.sensors()))
        if time.monotonic() >= self.refresh_at:
            self.refresh_at = time.monotonic() + 60
            submit('health', ax_health.dashboard)
            submit('restore', lambda: ax_health.restore_label(ax_health.latest_snapshot()))
        return True
