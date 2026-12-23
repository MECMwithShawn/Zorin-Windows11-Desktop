"""The "Windows 11 Desktop" box in Startup Applications: only a change of the tick itself counts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import gnome_setup

MAIN, GLASS, AUDIO = (f'zorin11{part}@zorin-os-fixes' for part in ('', '-glass', '-audio'))
# Stands in for gsettings and gnome-extensions, with the settings in a file.
TOOL = '''#!/usr/bin/python3
import json,os,sys
path=os.environ['SETTINGS'];state=json.load(open(path));tool,(action,*rest)=os.path.basename(sys.argv[0]),sys.argv[1:]
if tool=='gsettings':
 if action=='get':value=state[rest[1]];print(str(value).lower() if isinstance(value,bool) else value)
 else:state[rest[1]]=json.loads(rest[2])
else:
 on,off=state['enabled-extensions'],state['disabled-extensions']
 to,out=(on,off) if action=='enable' else (off,on)
 if rest[0] not in to:to.append(rest[0])
 if rest[0] in out:out.remove(rest[0])
json.dump(state,open(path,'w'))
'''


class StartupSwitch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.entry = self.home/'.config/autostart/zorin11-desktop.desktop'
        self.entry.parent.mkdir(parents=True)
        for name in ('gsettings', 'gnome-extensions'):
            tool = self.home/'bin'/name;tool.parent.mkdir(exist_ok=True)
            tool.write_text(TOOL);tool.chmod(0o755)
        self.set(['dash@zorin', *gnome_setup.EXTENSIONS], ['own@x'])

    def set(self, on, off, paused=False):
        (self.home/'settings').write_text(json.dumps({'enabled-extensions': on, 'disabled-extensions': off, 'disable-user-extensions': paused}))

    def settings(self):
        return json.loads((self.home/'settings').read_text())

    def on(self):
        return set(self.settings()['enabled-extensions'])

    def switch(self, extension, on):
        subprocess.run([self.home/'bin/gnome-extensions', 'enable' if on else 'disable', extension], check=True,
                       env=dict(os.environ, SETTINGS=str(self.home/'settings')))

    def written(self, ticked):
        """The entry is written, by the box or by an update."""
        self.entry.write_text('[Desktop Entry]\nName=x\n'+('' if ticked else 'X-GNOME-Autostart-enabled=false\n'))
        env = {k: v for k, v in os.environ.items() if k != 'XDG_STATE_HOME'}
        subprocess.run([ROOT/'startup-toggle/zorin11-startup-sync'], check=True, capture_output=True,
                       env=dict(env, HOME=str(self.home), SETTINGS=str(self.home/'settings'), PATH=f'{self.home}/bin:{os.environ["PATH"]}'))

    def test_the_box_switches_the_whole_layout(self):
        self.written(False)
        self.assertEqual(self.on(), {'dash@zorin'})
        self.written(True)
        self.assertEqual(self.on(), {'dash@zorin', *gnome_setup.EXTENSIONS})
        self.assertIn('own@x', self.settings()['disabled-extensions'])

    def test_updates_and_the_box_leave_your_own_choices_alone(self):
        self.switch(GLASS, False);self.written(True)
        self.assertNotIn(GLASS, self.on())
        self.written(False);self.switch(AUDIO, True);self.written(False)
        self.assertEqual(self.on(), {'dash@zorin', AUDIO})
        self.written(True)
        self.assertEqual(self.on(), {'dash@zorin', *gnome_setup.EXTENSIONS}-{GLASS})
        self.switch(MAIN, False);self.written(True)
        self.assertNotIn(MAIN, self.on())

    def test_a_layout_switched_off_by_the_earlier_script_comes_back_whole(self):
        self.set(['dash@zorin', GLASS], [e for e in gnome_setup.EXTENSIONS if e != GLASS])
        self.written(False)
        self.assertEqual(self.on(), {'dash@zorin'})
        self.written(True)
        self.assertEqual(self.on(), {'dash@zorin', *gnome_setup.EXTENSIONS})

    def test_paused_extensions_resume_only_with_the_box(self):
        self.set([*gnome_setup.EXTENSIONS], [], True);self.written(True)
        self.assertTrue(self.settings()['disable-user-extensions'])
        self.written(False)
        self.assertFalse(self.settings()['disable-user-extensions'])


if __name__ == '__main__':
    unittest.main()
