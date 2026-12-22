"""Offline checks. No providers, session services or application launchers run."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'companion'))
import ax_updates as page
import ax_updates_model as updates


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_restart_marker_and_nvidia_mismatch(self):
        marker, module, library = self.root/'marker', self.root/'module', self.root/'library'
        state = lambda: updates.restart_status(marker, module, library)
        self.assertIn('No system', state())
        module.write_text('580.1\n')
        target = self.root / 'libnvidia-ml.so.580.2'
        target.touch()
        library.symlink_to(target)
        self.assertIn('NVIDIA', state())
        module.write_text('580.2')
        self.assertIn('No system', state())
        marker.touch()
        self.assertIn('package manager', state())

    def test_cached_apt_inventory_has_security_and_holds(self):
        report = {'packages': [{'name': 'example', 'version': '1.2', 'held': True, 'security': True}]}
        with patch.object(updates, 'query', return_value=(json.dumps(report), '')) as run:
            label = updates.scan_apt()
            self.assertIn('Security updates   ·   1', label)
            self.assertIn('example 1.2 · held', label)
            self.assertEqual(run.call_args.args[-1], '--scan')

    def test_manager_routes_and_missing_agent(self):
        agent = self.root/'agent.py'
        with patch.object(updates, 'AGENT', agent), patch.object(subprocess, 'Popen') as launch:
            updates.launch('apt')
            self.assertEqual(launch.call_args.args[0], ['update-manager'])
            with self.assertRaises(ValueError):
                updates.launch('policy')
            agent.touch()
            updates.launch('apt')
            self.assertEqual(launch.call_args.args[0][-1], str(agent))
            updates.launch('policy')
            self.assertEqual(launch.call_args.args[0][-2:], [str(agent), '--preferences'])
            updates.launch('software')
            self.assertEqual(launch.call_args.args[0], ['gnome-software', '--mode=updates'])
            with self.assertRaises(KeyError):
                updates.launch('user-provided-command')

    def test_preflight_target_and_user_override(self):
        old, candidate = updates.shell_versions('  Installed: 1:46.2-4\n  Candidate: 2:48~rc1-1')
        self.assertEqual((old, candidate), (46, 48))
        self.assertEqual(updates.shell_versions('Candidate: (none)'), (None, None))
        roots = [self.root/'user', self.root/'system']
        for folder, supported in zip(roots, [['46'], ['46', '48']]):
            obj = folder/'extra@test'
            obj.mkdir(parents=True)
            (obj/'metadata.json').write_text(json.dumps({'uuid': obj.name, 'shell-version': supported}))
        inventory = updates.extension_inventory(roots)
        self.assertEqual(inventory['extra@test'], {'46'})
        self.assertFalse(updates.compatibility(old, inventory)[1])
        text, risk = updates.compatibility(candidate, inventory)
        self.assertTrue(risk)
        self.assertIn('extra@test', text)
        self.assertIn('desktop version 46', text)
        self.assertTrue(updates.compatibility(47, {'ok@test': {'47'}})[1])
        self.assertTrue(updates.compatibility(46, {})[1])

    def test_malformed_metadata_and_missing_support(self):
        folder = self.root/'broken@test'
        folder.mkdir()
        (folder/'metadata.json').write_text('oops')
        inventory = updates.extension_inventory([self.root])
        self.assertIsNone(inventory['broken@test'])
        self.assertIn('broken@test', updates.compatibility(46, inventory)[0])

    def test_store_checks_list_only(self):
        checks = [('Name   Version\ntest   2.0', ''), ('', 'All snaps up to date.'),
                  ('app.example\t3.1\tstable', 'unreachable source')]
        with patch.object(updates, 'query', side_effect=checks) as run:
            self.assertIn('test 2.0', updates.snaps())
            self.assertIn('no pending', updates.snaps())
            self.assertIn('incomplete', updates.flatpak())
            self.assertEqual(run.call_args_list[0].args, ('snap', 'refresh', '--list'))
            self.assertEqual(run.call_args.args[:3], ('flatpak', 'remote-ls', '--updates'))

    def test_firmware_omits_identifiers(self):
        device = {'Name': 'Dock', 'Releases': [{'Version': '3.1'}], 'Serial': 'private'}
        with patch.object(updates, 'query', return_value=(json.dumps({'Devices': [device]}), '')) as run:
            text = updates.firmware()
            self.assertIn('Dock', text)
            self.assertIn('3.1', text)
            self.assertNotIn('private', text)
            self.assertIn('--no-metadata-check', run.call_args.args)

    def test_guard_needs_before_and_after(self):
        pre = 'DPkg::Pre-Invoke:: "/usr/local/libexec/axentra-desktop-update-guard before";'
        post = 'DPkg::Post-Invoke:: "/usr/local/libexec/axentra-desktop-update-guard after";'
        with patch.object(updates, '_load', return_value={'pending': True}), \
                patch.object(updates.filecmp, 'cmp', return_value=True), \
                patch.object(updates.os, 'access', return_value=True), \
                patch.object(updates, 'query', side_effect=[(pre, ''), ('inactive', ''),
                                                          (pre + '\n' + post, ''), ('active', '')]):
            self.assertIn('incomplete', updates.guard_status())
            result = updates.guard_status()
            self.assertIn('configured', result)
            self.assertIn('pending', result)
            self.assertIn('matches local', result)

    def test_repository_query_sends_no_local_revision(self):
        for local, expectation in [('', 'unknown'), ('a'*40, 'Same'), ('b'*40, 'Different')]:
            with patch.object(updates, 'reference', return_value=local), \
                    patch.object(updates.request, 'build_opener') as build:
                req = build.return_value.open
                reply = req.return_value.__enter__.return_value
                reply.read.return_value = json.dumps([{'sha': 'a'*40}]).encode()
                self.assertIn(expectation, updates.github())
                sent = req.call_args.args[0]
                self.assertEqual(sent.full_url, updates.API)
                self.assertIsNone(sent.data)
                self.assertNotIn('b'*40, str(sent.header_items()))

    def test_reject_invalid_or_oversized_project_data(self):
        self.assertIsNone(updates.NoRedirect().redirect_request('unused'))
        ref = self.root/'revision'
        ref.write_text('../../no')
        self.assertEqual('', updates.reference(ref))
        ref.write_text('a'*40+'\n')
        self.assertEqual('a'*40, updates.reference(ref))
        for content in (b'[]', b'[{"sha":"not-a-hash"}]', b'x'*262145):
            with patch.object(updates.request, 'build_opener') as build:
                build.return_value.open.return_value.__enter__.return_value.read.return_value = content
                with self.assertRaisesRegex(ValueError, 'GitHub'):
                    updates.github()

    def test_private_project_check_uses_only_fixed_github_request(self):
        with patch.object(updates.request, 'build_opener') as build, \
                patch.object(updates.shutil, 'which', return_value=None), \
                patch.object(updates, 'reference', return_value='a'*40), \
                patch.object(updates, 'query', return_value=('a'*40, '')) as run:
            build.return_value.open.side_effect = updates.HTTPError(updates.API, 404, 'Missing', {}, None)
            self.assertIn('Same project revision', updates.github())
            run.assert_called_once_with(str(updates.HOME/'.local/bin/gh'), 'api', '--hostname', 'github.com',
                                        '--method', 'GET', updates.COMMIT_PATH, '--jq', '.[0].sha', timeout=12)
            run.return_value = ('invalid', '')
            with self.assertRaisesRegex(ValueError, 'GitHub'):
                updates.github()
            run.side_effect = FileNotFoundError()
            with self.assertRaisesRegex(ValueError, 'GitHub CLI'):
                updates.github()

    def test_other_http_failures_do_not_use_github_credentials(self):
        with patch.object(updates.request, 'build_opener') as build, patch.object(updates, 'query') as run:
            for status in (302, 403, 500):
                build.return_value.open.side_effect = updates.HTTPError(updates.API, status, '', {}, None)
                with self.assertRaisesRegex(ValueError, 'GitHub'):
                    updates.github()
            run.assert_not_called()

    def test_initial_inventory_never_calls_online_checks(self):
        with patch.object(updates, '_load', return_value={}), patch.object(updates, '_read', return_value=''), \
                patch.object(updates, 'query', return_value=('', '')) as cmd, \
                patch.object(updates, 'extension_inventory', return_value={}), \
                patch.object(updates.request, 'build_opener') as http:
            self.assertIn('No cached', updates.local()['apt'])
            updates.shell_check()
            self.assertEqual([call.args[0] for call in cmd.call_args_list],
                             ['apt-config', 'systemctl', 'apt-cache', 'gnome-extensions'])
            http.assert_not_called()

    def test_timeouts_and_invalid_json_surface_failure(self):
        with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('flatpak', 1)):
            self.assertIn('timed out', page.checked(updates.flatpak))
        with patch.object(updates, 'query', return_value=('not-json', '')):
            self.assertIn('Unreadable', page.checked(updates.firmware))


if __name__ == '__main__':
    unittest.main()
