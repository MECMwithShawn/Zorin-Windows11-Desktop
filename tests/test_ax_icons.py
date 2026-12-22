"""Icon selection, storage, recovery and installer coverage."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'companion'), str(ROOT)]
import ax_icons as icons
import ax_recovery_model as recovery
import gnome_install


class IconTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.pref = self.home/recovery.CONFIG/'center-icons.json'
        self.enterContext(patch.object(icons, 'CONFIG', self.pref))

    def test_settings_line_icons_and_color_alignment(self):
        files, _ = gnome_install.runtime_sources()
        self.assertIn(gnome_install.DEST/'ax_account.py', files)
        self.assertEqual(set(icons.GLYPHS), set(icons.FALLBACK) - {'settings'})
        settings = (ROOT/'companion/src/settings.css').read_text()
        for key, (color, _) in icons.GLYPHS.items():
            self.assertIn(color, settings, key)
            for pixels in (20, 30, 40):
                image = icons.settings_pixbuf(key, pixels)
                self.assertEqual((image.get_width(), image.get_height()), (pixels, pixels))
                self.assertTrue(image.get_has_alpha())
                self.assertGreater(max(image.get_pixels()[3::4]), 128)

    def test_legacy_modes(self):
        self.assertEqual(icons.read_theme(), 'mix')
        for theme, expected in [('outline', ('outline', 'outline')), ('mix', ('outline','glass')),
                                 ('glass', ('glass', 'glass')), ('system', ('system', 'system'))]:
            icons.save_theme(theme)
            self.assertEqual(self.pref.stat().st_mode & 0o777, 0o600)
            self.assertEqual(icons.read_theme(), theme)
            self.assertEqual(tuple(icons.family(theme, nav) for nav in (True, False)), expected)

    def test_no_redirects_or_arbitrary_style_paths(self):
        icons.save_theme('outline')
        with self.assertRaises(ValueError):
            icons.save_theme('../../test')
        for text in ('{', 'null', '{"theme":[]}', '{"theme":"../glass"}'):
            self.pref.write_text(text)
            self.assertEqual(icons.read_theme(), 'system')
        target = self.home/'target'
        self.pref.rename(target)
        self.pref.symlink_to(target)
        with self.assertRaises(RuntimeError):
            icons.save_theme('mix')
        self.assertEqual(target.read_text(), text)

    def test_install_and_render(self):
        files, _ = gnome_install.runtime_sources()
        self.assertIn(gnome_install.DEST/'ax_icons.py', files)
        for style in ('outline','glass'):
            for key in icons.FALLBACK:
                self.assertIn(gnome_install.DEST/'center-icons'/style/(key+'.svg'), files)
                for size, light in [(24, False), (48, True)]:
                    image = icons.pixbuf(style, key, size, light)
                    self.assertEqual((image.get_width(),image.get_height()), (size,size))
                    self.assertTrue(image.get_has_alpha())
                    self.assertGreater(max(image.get_pixels()[3::4]), 128)

    def test_backup_and_restore(self):
        icons.save_theme('glass')
        self.assertIn('home/.config/zorin11-hub/center-icons.json', recovery.backup.collect(self.home))
        name = 'Control Center icon theme'
        change = recovery.file_change(name, {'theme':'mix', 'extra':2}, self.home)
        self.assertEqual(change.after, {'theme':'mix'})
        with patch.object(recovery.backup, 'create_snapshot'):
            recovery.apply(change, self.home)
        self.assertEqual(icons.read_theme(),'mix')
        with self.assertRaises(ValueError):
            recovery.file_change(name, {'theme':'unknown'}, self.home)
