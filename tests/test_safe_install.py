"""Failures, updates and missing pieces must leave a usable desktop."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'companion')]
import desktop_guard
import gnome_install
import gnome_setup
import native_fallback
import setup
import terminal
import window_style


def isolated(code):
    """Run against GSettings in memory, never the real desktop."""
    return subprocess.run(['/usr/bin/python3', '-c', code], capture_output=True, text=True,
                          env=dict(os.environ, GSETTINGS_BACKEND='memory', PYTHONPATH=f'{ROOT}:{ROOT}/companion'))


class InstallOrder(unittest.TestCase):
    def run_setup(self, **failures):
        calls = []
        def step(name, result=None):
            def run(*_args):
                calls.append(name)
                if name in failures:
                    raise failures[name]
                return result
            return run
        with patch.object(sys, 'argv', ['setup.py', 'install']), \
             patch.object(setup, 'desktop_backend', return_value='gnome'), \
             patch.object(gnome_setup, 'check', step('check', [])), \
             patch.object(setup, 'install_icons', step('icons')), patch.object(setup, 'install_tools', step('tools')), \
             patch.object(gnome_install, 'prepare', step('prepare')), \
             patch.object(gnome_setup, 'install', step('settings')), patch.object(gnome_install, 'install', step('files')), \
             patch('sys.stderr') as stderr:
            code = 0
            try:
                setup.main()
            except SystemExit as error:
                code = error.code
        return calls, code, ''.join(str(c.args[0]) for c in stderr.write.call_args_list)

    def test_downloads_and_builds_come_before_settings(self):
        calls, code, _ = self.run_setup()
        self.assertEqual(calls, ['check', 'icons', 'tools', 'prepare', 'settings', 'files'])
        self.assertEqual(code, 0)

    def test_failed_build_changes_no_settings(self):
        calls, code, text = self.run_setup(prepare=subprocess.CalledProcessError(1, 'cargo'))
        self.assertNotIn('settings', calls)
        self.assertEqual(code, 1)
        self.assertIn('were not changed', text)

    def test_later_failure_names_the_undo_command(self):
        _, code, text = self.run_setup(files=OSError('disk full'))
        self.assertEqual(code, 1)
        self.assertIn('disk full', text)
        self.assertIn('setup.py restore', text)

    def test_check_lists_missing_build_tools(self):
        with patch('shutil.which', return_value=None), patch.object(Path, 'is_file', return_value=False), \
             patch('importlib.util.find_spec', return_value=None):
            self.assertEqual(gnome_setup.build_tools_missing(), ['cargo', 'build-essential', 'pkg-config', 'python3-venv'])


class Updates(unittest.TestCase):
    def test_changed_settings_are_kept_and_untouched_ones_update(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'backup.json'
            applied = [dict(schema='s', key=k, old="'before'", new="'dark'") for k in ('changed', 'untouched')]
            gnome_setup.save(applied, path)
            plan = [dict(schema='s', key='changed', old="'light'", new="'dark'"),
                    dict(schema='s', key='untouched', old="'dark'", new="'darker'"),
                    dict(schema='s', key='added', old="'x'", new="'y'")]
            self.assertEqual([r['key'] for r in gnome_setup.keep_choices(plan, path)], ['untouched', 'added'])
            self.assertEqual(gnome_setup.keep_choices(plan, Path(folder)/'none.json'), plan)


class Shortcuts(unittest.TestCase):
    def test_guard_fills_only_blank_shortcuts(self):
        result = isolated('''
import json,tempfile
from pathlib import Path
from gi.repository import Gio
import desktop_guard as g
wm=Gio.Settings.new('org.gnome.desktop.wm.keybindings')
wm.set_strv('switch-windows',[]);wm.set_strv('switch-applications',[]);wm.set_strv('switch-windows-backward',['<Super>x'])
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/'b.json';p.write_text(json.dumps([dict(schema='org.gnome.desktop.wm.keybindings',key='switch-windows',old="['<Alt>Tab']",new='@as []')]))
 g.restore_shortcuts(p)
 assert wm.get_strv('switch-windows')==['<Alt>Tab'],wm.get_strv('switch-windows')
 assert wm.get_strv('switch-applications')==wm.get_default_value('switch-applications').unpack()
 assert wm.get_strv('switch-windows-backward')==['<Super>x']
 assert g.restore_shortcuts(p)==[]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_guard_waits_for_a_slow_shell(self):
        answers = iter([False, desktop_guard.GLib.Error('starting'), True])
        def check():
            value = next(answers)
            if isinstance(value, Exception):
                raise value
            return value
        self.assertTrue(desktop_guard.wait_loaded(check, sleep=lambda _: None))
        self.assertIs(desktop_guard.wait_loaded(lambda: False, limit=3, sleep=lambda _: None), False)

    def test_guard_changes_nothing_without_an_answer(self):
        def silent():
            raise desktop_guard.GLib.Error('no Shell')
        self.assertIsNone(desktop_guard.wait_loaded(silent, limit=3, sleep=lambda _: None))
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='zorin:GNOME'), patch.object(desktop_guard, 'wait_loaded', return_value=None), \
             patch.object(desktop_guard.Gio, 'bus_get_sync'), patch.object(desktop_guard, 'restore_shortcuts') as restore:
            desktop_guard.main()
            restore.assert_not_called()


class NativeFallback(unittest.TestCase):
    def test_folders_and_settings_have_a_native_app(self):
        self.assertEqual(native_fallback.command(['--explorer', '/tmp/a b', '::home']), ['nautilus', '--new-window', '/tmp/a b'])
        self.assertEqual(native_fallback.command(['--explorer', '::computer'])[-1], 'computer:///')
        self.assertEqual(native_fallback.command(['--settings', 'devices']), ['gnome-control-center', 'bluetooth'])
        self.assertEqual(native_fallback.command(['--settings']), ['gnome-control-center'])
        self.assertIsNone(native_fallback.command(['--toggle-start']))

    def test_companion_that_cannot_import_opens_files_instead(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder/'gi').mkdir()
            (folder/'gi/__init__.py').write_text("raise ImportError('no WebKit')")
            stub = folder/'nautilus'
            stub.write_text(f'#!/bin/sh\necho "$@ [$GDK_BACKEND]" > "{folder}/opened"\n')
            stub.chmod(0o755)
            env = dict(os.environ, PYTHONPATH=str(folder), PATH=f'{folder}:/usr/bin:/bin', GDK_BACKEND='x11')
            result = subprocess.run(['/usr/bin/python3', str(ROOT/'companion/app.py'), '--explorer', '/tmp'], env=env, capture_output=True, text=True)
            self.assertEqual((folder/'opened').read_text(), '--new-window /tmp []\n', result.stderr)
            self.assertIn('no WebKit', result.stderr)
            result = subprocess.run(['/usr/bin/python3', str(ROOT/'companion/app.py'), '--toggle-start'], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)

    def test_terminal_without_wezterm(self):
        with tempfile.TemporaryDirectory() as folder, patch('shutil.which', lambda name: '/usr/bin/'+name if name == 'gnome-terminal' else None):
            self.assertEqual(terminal.command([], Path(folder)), ['/usr/bin/gnome-terminal'])
            self.assertEqual(terminal.command(['ls', '-l'], Path(folder)), ['/usr/bin/gnome-terminal', '--', 'ls', '-l'])


class LightMode(unittest.TestCase):
    def test_dark_finish_follows_the_colour_scheme(self):
        result = isolated('''
import tempfile
from pathlib import Path
from gi.repository import Gio
import window_style as w
i=Gio.Settings.new('org.gnome.desktop.interface');a=Gio.Settings.new('org.gnome.desktop.a11y.interface')
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/'gtk-3.0/gtk.css'
 i.set_string('color-scheme','prefer-dark');assert w.wanted();w.sync(w.wanted(),p);assert '#202020' in p.read_text()
 assert not w.sync(True,p),'no rewrite when nothing changed'
 a.set_boolean('high-contrast',True);assert not w.wanted();w.sync(w.wanted(),p);assert not p.exists()
 a.set_boolean('high-contrast',False);i.set_string('color-scheme','prefer-light');assert not w.wanted()
 p.write_text('label { color: red }\\n');w.sync(True,p);w.sync(False,p)
 assert p.read_text().strip()=='label { color: red }',p.read_text()
''')
        self.assertEqual(result.returncode, 0, result.stderr)


class LockScreen(unittest.TestCase):
    def test_new_installs_download_nothing(self):
        import lockscreen
        with tempfile.TemporaryDirectory() as folder, patch.object(lockscreen, 'ROOT', Path(folder)), \
             patch.object(lockscreen, 'prepare', side_effect=AssertionError('network')):
            self.assertEqual(lockscreen.load()['source'], 'zorin')
            self.assertFalse(lockscreen.refresh())
            (Path(folder)/'state.json').write_text(json.dumps({'source': 'spotlight'}))
            self.assertEqual(lockscreen.load()['source'], 'spotlight', 'an existing choice is kept')


if __name__ == '__main__':
    unittest.main()
