"""Control Center launch, search and installation contract."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'companion'), str(ROOT)]
from ax_catalog import PAGES, launcher
import ax_center
import gnome_install


class CenterTest(unittest.TestCase):
    def test_routes_install(self):
        runtime, _ = gnome_install.runtime_sources()
        self.assertEqual(len({r[0] for r in PAGES}), len(PAGES))
        for name in ['settings_pages', 'ax_center', 'ax_catalog', 'ax_midnight', 'ax_icons'] + [r[3] for r in PAGES]:
            self.assertTrue(runtime[gnome_install.DEST/(name+'.py')].is_file())
        for name in ['center.css', 'folds.png', 'device.png']:
            self.assertTrue(runtime[gnome_install.DEST/'midnight'/name].is_file())

    def test_legacy_routes(self):
        from settings_pages import PANELS, ROUTES
        self.assertTrue(PANELS.keys() <= ROUTES)
        for page, *rest in PAGES:
            args = ['ax_center.py', page, '--folder', '/tmp/Project files']
            with patch.object(sys, 'argv', args), patch.object(ax_center.subprocess, 'call', return_value=0) as run:
                self.assertEqual(ax_center.main(), 0)
                command = run.call_args.args[0]
                self.assertEqual(Path(command[1]).name, 'app.py')
                route = command[3]
                self.assertIn(route, ROUTES)
                self.assertEqual(PANELS.get(route, route), page)
                self.assertEqual(command[4:], args[2:] if page == 'explorer' else [])

    def test_navigation(self):
        from settings_pages import Navigation, PANELS
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'navigation.json'
            path.write_text('{"favorites":["home","profiles","profiles",{},0], "recent":["/private/document"]}')
            nav = Navigation(path)
            self.assertEqual(nav.favorites, ['profiles'])
            self.assertFalse(nav.recent)
            nav.update('favorite', 'profiles')
            nav.update('favorite', 'recovery')
            for page in PANELS:
                nav.update('visit', page)
            nav.update('visit', 'recovery', private=True)
            self.assertEqual(Navigation(path).recent, list(reversed(PANELS))[:5])
            nav.update('clear', None)
            self.assertEqual(Navigation(path).favorites, ['recovery'])
            self.assertFalse(Navigation(path).recent)
            with self.assertRaises(ValueError):
                nav.update('visit', '/private/document')

    def test_keyword_filter(self):
        entries = {v[0]: v for v in PAGES}
        self.assertTrue(ax_center.matches('backup  RESTORE', entries['recovery']))
        self.assertFalse(ax_center.matches('camera', entries['recovery']))
        self.assertTrue(ax_center.matches('Camera', entries['privacy']))
        self.assertTrue(ax_center.matches('midnight acrylic', entries['appearance']))

    def test_installed_reference_is_a_valid_revision_or_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'windows11-desktop'
            root.mkdir()
            with patch.object(gnome_install, 'ROOT', root), patch.object(gnome_install.subprocess, 'check_output') as git:
                self.assertEqual(gnome_install.desktop_revision(), b'')
                git.assert_not_called()
                (root/'.git').mkdir()
                git.return_value = b'not a revision'
                self.assertEqual(gnome_install.desktop_revision(), b'')
                git.return_value = b'1a'*20 + b'\n'
                self.assertEqual(gnome_install.desktop_revision(), git.return_value)

    def test_desktop(self):
        from gi.repository import Gio
        with tempfile.TemporaryDirectory(prefix='with spaces ') as tmp:
            target = Path(tmp)/'zorin11-center.desktop'
            target.write_bytes(launcher(Path(tmp)))
            app = Gio.DesktopAppInfo.new_from_filename(str(target))
            self.assertEqual(app.get_name(), 'Settings')
            self.assertTrue(app.get_boolean('NoDisplay'))
            self.assertIn('ax_center.py"', app.get_commandline())
            self.assertFalse(app.get_boolean('Terminal'))
