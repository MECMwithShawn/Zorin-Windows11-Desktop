"""Opt-in appearance tests. Never touch the current profile."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from gi.repository import Gio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'companion'))
import ax_appearance as model
import ax_surface


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        target = patch.object(model, 'CONFIG', self.root/'prefs.json')
        target.start()
        self.addCleanup(target.stop)

    def test_acrylic_default_and_independent_opt_out(self):
        model.CONFIG.write_text('{"accent":"#1248ef","custom":"keep"}')
        previous = model.read()
        self.assertTrue(previous['midnight'])
        model.store(dict(previous, midnight=False), previous)
        self.assertEqual(model.read(), dict(previous, midnight=False))
        with self.assertRaises(ValueError):
            model.validated(dict(previous, midnight=1))

    def test_legacy_preferences_and_desktop_only_switch(self):
        self.assertTrue(ax_surface.desktop_state(False)['midnight_desktop'])
        self.assertIsNone(ax_surface.desktop_state(True))
        model.CONFIG.write_text('{"midnight":false,"custom":"keep"}')
        previous = model.read()
        self.assertIsNone(ax_surface.desktop_state(False))
        model.store(dict(previous, midnight_desktop=True), previous)
        current = ax_surface.desktop_state(False)
        self.assertFalse(current['midnight'])
        self.assertEqual(current['custom'], 'keep')
        css = ax_surface.desktop_css(current)
        self.assertNotIn('midnight-folds', css)
        self.assertIn('var(--glass-image, none)', css)
        self.assertIn('var(--midnight-canvas)', css)
        self.assertEqual(ax_surface.desktop_css(None), '')
        with self.assertRaises(ValueError):
            model.validated(dict(previous, midnight_desktop=1))

    def test_opt_in_and_native_contrast(self):
        self.assertEqual(model.web_style(), {})
        self.assertFalse(model.center_css())
        current = model.read()
        model.store(dict(current, enabled=True, material='frost'), current)
        self.assertEqual(model.CONFIG.stat().st_mode & 0o777, 0o600)
        with patch.object(model, 'settings') as obj:
            obj.return_value.get_boolean.return_value = False
            web = model.web_style()
            self.assertEqual(web['--ax-blur'], '26px')
            css = ax_surface.stylesheet(web)
            for key, value in web.items():
                self.assertIn(key+':'+value, css)
            self.assertIn('#center', model.center_css())
            obj.return_value.get_boolean.return_value = True
            self.assertFalse(model.web_style())
            self.assertFalse(model.center_css())

    def test_invalid_styles_cannot_reach_native_or_web_surfaces(self):
        for key, value in [('accent','#abcdef; color:red'), ('material',{}), ('height', -10),
                           ('radius', True), ('osd','other'), ('schedule', 'weekly')]:
            with self.assertRaises(ValueError):
                model.validated(dict(model.DEFAULT, **{key:value}))
        model.CONFIG.write_text('{"enabled":true,"accent":"!important"}')
        self.assertFalse(model.web_style())
        self.assertFalse(model.center_css())

    def test_damaged_file_is_kept_and_replaced_by_the_defaults(self):
        for damage in ('{"midnight": tru', '', '[]', '{"accent":"red"}'):
            with self.subTest(damage=damage), patch.object(model, 'print', create=True) as log:
                model.CONFIG.write_text(damage)
                self.assertEqual(model.read(), model.DEFAULT)
                log.assert_called_once()
                kept, = self.root.glob(model.DAMAGED+'*')
                self.assertEqual(kept.read_text(), damage)
                self.assertFalse(model.CONFIG.exists())
                model.store(dict(model.DEFAULT, radius=4), model.DEFAULT)
                self.assertEqual(model.read()['radius'], 4)
                kept.unlink()
                model.CONFIG.unlink()

    def test_atomic_save_does_not_overwrite_later_changes(self):
        first = dict(model.DEFAULT, future='preserve')
        model.store(first, model.DEFAULT)
        with self.assertRaises(RuntimeError):
            model.store(dict(first, enabled=True), model.DEFAULT)
        self.assertEqual(model.read(), first)

    def test_wallpaper_stays_local(self):
        from PIL import Image
        source = self.root/'my wallpaper.png'
        Image.new('RGB', (16,16), (70, 160, 242)).save(source)
        self.assertEqual(model.wallpaper_accent(source.as_uri()), '#46a0f2')
        for path in ('https://example.com/pic.png', 'file://example.com/a.png'):
            with self.assertRaises(ValueError):
                model.wallpaper_accent(path)
        with patch.object(model, 'sample', return_value='#46a0f2') as sample:
            model.refresh_wallpaper()
            sample.assert_not_called()
            model.store(dict(model.DEFAULT, enabled=True, wallpaper=True), model.DEFAULT)
            model.refresh_wallpaper()
            self.assertEqual(model.read()['accent'], '#46a0f2')

    def test_clock(self):
        self.assertEqual(model.time_value('23:59'), 1439)
        for value in ('12:60','24:00','-2:22',''):
            with self.assertRaises(ValueError):
                model.time_value(value)
        with self.assertRaises(ValueError):
            model.validated(dict(model.DEFAULT, schedule='clock', light=600, dark=600))

    def test_setting_batch_rejects_unknown_keys_before_writing(self):
        spec = Gio.SettingsSchemaSource.get_default().lookup(model.INTERFACE, True)
        if not spec:
            self.skipTest('No desktop schema')
        settings = Gio.Settings.new_full(spec, Gio.memory_settings_backend_new(), None)
        active = settings.get_boolean('enable-animations')
        with self.assertRaises(ValueError):
            model.set_options(settings, {'enable-animations':not active, 'invalid':False})
        self.assertEqual(settings.get_boolean('enable-animations'), active)
        model.set_options(settings, {'enable-animations':not active})
        self.assertEqual(settings.get_boolean('enable-animations'), not active)
