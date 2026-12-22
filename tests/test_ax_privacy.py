"""Privacy tests use synthetic data and never ask for system settings or secrets."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'companion'))
import ax_privacy as privacy


class PrivacyTests(unittest.TestCase):
    def test_face_status_ignores_comments_and_unrelated_lines(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base/'gdm-password').write_text('auth sufficient /lib/security/howdy/pam_howdy.so\n')
            (base/'sudo').write_text('auth sufficient pam_howdy.so debug\n')
            (base/'common-auth').write_text('# auth sufficient pam_howdy.so\nauth required pam_unix.so # pam_howdy.so\n')
            info = privacy.face_status(base)
            self.assertIn('Sign-in and unlock   ·   direct Howdy rule', info)
            self.assertIn('Terminal sudo   ·   direct Howdy rule', info)
            self.assertIn('Graphical administration   ·   unavailable', info)
            self.assertIn('Shared authentication   ·   no direct Howdy rule', info)

    def test_capture_only_running_input_streams(self):
        def node(name, kind, state='running'):
            return {'type': 'PipeWire:Interface:Node',
                    'info': {'state': state, 'props': {'application.name': name, 'media.class': kind}}}
        graph = [node('call', 'Stream/Input/Audio'), node('call', 'Stream/Input/Audio'),
                 node('camera', 'Stream/Input/Video'), node('music', 'Stream/Output/Audio'),
                 node('hidden', 'Stream/Input/Video', 'idle'), node('device', 'Audio/Source')]
        self.assertEqual(privacy.media_activity(json.dumps(graph)),
                         {'Audio': {'call'}, 'Video': {'camera'}})

    def test_missing_graph_is_distinct_from_idle(self):
        for data in ('incomplete', None, '[null]', '{}'):
            self.assertIsNone(privacy.media_activity(data))
        self.assertEqual(privacy.media_activity('[]'), {'Audio': set(), 'Video': set()})

    def test_nested_storage_and_separate_home(self):
        data = {'blockdevices': [
            {'type': 'crypt', 'children': [{'type': 'lvm', 'mountpoints': [None, '/']}]},
            {'type': 'part', 'mountpoints': ['/home']}]}
        result = privacy.storage_layers(json.dumps(data), '/home/test')
        self.assertIn('System   ·   encryption layer detected', result)
        self.assertIn('Home   ·   no encryption layer reported', result)
        self.assertIn('unknown', privacy.storage_layers('{"blockdevices":[]}', '/'))
        self.assertIn('unavailable', privacy.storage_layers('', '/'))

    def test_same_mount_on_encrypted_and_plain_disks(self):
        data = {'blockdevices': [{'type': kind, 'mountpoints': ['/']} for kind in ('crypt', 'part')]}
        self.assertIn('mixed backing devices', privacy.storage_layers(json.dumps(data), '/home/test'))

    def test_firewall_startup_and_runtime_separate(self):
        status = privacy.firewall('#ENABLED=no\nENABLED=yes\n', 'LoadState=loaded\nActiveState=failed')
        self.assertIn('enabled', status)
        self.assertIn('failed', status)
        unknown = privacy.firewall(None, 'LoadState=not-found\nActiveState=inactive')
        self.assertIn('unknown', unknown)
        self.assertIn('unavailable', unknown)

    def test_inventory_and_pam_ignore_comments_and_interfaces(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            pam = base / 'pam'
            usb = base / 'usb'
            usb.mkdir()
            pam.mkdir()
            for key in ('usb1', '1-3', '1-3:1.0'):
                dev = usb / key
                dev.mkdir()
                (dev / 'idVendor').write_text('1050\n')
                (dev / 'product').write_text('Some key\n')
                (dev / 'serial').write_text('secret')
            (pam / 'sudo').write_text('# auth sufficient pam_u2f.so\n')
            (pam / 'polkit-1').write_text('auth sufficient pam_u2f.so\n')
            summary, keys = privacy.usb_overview(usb, pam)
            self.assertIn('Some key', summary)
            self.assertIn('1 Yubico', keys)
            self.assertIn('Sign-in unknown', keys)
            self.assertIn('sudo not found', keys)
            self.assertIn('Admin dialogs present', keys)
            self.assertNotIn('secret', summary + keys)

    def test_history_does_not_echo_raw_messages(self):
        msg = 'pam_unix(sudo:auth): authentication failure; user=secret rhost=10.0.0.1'
        self.assertEqual(privacy.event_summary('auth', {'message': msg}), 'sudo   ·   authentication failure')
        self.assertIsNone(privacy.event_summary('usb', {'message': 'SerialNumber: secret'}))
        self.assertEqual(privacy.event_summary('usb', {'message': 'usb 1-2: USB disconnect, device number 5'}),
                         'USB disconnected')
        with patch.object(privacy, '_command', return_value=None):
            self.assertIn('restricted', privacy.history('auth'))

    def test_limited_command_output_and_missing_dependencies(self):
        for outcome in (RuntimeError(), subprocess.TimeoutExpired('x', 1), (b'partial', 'warning')):
            with patch.object(privacy.shutil, 'which', return_value='/bin/x'), \
                    patch.object(privacy.event_logs, 'capture', side_effect=[outcome]):
                self.assertIsNone(privacy._command('x'))
        with patch.object(privacy.shutil, 'which', return_value=None):
            self.assertIsNone(privacy._command('x'))

    def test_declining_download_opens_nothing(self):
        ui = Mock()
        ui.confirm.return_value = False
        with patch.object(privacy.shutil, 'which', return_value=None), \
                patch.object(privacy.Gio.DesktopAppInfo, 'new', return_value=None), \
                patch.object(privacy, 'launch') as launch:
            privacy.manage_key(ui)
            launch.assert_not_called()
            ui.confirm.assert_called_once()


if __name__ == '__main__':
    unittest.main()
