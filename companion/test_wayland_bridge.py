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
