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
            finished = dict(schema='org.gnome.shell.keybindings', key='toggle-application-view', old='[]', new='[]')
            gnome_setup.save([*applied, finished], path)
            plan = [dict(schema='s', key='changed', old="'light'", new="'dark'"),
                    dict(schema='s', key='untouched', old="'dark'", new="'darker'"),
                    dict(schema='s', key='added', old="'x'", new="'y'")]
            self.assertEqual([r['key'] for r in gnome_setup.keep_choices(plan, path)], ['untouched', 'added'])
            self.assertEqual(gnome_setup.keep_choices(plan, Path(folder)/'none.json'), plan)


    def test_interrupted_installs_are_finished_by_a_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'backup.json'
            unapplied = dict(schema='s', key='theme', old="'light'", new="'dark'")
            gnome_setup.save([unapplied], path)
            # A first install that never finished: the old value was not chosen by anyone.
            self.assertFalse(gnome_setup.completed(path))
            self.assertEqual(gnome_setup.keep_choices([unapplied], path), [unapplied])
            # An update that stopped while applying a new setting.
            finished = dict(schema='org.gnome.shell.keybindings', key='toggle-application-view', old='[]', new='[]')
            gnome_setup.save([finished, dict(unapplied, pending=True)], path)
            self.assertTrue(gnome_setup.completed(path))
            self.assertEqual(gnome_setup.keep_choices([unapplied], path), [unapplied])

    def files(self, folder):
        home = Path(folder)
        return patch.multiple(gnome_install, HOME=home, FILES=home/'files.json', DEST=home/'hub', EXTENSION=home/'extension',
                              PERSONAL={home/'wezterm.lua'}, MERGED={home/'gtk.css'})

    def test_edited_files_are_kept_or_copied(self):
        with tempfile.TemporaryDirectory() as folder, self.files(folder):
            home = Path(folder);names = ('wezterm.lua', 'gtk.css', 'app.desktop', 'same.desktop')
            gnome_install.write_files({home/name: b'one' for name in names})
            for name in names[:3]:(home/name).write_bytes(b'mine')
            gnome_install.write_files({home/name: b'two' for name in names})
            self.assertEqual([(home/name).read_bytes() for name in names], [b'mine', b'two', b'two', b'two'])
            copies = [p for p in (home/'.local/state/zorin11-gnome/upgrades').rglob('*') if p.is_file()]
            self.assertEqual([(p.name, p.read_bytes()) for p in copies], [('app.desktop', b'mine')])
            # Still the user's after another update, and for undo.
            gnome_install.write_files({home/'wezterm.lua': b'three'})
            self.assertEqual((home/'wezterm.lua').read_bytes(), b'mine')

    def test_programs_set_up_by_hand_are_updated_only_where_in_use(self):
        with tempfile.TemporaryDirectory() as folder, self.files(folder):
            home, helper = Path(folder), Path(folder)/'hub/yubikey'
            mine = {home/'.local/bin/zorin11-startup-sync', helper/'keyring_unlock.py', helper/'fido.py', helper/'pam_install.py'}
            extras = lambda: {p for p in gnome_install.runtime_sources()[0] if p.parent in (home/'.local/bin', helper)}
            self.assertEqual(extras(), set())
            for path in (helper/'keyring_unlock.py', helper/'other.json'):
                path.parent.mkdir(parents=True, exist_ok=True);path.write_text('old')
            self.assertEqual(extras(), {helper/'keyring_unlock.py'})
            for path in mine:path.parent.mkdir(parents=True, exist_ok=True);path.write_text('old')
            self.assertEqual(extras(), mine)
            for target, source in gnome_install.runtime_sources()[0].items():
                if target in mine:self.assertEqual(source.name, target.name);self.assertTrue(source.is_file())
            (helper/'fido.py').unlink();(helper/'fido.py').symlink_to(ROOT/'yubikey/fido.py')
            self.assertNotIn(helper/'fido.py', extras())

    def test_the_startup_tick_survives_an_update_and_is_no_edit(self):
        with tempfile.TemporaryDirectory() as folder, self.files(folder):
            home = Path(folder);entry = home/'autostart/desktop.desktop'
            with patch.object(gnome_install, 'AUTOSTART', entry.parent):
                gnome_install.write_files({entry: b'[Desktop Entry]\nName=One\n'})
                record = json.loads((home/'files.json').read_text())[0]
                for tick in (b'X-GNOME-Autostart-enabled=false\n', b'X-GNOME-Autostart-enabled=true\n', b'Hidden=true'):
                    entry.write_bytes(b'[Desktop Entry]\nName=One\n'+tick)
                    self.assertFalse(gnome_install.edited_since(entry, record))
                    files = {entry: b'[Desktop Entry]\nName=Two\n', home/'x.desktop': b'x'}
                    gnome_install.keep_ticks(files)
                    self.assertEqual(files, {entry: b'[Desktop Entry]\nName=Two\n'+tick, home/'x.desktop': b'x'})
                entry.write_bytes(b'[Desktop Entry]\nName=Mine\n')
                self.assertTrue(gnome_install.edited_since(entry, record))

    def test_services_switched_off_are_recognised(self):
        for state, off in (('disabled', True), ('masked', True), ('enabled', False), ('not-found', False), ('', False)):
            with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, state+'\n')):
                self.assertEqual(gnome_install.switched_off('x.service'), off)


class Undo(unittest.TestCase):
    def check(self, code):
        result = isolated('''
import json,sys,tempfile
from pathlib import Path
from gi.repository import Gio,GLib
import gnome_setup as g
shell=Gio.Settings.new('org.gnome.shell');text=lambda value:GLib.Variant('as',value).print_(True)
def undo(records):
 with tempfile.TemporaryDirectory() as t:
  p=Path(t)/'b.json';g.save(records,p);g.restore(p);assert not p.exists()
'''+code)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_your_own_extensions_and_pins_stay_as_they_are_now(self):
        # Every record an install leaves: from the first install alone, or written again by an update
        # with whatever was switched on by then, by the public version, by the one after it and by this one.
        self.check('''
glass='zorin11-glass@zorin-os-fixes'
before={'enabled-extensions':['taskbar','own on'],'disabled-extensions':['own off'],
        'favorite-apps':['a','org.gnome.Nautilus.desktop','gone','org.gnome.SystemMonitor.desktop']}
first={'enabled-extensions':['taskbar','own on',*g.EXTENSIONS,g.JELLY],'disabled-extensions':['own off'],
       'favorite-apps':['a','zorin11-explorer.desktop','gone','io.missioncenter.MissionCenter.desktop']}
now={'enabled-extensions':['taskbar','own off',*[e for e in g.EXTENSIONS if e!=glass],g.JELLY,'later'],'disabled-extensions':['own on',glass],
     'favorite-apps':['io.missioncenter.MissionCenter.desktop','a','zorin11-explorer.desktop','new']}
wanted={'enabled-extensions':['taskbar','own off','later'],'disabled-extensions':['own on'],
        'favorite-apps':['org.gnome.SystemMonitor.desktop','a','org.gnome.Nautilus.desktop','new']}
for found in (first,now):
 for extra in ({},{'pending':False},{'pending':True}):
  for key in now:shell.set_strv(key,now[key])
  undo([dict(schema='org.gnome.shell',key=key,old=text(before[key]),new=text(found[key]),**extra) for key in before])
  left={key:shell.get_strv(key) for key in before};assert left==wanted,(found is now,extra,left)
''')

    def test_jelly_mode_and_mission_center_return_to_what_they_were(self):
        self.check('''
item=lambda key,old:dict(schema='org.gnome.shell',key=key,old=text(old),new='@as []')
assert g.without_ours(item('enabled-extensions',[g.JELLY]),[g.JELLY,'x'])==[g.JELLY,'x']
assert g.without_ours(item('enabled-extensions',[g.JELLY]),['x'])==['x'],'switched off since'
assert g.without_ours(item('disabled-extensions',[g.JELLY]),['x',g.EXTENSIONS[0]])==['x',g.JELLY]
assert g.without_ours(item('disabled-extensions',[]),['x',g.JELLY])==['x',g.JELLY],'switched off since'
nautilus,monitor=g.PINS;explorer,mission=g.PINS.values()
for old,now,left in (([],[mission,explorer],[mission,nautilus]),([mission],[mission],[mission]),([monitor],['x'],['x']),
                     ([monitor,mission],[mission],[monitor,mission]),([explorer,nautilus],[explorer],[nautilus])):
 assert g.own_pins(item('favorite-apps',old),now)==left,(old,now,g.own_pins(item('favorite-apps',old),now))
''')

    def test_taskbar_layout_goes_back_one_display_at_a_time(self):
        printed = self.check('''
ours={key:json.loads(g.appearance(['A','B'])[g.TASKBAR][key]) for key in g.LAYOUT}
def left(key,old,now,**extra):
 # The taskbar writes the same thing without spaces, and an update writes down what it finds.
 now=json.dumps(now,separators=(',',':'))
 return json.loads(g.own_layout(dict(key=key,old=GLib.Variant('s',json.dumps(old)).print_(True),new=GLib.Variant('s',now).print_(True)),now))
for key in g.LAYOUT:
 assert left(key,{},ours[key])=={}
 before={'A':'before','unplugged':'before'}
 assert left(key,before,{**ours[key],'unplugged':'before'})==before
 assert left(key,before,ours[key])==before
print('until here nothing was changed later')
assert left('panel-sizes',{'A':32,'B':32},{'A':48,'B':64})=={'A':32,'B':64}
''')
        self.assertEqual(printed, 'until here nothing was changed later\nPreserving later change: panel-sizes\n')

    def test_menu_entries_of_your_own_stay(self):
        self.check('''
from motion_install import MENU_COMMAND,MENU_TITLE
for key,ours in (('panel-context-menu-commands',MENU_COMMAND),('panel-context-menu-titles',MENU_TITLE)):
 assert g.SHARED[g.TASKBAR,key](dict(key=key,old='@as []'),['mine',ours,'later'])==['mine','later']
''')

    def test_window_suggestions_are_switched_off_unless_they_were_chosen(self):
        self.check('''
schema,key=g.SUGGESTIONS
if Gio.SettingsSchemaSource.get_default().lookup(schema,True) is None:sys.exit()  # Only on Zorin OS.
tiling=Gio.Settings.new(schema);lists=dict(schema='org.gnome.shell',key='enabled-extensions',old='@as []',new='@as []')
assert g.chosen_suggestions()==[]
tiling.set_boolean(key,True);undo([lists]);assert tiling.get_user_value(key) is None,'ours, or an earlier version wrote nothing down'
tiling.set_boolean(key,False);undo([lists]);assert tiling.get_user_value(key).unpack() is False,'switched off since'
for value in (True,False):
 tiling.set_boolean(key,value);chosen=g.chosen_suggestions();undo([lists,*chosen]);assert tiling.get_user_value(key).unpack() is value
tiling.set_boolean(key,True);undo([dict(lists,schema='org.gnome.mutter',key='dynamic-workspaces',old='true',new='false')])
assert tiling.get_boolean(key),'the rest of an undo that stopped half-way'
''')


    def test_undo_waits_until_gnome_has_switched_everything_off(self):
        # GNOME answers at once and does it in the background, starting others of ours again meanwhile.
        self.check('''
from types import SimpleNamespace as N
import gnome_install as i
def waited(*rounds,shell=True,limit=30):
 clock=[0];asked=[]
 def call_sync(name,path,interface,method,*rest):
  if method=='NameHasOwner':return N(unpack=lambda:(shell,))
  asked.append(method);states=rounds[min((len(asked)-1)//len(g.EXTENSIONS),len(rounds)-1)]
  if states is None:asked.extend([None]*(len(g.EXTENSIONS)-1));raise GLib.Error('busy')
  return N(unpack=lambda:(dict(state=states[(len(asked)-1)%len(g.EXTENSIONS)]) if states else {},))
 g.bindings=lambda:(N(bus_get_sync=lambda *a:N(call_sync=call_sync),BusType=Gio.BusType,DBusCallFlags=Gio.DBusCallFlags),GLib)
 i.time=N(monotonic=lambda:clock[0],sleep=lambda s:clock.__setitem__(0,clock[0]+s))
 i.wait_until_off(limit);waits=round(clock[0]/.2);clock[0]=0
 i.let_shell_clean_up();assert clock[0]==(12 if shell else 0),'settings only change once the Shell has cleaned up'
 return waits
on,starting,stopping,off=[1]*6,[2,2,8,2,2,2],[2,2,2,2,2,7],[2]*6
assert waited(off)==0 and waited([])==0,'nothing of ours is on, or known'
assert waited(on,starting,on,stopping,off)==4
assert waited(on,None,off)==2,'too busy to answer once'
assert waited([3,2,6,4,2,2])==0,'an extension that failed is not running either'
assert waited(on,shell=False)==0,'no desktop is running'
assert waited(on,limit=1)>=5,'gives up after a while'
''')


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
