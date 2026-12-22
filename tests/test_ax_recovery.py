"""Recovery tests never write to the active profile or desktop."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'companion')]
import desktop_backup as backup
import ax_recovery_model as model


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root/'home'
        self.config = self.home/model.CONFIG
        self.config.mkdir(parents=True)
        self.name = 'Start pins, groups and quick tiles'
        self.live = self.config/'layout.json'
        self.base = dict(version=1, pins=['new.desktop'], groups=[], recent=['current'], future=True)
        self.live.write_text(json.dumps(self.base))
        self.saved = dict(version=1, pins=['old.desktop'], groups=[], recent=['historical'])

    def snapshot(self):
        archive = self.root/'archive'
        generated = {'home/'+str(model.CONFIG/'layout.json'): json.dumps(self.saved).encode(),
                     'profile/gnome-settings.json': b'[]',
                     'home/../../unwanted.sh': b'ignored'}
        manifest = backup.build_archive(archive, {}, generated, {})
        return backup.publish(self.root/'library', archive, manifest)

    def test_extra_sources_require_opt_in_and_never_follow_links(self):
        ext = self.home/backup.EXTENSIONS/'sample@local'
        (ext/'schemas').mkdir(parents=True)
        for name in ['metadata.json', 'extension.js', 'schemas/example.gschema.xml',
                     'token.json', 'secret.js', 'password.css', 'session.db', '.private.js']:
            (ext/name).write_text('demo')
        (ext/'link.js').symlink_to(self.live)
        (ext.parent/'linked@local').symlink_to(ext)
        (self.config/'yubikey-keyring.json').write_text('sealed')
        (self.config/'thumbnail-cache.json').write_text('cache')
        self.assertEqual(backup.extension_choices(self.home), ['sample@local'])
        self.assertEqual(list(backup.extension_sources(self.home)), [])
        model.save_extensions(['sample@local'], self.home)
        self.assertEqual((self.home/backup.EXTRA_CONFIG).stat().st_mode & 0o777, 0o600)
        items = backup.collect(self.home)
        self.assertEqual({v.name for k, v in items.items() if k.startswith('reference/extensions/')},
                         {'extension.js', 'metadata.json', 'example.gschema.xml'})
        for item in ('yubikey-keyring.json', 'thumbnail-cache.json'):
            self.assertNotIn(self.config/item, items.values())
        with self.assertRaises(ValueError):
            model.save_extensions(['../../escape'], self.home)

    def test_verified_preview_restore_preserves_unrelated_keys(self):
        folder = self.snapshot()
        with patch.object(backup, 'configured_destination', return_value=folder.parent):
            (folder.parent/'.partial-pending').mkdir()
            (folder.parent/'2028-01-01_00-00-00_abcd1234').symlink_to(folder)
            self.assertEqual(model.snapshots(), [folder])
        count, changes, missing = model.compare(folder, self.home)
        self.assertEqual(count, 3)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0].preview(), 'pins')
        self.assertIn('Start appearance and search', missing)
        self.assertEqual(json.loads(self.live.read_text()), self.base)
        with patch.object(backup, 'create_snapshot', return_value=folder) as checkpoint:
            self.assertEqual(model.apply(changes[0], self.home), folder)
            checkpoint.assert_called_once()
        self.assertEqual(json.loads(self.live.read_text()), dict(self.base, pins=['old.desktop']))
        self.assertFalse((self.root/'unwanted.sh').exists())

    def test_bad_checksum_refuses_comparison(self):
        folder = self.snapshot()
        (folder/'SHA256SUMS').write_text('incorrect')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            model.compare(folder, self.home)

    def test_changed_file_and_failed_snapshot_both_prevent_writes(self):
        change = model.file_change(self.name, self.saved, self.home)
        with patch.object(backup, 'create_snapshot', side_effect=RuntimeError('Offline')):
            with self.assertRaisesRegex(RuntimeError, 'Offline'):
                model.apply(change, self.home)
        self.assertEqual(json.loads(self.live.read_text()), self.base)
        self.live.write_text('{"later": true}')
        with patch.object(backup, 'create_snapshot'):
            with self.assertRaisesRegex(RuntimeError, 'changed'):
                model.apply(change, self.home)
        self.assertEqual(json.loads(self.live.read_text()), {'later': True})

    def test_refuses_redirected_and_incompatible_layout(self):
        with self.assertRaises(ValueError):
            model.file_change(self.name, dict(self.saved, version=123), self.home)
        self.live.rename(self.root/'out')
        self.live.symlink_to(self.root/'out')
        with self.assertRaises(ValueError):
            model.file_change(self.name, self.saved, self.home)

    def test_safe_mode_respects_external_changes(self):
        with patch.object(model, 'shell') as shell:
            value = [False]
            settings = shell.return_value
            settings.get_boolean.side_effect = lambda _: value[0]
            def write(_, state):
                value[0] = state
                return True
            settings.set_boolean.side_effect = write
            with patch.object(model.Gio.Settings, 'sync'):
                self.assertTrue(model.toggle_pause(False))
                with self.assertRaisesRegex(RuntimeError, 'changed'):
                    model.toggle_pause(False)
                self.assertFalse(model.toggle_pause(True))

    def test_gsettings_only_changes_known_visual_keys(self):
        spec = model.Gio.SettingsSchemaSource.get_default().lookup('org.gnome.desktop.interface', True)
        if not spec:
            self.skipTest('No GNOME schema installed')
        settings = model.Gio.Settings.new_full(spec, model.Gio.memory_settings_backend_new(), None)
        records = [{'schema': 'org.gnome.desktop.interface', 'key': key, 'value': "'Example'"}
                   for key in ('gtk-theme', 'unrecognized-option')]
        with patch.object(model, 'schema_for', return_value=settings), patch.object(backup, 'create_snapshot'):
            change = model.preference_change('Theme and icons', records)
            self.assertEqual(change.after, {'gtk-theme': "'Example'"})
            self.assertIn('gtk-theme', change.preview())
            model.apply(change, self.home)
        self.assertEqual(settings.get_string('gtk-theme'), 'Example')
