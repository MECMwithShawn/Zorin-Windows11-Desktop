#!/usr/bin/python3
"""Taskbar Start button image in a private headless GNOME Shell; never touches the signed-in session."""
import ast,json,os,re,shutil,subprocess,sys,tempfile,time
from pathlib import Path
from gnome_live import until,systemd_fixture
ROOT=Path(__file__).resolve().parents[1]
UUID='zorin11@zorin-os-fixes'
FIXTURE_JS=r'''
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
const XML='<node><interface name="local.zorin11.FallbackTest"><method name="Call"><arg direction="in" type="s"/><arg direction="out" type="s"/></method></interface></node>';
export default class Fixture extends Extension {
 enable(){this.bus=Gio.DBusExportedObject.wrapJSObject(XML,this);this.bus.export(Gio.DBus.session,'/local/zorin11/FallbackTest');this.owner=Gio.bus_own_name_on_connection(Gio.DBus.session,'local.zorin11.FallbackTest',0,null,null);}
 Call(action){
  const theme=Main.extensionManager.lookup('zorin11@zorin-os-fixes');
  if(action==='hide')Main.overview.hide();
  else if(action==='clock')Main.panel.statusArea.dateMenu.menu.open();
  else if(action==='clock-close')Main.panel.statusArea.dateMenu.menu.close();
  else if(action)theme.stateObj._launch(action);
  const current=global.workspace_manager.get_active_workspace_index();
  return JSON.stringify({overview:Main.overview.visible,clock:!!Main.panel.statusArea.dateMenu?.menu.isOpen,quick:!!Main.panel.statusArea.quickSettings?.menu.isOpen,
   workspaces:global.workspace_manager.n_workspaces,current,state:theme.state,error:theme.error??'',buttons:Object.keys(Main.panel.statusArea).filter(k=>k.startsWith('zorin11-')).length});
 }
 disable(){this.bus.unexport();Gio.bus_unown_name(this.owner);}
}
'''

def session(temp,output):
    from gi.repository import Gio,GLib
    sys.path[:0]=[str(ROOT),str(ROOT/'companion')]
    from gnome_bridge import call
    import desktop_guard
    extensions=temp/'data/gnome-shell/extensions'
    extension=extensions/UUID
    shutil.copytree(ROOT/'gnome-extension',extension)
    for icon in ('start.svg','search.svg','taskview.svg'):shutil.copy(ROOT/'companion'/icon,extension/icon)
    subprocess.run(['glib-compile-schemas',str(extension/'schemas')],check=True)
    fixture=extensions/'fallback-fixture@test';fixture.mkdir()
    (fixture/'metadata.json').write_text(json.dumps(dict(uuid='fallback-fixture@test',name='Fallback test',description='Isolated test only',**{'shell-version':['46']})))
    (fixture/'extension.js').write_text(FIXTURE_JS)
    shell=Gio.Settings.new('org.gnome.shell')
    shell.set_strv('enabled-extensions',['zorin-taskbar@zorinos.com','zorin-menu@zorinos.com',UUID,'fallback-fixture@test'])
    shell.set_string('welcome-dialog-last-shown-version','46.0')
    Gio.Settings.new('org.gnome.mutter').set_boolean('dynamic-workspaces',False)
    # Read in a new process: this one has no main loop to receive changes.
    def keys():return sum((ast.literal_eval(subprocess.check_output(['gsettings','get','org.gnome.desktop.wm.keybindings',key],text=True).strip().removeprefix('@as ')) for key in ('switch-windows','switch-applications')),[])
    assert '<Alt>Tab' in keys()
    Gio.Settings.sync()
    runtime=temp/'stub';runtime.mkdir()
    working="import sys;from pathlib import Path;Path(%r).write_text(' '.join(sys.argv[1:]))"%str(temp/'opened')
    app=runtime/'app.py';app.write_text(working)
    os.environ['ZORIN11_RUNTIME_DIR']=str(runtime)
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    def test(action=''):
        return json.loads(bus.call_sync('local.zorin11.FallbackTest','/local/zorin11/FallbackTest','local.zorin11.FallbackTest','Call',GLib.Variant('(s)',(action,)),None,0,5000,None).unpack()[0])
    log=(output/'shell.log').open('w')
    def begin(name):
        p=subprocess.Popen(['gnome-shell','--headless','--wayland','--virtual-monitor','1280x800','--wayland-display',name],stdout=log,stderr=subprocess.STDOUT)
        until(lambda:test()['state'] in (1,3));time.sleep(1.5);test('hide');until(lambda:not test()['overview']);return p
    def end(p):
        p.kill();p.wait()
        until(lambda:not bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','NameHasOwner',GLib.Variant('(s)',('org.gnome.Shell',)),None,0,2000,None).unpack()[0])
    fixture_process=subprocess.Popen(['/usr/bin/python3',__file__,'--systemd-fixture'],stdout=log,stderr=subprocess.STDOUT);time.sleep(.3)
    p=None
    try:
        p=begin('fallback-1')
        assert test()['state']==1 and keys()==[],'The extension owns Alt+Tab while it works'
        # A working companion is used, and nothing native opens as well.
        test('start');until(lambda:(temp/'opened').exists());time.sleep(1)
        assert not test()['overview'] and keys()==[]
        # A companion that dies at startup: every main control falls back.
        app.write_text("raise SystemExit('broken on purpose')")
        test('start');until(lambda:test()['overview']);until(lambda:'<Alt>Tab' in keys())
        test('start');until(lambda:not test()['overview'])
        test('search');until(lambda:test()['overview']);test('hide');until(lambda:not test()['overview'])
        test('clock');until(lambda:test()['clock']);test('clock-close')
        test('quick');until(lambda:test()['quick']);test('quick')
        count=test()['workspaces']
        test('new-desktop');until(lambda:test()['workspaces']==count+1)
        test('close-desktop');until(lambda:test()['workspaces']==count)
        test('switch-next');time.sleep(.6)
        app.unlink();test('tasks');until(lambda:test()['overview']);test('hide')
        print('Broken companion: Start, Search, clock, Quick Settings, Task View, desktops and Alt+Tab use Zorin\'s own',flush=True)
        # It works again: our shortcuts return without signing out.
        app.write_text(working);test('start');until(lambda:keys()==[])
        print('Repaired companion: shortcuts return to the Windows 11 desktop',flush=True)
        # Sign-out leaves them blank; the next sign-in cannot load the extension.
        end(p);assert keys()==[],'GNOME does not call disable() at sign-out'
        source=(extension/'extension.js').read_text()
        (extension/'extension.js').write_text('import "./missing.js";\n'+source)
        p=begin('fallback-2');assert test()['state']==3,test()
        assert keys()==[]
        assert desktop_guard.wait_loaded(lambda:desktop_guard.extension_loaded(bus),limit=2) is False
        subprocess.run(['/usr/bin/python3','-c','import desktop_guard,sys;from pathlib import Path;desktop_guard.restore_shortcuts(Path(sys.argv[1]))',str(temp/'none.json')],env=dict(os.environ,PYTHONPATH=str(ROOT/'companion')),check=True);assert '<Alt>Tab' in keys(),keys()
        print('Extension missing after sign-in: the check restores Alt+Tab',flush=True)
        # An error halfway through enable() hands everything back by itself.
        end(p);(extension/'extension.js').write_text(source.replace("this._watchTaskbar();\n        this._panels();","this._watchTaskbar();\n        this._panels();\n        throw Error('halfway');",1))
        assert "throw Error('halfway')" in (extension/'extension.js').read_text()
        p=begin('fallback-3');state=test()
        assert state['state']==3 and 'halfway' in state['error'] and state['buttons']==0,state
        assert '<Alt>Tab' in keys()
        # One broken feature does not stop the rest.
        end(p);(extension/'extension.js').write_text(source.replace("new SnapSuggestions()","(()=>{throw Error('one part');})()",1))
        p=begin('fallback-4');assert test()['state']==1 and keys()==[]
        assert desktop_guard.wait_loaded(lambda:desktop_guard.extension_loaded(bus),limit=2)
        print('Errors while loading: a full failure cleans up, a single broken feature is skipped',flush=True)
    finally:
        for child in (p,fixture_process):
            if child and child.poll() is None:child.kill();child.wait()
        log.close()

if __name__=='__main__':
    if '--systemd-fixture' in sys.argv:systemd_fixture()
    elif '--session' in sys.argv:session(Path(sys.argv[-2]),Path(sys.argv[-1]))
    else:
        output=Path(os.environ.get('ZORIN11_TEST_OUTPUT','/tmp/zorin11-native-fallback-test'));output.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='zorin11-native-fallback-') as directory:
            temp=Path(directory)
            for name in ('data','config','cache','runtime'):(temp/name).mkdir(mode=0o700)
            env=dict(os.environ,XDG_DATA_HOME=str(temp/'data'),XDG_CONFIG_HOME=str(temp/'config'),XDG_CACHE_HOME=str(temp/'cache'),XDG_RUNTIME_DIR=str(temp/'runtime'),GSETTINGS_BACKEND='keyfile',XDG_CURRENT_DESKTOP='GNOME',XDG_SESSION_TYPE='wayland',GTK_USE_PORTAL='0',WAYLAND_DISPLAY='native-fallback-test',DISPLAY='',XAUTHORITY='')
            result=subprocess.run(['dbus-run-session','--','/usr/bin/python3',__file__,'--session',str(temp),str(output)],env=env,capture_output=True,text=True,timeout=120)
            print(result.stdout)
            if result.returncode:print(result.stderr[-5000:]);print((output/'shell.log').read_text()[-5000:])
            raise SystemExit(result.returncode)
