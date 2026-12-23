"""Window visibility and safe panel fallback, without modifying the session."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from gnome_bridge import Window

class WaylandBridgeTests(unittest.TestCase):
    def test_unmapped_helpers_are_not_task_windows(self):
        row={'id':9,'rect':[0,0,0,0],'skip':False,'title':'OneDrive helper'}
        screen=SimpleNamespace(data={'windows':[row]})
        window=Window(screen,9)
        self.assertTrue(window.is_skip_tasklist())
        row['rect']=[0,0,640,480]
        self.assertFalse(window.is_skip_tasklist())
        row['skip']=True
        self.assertTrue(window.is_skip_tasklist())

    def test_sizes_are_converted_on_a_200_percent_display(self):
        window=Window(SimpleNamespace(data={'windows':[{'id':9,'rect':[1933,12,1896,2040]}]}),9)
        with patch('gnome_bridge.scale',return_value=1),patch.object(window,'action') as action:
            self.assertEqual(window.get_geometry(),(1933,12,1896,2040))
            window.set_geometry(None,None,966,6,948,1020);action.assert_called_once_with('move',rect=[966,6,948,1020])
        with patch('gnome_bridge.scale',return_value=2),patch.object(window,'action') as action:
            self.assertEqual(window.get_geometry(),(966,6,948,1020))
            window.set_geometry(None,None,966,6,948,1020);action.assert_called_once_with('move',rect=[1932,12,1896,2040])

    def test_half_tiled_window_is_not_maximized(self):
        row={'id':9,'maximized':True};window=Window(SimpleNamespace(data={'windows':[row]}),9)
        self.assertTrue(window.is_maximized())  # The older extension does not say more.
        row['tiled']=True;self.assertFalse(window.is_maximized());self.assertTrue(window.is_maximized_vertically())

    def test_app_without_a_usable_icon_gets_the_general_one(self):
        from gi.repository import GLib
        window=Window(SimpleNamespace(data={'windows':[{'id':9,'app':'one.desktop'}]}),9)
        good=SimpleNamespace(load_icon=lambda:'general')
        def broken():raise GLib.Error('No such file')
        for icon in (None,object()):
            app=SimpleNamespace(get_icon=lambda:icon)
            theme=SimpleNamespace(lookup_by_gicon=lambda wanted,*_:SimpleNamespace(load_icon=broken) if wanted is icon else good)
            with patch('gnome_bridge.Gio.DesktopAppInfo.new',return_value=app),patch('gi.repository.Gtk.IconTheme.get_default',return_value=theme):
                self.assertEqual(window.get_icon(),'general')

    def test_midnight_quick_settings_skips_x11_capture(self):
        from app import Hub
        surface = SimpleNamespace(mode='quick', backdrop='stale', midnight_desktop=True,
                                  get_visible=lambda: False)
        hub = SimpleNamespace(backdrops={'quick': b'stale'})
        with patch.dict(os.environ, {'XDG_SESSION_TYPE': 'x11'}), patch('app.Gdk.pixbuf_get_from_window') as capture:
            Hub.capture_backdrop(hub, surface, 0, 0, 100, 100)
        capture.assert_not_called()
        self.assertIsNone(surface.backdrop)
        self.assertNotIn('quick', hub.backdrops)

    def test_midnight_start_keeps_x11_backdrop(self):
        from app import Hub
        surface = SimpleNamespace(mode='start', backdrop=None, midnight_desktop=True,
                                  get_visible=lambda: False)
        hub = SimpleNamespace(backdrops={})
        with patch.dict(os.environ, {'XDG_SESSION_TYPE': 'x11'}), \
             patch('app.Gdk.get_default_root_window') as root, \
             patch('app.Gdk.pixbuf_get_from_window') as capture:
            small = capture.return_value.scale_simple.return_value
            small.save_to_bufferv.return_value = (True, b'panel')
            Hub.capture_backdrop(hub, surface, 20, 30, 832, 864)
        capture.assert_called_once_with(root.return_value, 20, 30, 832, 864)
        self.assertEqual(hub.backdrops, {'start': b'panel'})
        self.assertTrue(surface.backdrop.startswith('zorin11://backdrop/start?'))

    def test_wayland_does_not_capture_xwayland_root(self):
        from app import Hub
        surface=SimpleNamespace(mode='start',backdrop='stale',get_visible=lambda:False)
        hub=SimpleNamespace(backdrops={'start':b'stale'})
        with patch.dict(os.environ,{'XDG_SESSION_TYPE':'wayland'}),patch('app.Gdk.pixbuf_get_from_window') as capture:
            Hub.capture_backdrop(hub,surface,0,0,100,100)
        capture.assert_not_called()
        self.assertIsNone(surface.backdrop)
        self.assertNotIn('start',hub.backdrops)

if __name__=='__main__':unittest.main()
