"""Standalone launcher installation and compare-safe recovery."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'companion')]
import desktop_menu_install
import motion_install
import lockscreen_install
import gnome_install
import gnome_setup
import snipping_install
import task_manager
import wallpaper


class EventInstallTests(unittest.TestCase):
    def test_runtime_preview_is_read_only_and_backup_keeps_local_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            dest = home/'runtime'
            with patch.multiple(gnome_install, HOME=home, DEST=dest, EXTENSION=home/'shell'):
                runtime, extension = gnome_install.runtime_sources()
                self.assertNotIn(dest/'src/main.jsx', runtime)
                self.assertIn(dest/'dist/main.js', runtime)
                local = [dest/'app.py', dest/'update_agent/system.py', home/'shell/extension.js']
                for path in local:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b'local customization')
                gnome_install.preview_runtime(runtime, extension)
                self.assertFalse((home/'.local').exists())
                copy = gnome_install.preview_runtime(runtime, extension, backup=True)
                self.assertEqual(copy.stat().st_mode & 0o777, 0o700)
                for path in local:
                    self.assertEqual(path.read_bytes(), b'local customization')
                    self.assertEqual((copy/path.relative_to(home)).read_bytes(), path.read_bytes())
                (dest/'explorer.py').symlink_to(dest/'app.py')
                with self.assertRaisesRegex(RuntimeError, 'symbolic link'):
                    gnome_install.preview_runtime(runtime, extension)

    def test_launcher_runs_only_the_standalone_app(self):
        from gi.repository import Gio
        with tempfile.TemporaryDirectory(prefix='event launcher ') as temp:
            root = Path(temp)
            with patch.object(gnome_install, 'DEST', root):
                entry = root/'event-viewer.desktop'
                entry.write_bytes(gnome_install.event_viewer_entry())
            app = Gio.DesktopAppInfo.new_from_filename(str(entry))
            self.assertIsNotNone(app)
            self.assertEqual(app.get_name(), 'Event Viewer')
            self.assertEqual(app.get_executable(), '/usr/bin/python3')
            self.assertIn(f'"{root}/event_viewer.py"', app.get_commandline())
            self.assertEqual(app.get_startup_wm_class(), 'Zorin11-event-viewer')
            self.assertFalse(app.get_boolean('Terminal'))
            self.assertNotIn('app.py', app.get_commandline())

    def test_fresh_install_upgrade_restore_and_later_edit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root/'backup.json'
            helper = root/'runtime/event_viewer.py'
            launcher = root/'applications/event-viewer.desktop'
            launcher.parent.mkdir()
            launcher.write_bytes(b'Original launcher')
            original_record = dict(path=str(root/'unrelated'), before=None,
                                   after=base64.b64encode(b'Keep this record').decode())
            manifest.write_text(json.dumps([original_record]))
            with patch.object(gnome_install, 'FILES', manifest), \
                 patch.object(gnome_install, 'DEST', root/'runtime'), \
                 patch.object(gnome_install.os, 'geteuid', return_value=1000), \
                 patch.object(gnome_install.subprocess, 'run'), \
                 patch.object(gnome_setup, 'restore'), \
                 patch.object(task_manager, 'restore'), patch.object(wallpaper, 'restore'), \
                 patch.object(snipping_install, 'restore_shortcut') as capture_shortcut, \
                 patch.object(snipping_install, 'restore_record_shortcut') as record_shortcut, \
                 patch.object(desktop_menu_install, 'cleanup') as menu_cleanup, \
                 patch.object(motion_install, 'cleanup') as motion_cleanup, \
                 patch.object(lockscreen_install, 'cleanup') as lockscreen_cleanup:
                # These act on the real home: an unpatched run removed the live desktop
                # menu's Zorin links and the user's SnippingTool shortcuts.
                files = {helper: b'First helper', launcher: b'First launcher'}
                gnome_install.write_files(files)
                files = {helper: b'Updated helper', launcher: b'Updated launcher'}
                gnome_install.write_files(files)
                records = {r['path']: r for r in json.loads(manifest.read_text())}
                self.assertEqual(records[str(root/'unrelated')], original_record)
                self.assertIsNone(records[str(helper)]['before'])
                self.assertEqual(base64.b64decode(records[str(launcher)]['before']), b'Original launcher')
                gnome_install.restore()
                self.assertFalse(helper.exists())
                self.assertEqual(launcher.read_bytes(), b'Original launcher')
                gnome_install.write_files(files)
                helper.write_bytes(b'User edited helper')
                gnome_install.restore()
                self.assertEqual(helper.read_bytes(), b'User edited helper')
                self.assertEqual(launcher.read_bytes(), b'Original launcher')
            for restore in (capture_shortcut, record_shortcut, menu_cleanup, motion_cleanup, lockscreen_cleanup):
                self.assertEqual(restore.call_count, 2)


if __name__ == '__main__':
    unittest.main()
