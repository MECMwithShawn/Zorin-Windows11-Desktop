#!/usr/bin/python3
"""Win+S, Win+I, the taskbar's right-click menu and theme changes in a private headless GNOME Shell."""
import ast,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
from gnome_live import until,systemd_fixture
ROOT=Path(__file__).resolve().parents[1]
UUID='zorin11@zorin-os-fixes'
USER_THEME='user-theme@gnome-shell-extensions.gcampax.github.com'
FIXTURE_JS=r'''
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
const XML='<node><interface name="local.zorin11.ClashTest"><method name="Call"><arg direction="in" type="s"/><arg direction="out" type="s"/></method></interface></node>';
const MENU='file:///usr/share/gnome-shell/extensions/zorin-taskbar@zorinos.com/appIcons.js';
export default class Fixture extends Extension {
 enable(){this.bus=Gio.DBusExportedObject.wrapJSObject(XML,this);this.bus.export(Gio.DBus.session,'/local/zorin11/ClashTest');this.owner=Gio.bus_own_name_on_connection(Gio.DBus.session,'local.zorin11.ClashTest',0,null,null);
  this.keyboard=Clutter.get_default_backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);this.items={};
  import(MENU).then(m=>{this.menu=m.MyShowAppsIconMenu;});}
 press(key){for(const [k,state] of [[Clutter.KEY_Super_L,1],[key,1],[key,0],[Clutter.KEY_Super_L,0]])this.keyboard.notify_keyval(GLib.get_monotonic_time(),k,state);}
 Call(text){
  const [action,value]=text.split(' ');
  if(action==='hide')Main.overview.hide();
  else if(action==='press')this.press(Clutter['KEY_'+value]);
  else if(action==='close')Main.panel.statusArea.quickSettings.menu.close();
  else if(action==='disable')Main.extensionManager.disableExtension(value);
  else if(action==='enable')Main.extensionManager.enableExtension(value);
  else if(action==='menu'){
   this.items={};
   const fake={_appendMenuItem:title=>({connect:(_signal,open)=>{this.items[title]=open;}})};
   for(const [title,program] of [['System Monitor','gnome-system-monitor'],['Files','nautilus'],['Settings','gnome-control-center'],['Zorin Appearance','zorin-appearance'],['Other','true']])
    this.menu.prototype._appendItem.call(fake,{title,cmd:[program]});
  }
  else if(action==='open')this.items[value.replace('_',' ')]();
  const theme=St.ThemeContext.get_for_stage(global.stage).get_theme();
  return JSON.stringify({overview:Main.overview.visible,quick:!!Main.panel.statusArea.quickSettings?.menu.isOpen,ready:!!this.menu,menu:Object.keys(this.items),
   state:Main.extensionManager.lookup('zorin11@zorin-os-fixes')?.state,user:Main.extensionManager.lookup('user-theme@gnome-shell-extensions.gcampax.github.com')?.state,
   sheet:theme.application_stylesheet?.get_path()??'',base:theme.default_stylesheet?.get_uri()??'',missing:theme.get_custom_stylesheets().filter(f=>!f.query_exists(null)).length});
 }
 disable(){this.bus.unexport();Gio.bus_unown_name(this.owner);}
}
'''

def session(temp,output):
    from gi.repository import Gio,GLib
    extensions=temp/'data/gnome-shell/extensions';extension=extensions/UUID
    shutil.copytree(ROOT/'gnome-extension',extension)
    for icon in ('start.svg','search.svg','taskview.svg'):shutil.copy(ROOT/'companion'/icon,extension/icon)
    subprocess.run(['glib-compile-schemas',str(extension/'schemas')],check=True)
    fixture=extensions/'clash-fixture@test';fixture.mkdir()
    (fixture/'metadata.json').write_text(json.dumps(dict(uuid='clash-fixture@test',name='Clash test',description='Isolated test only',**{'shell-version':['46']})))
    (fixture/'extension.js').write_text(FIXTURE_JS)
    apps=temp/'data/applications';apps.mkdir()
    (apps/'io.missioncenter.MissionCenter.desktop').write_text('[Desktop Entry]\nType=Application\nName=Task Manager\nExec=/bin/true\n')
    (apps/'zorin11-resource-monitor.desktop').write_text('[Desktop Entry]\nType=Application\nName=Resource Monitor\nExec=/bin/true\n')
    def setting(schema,key,value=None):
        if value is not None:subprocess.run(['gsettings','set',schema,key,value],check=True)
        text=subprocess.check_output(['gsettings','get',schema,key],text=True).strip()
        return ast.literal_eval(text.removeprefix('@as '))if text[0] in '[@\'' else text
    quick=('org.gnome.shell.keybindings','toggle-quick-settings')
    hide=('org.gnome.shell.extensions.zorin-taskbar','intellihide-key-toggle')
    theme=('org.gnome.shell.extensions.user-theme','name')
    assert setting(*quick)==['<Super>s'] and setting(*hide)==['<Super>i'],'Zorin moved its shortcuts; the clash may be gone'
    setting(*theme,'ZorinBlue-Dark')
    shell=Gio.Settings.new('org.gnome.shell')
    shell.set_strv('enabled-extensions',['zorin-taskbar@zorinos.com','zorin-menu@zorinos.com',USER_THEME,UUID,'clash-fixture@test'])
    shell.set_string('welcome-dialog-last-shown-version','46.0');Gio.Settings.sync()
    opened=temp/'opened';runtime=temp/'stub';runtime.mkdir()
    (runtime/'app.py').write_text("import sys;from pathlib import Path;p=Path(%r);p.write_text((p.read_text() if p.exists() else '')+sys.argv[1]+'\\n')"%str(opened))
    os.environ['ZORIN11_RUNTIME_DIR']=str(runtime)
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    def test(action=''):
        return json.loads(bus.call_sync('local.zorin11.ClashTest','/local/zorin11/ClashTest','local.zorin11.ClashTest','Call',GLib.Variant('(s)',(action,)),None,0,5000,None).unpack()[0])
    log=(output/'shell.log').open('w');failures=[]
    def check(ok,text):
        print('ok  ' if ok else 'FAIL',text,flush=True)
        if not ok:failures.append(text)
    def soon(ready):
        # A theme change takes longer on a busy computer.
        end=time.monotonic()+6
        while not ready() and time.monotonic()<end:time.sleep(.1)
        time.sleep(.3);return ready()
    def reload():
        test('disable '+UUID);until(lambda:test()['state']==2);test('enable '+UUID);until(lambda:test()['state']==1);time.sleep(1.5) # A key pressed while the Shell is still settling is dropped.
    def press(key,expected):
        opened.unlink(missing_ok=True);test('press '+key)
        end=time.monotonic()+6
        while time.monotonic()<end and not opened.exists() and not test()['quick']:time.sleep(.05)
        time.sleep(.15);state=test();got=opened.read_text().split() if opened.exists() else []
        if state['quick']:test('close');time.sleep(.3)
        if got!=[expected] or state['quick']:print('    pressed',key,'opened',got,'Quick Settings',state['quick'],flush=True)
        return got==[expected] and not state['quick']
    helper=subprocess.Popen(['/usr/bin/python3',__file__,'--systemd-fixture'],stdout=log,stderr=subprocess.STDOUT);time.sleep(.3)
    # Zorin's own mode has no high-contrast style, so the result must not depend on who runs this.
    process=subprocess.Popen(['gnome-shell','--mode=user','--headless','--wayland','--virtual-monitor','1280x800','--wayland-display','clash-test'],stdout=log,stderr=subprocess.STDOUT)
    try:
        until(lambda:test()['state']==1 and test()['ready']);time.sleep(1.5);test('hide');until(lambda:not test()['overview'])
        press('s','--search') # The first key only wakes the virtual keyboard.
        tries=[]
        for _ in range(6):
            tries.append((press('s','--search'),press('i','--settings')));reload()
        check(all(a for a,_ in tries),f'Win+S opens only Search ({sum(a for a,_ in tries)} of 6 reloads)')
        check(all(b for _,b in tries),f'Win+I opens Settings ({sum(b for _,b in tries)} of 6 reloads)')
        test('disable '+UUID);until(lambda:test()['state']==2)
        check(setting(*quick)==['<Super>s'] and setting(*hide)==['<Super>i'],'Turning the theme off gives both keys back')
        setting(*quick,"['<Super>q']");test('enable '+UUID);until(lambda:test()['state']==1)
        check(setting(*quick)==['<Super>q'],'A Quick Settings key moved elsewhere is kept')
        test('menu');items=test()['menu']
        check(items==['Resource Monitor','File Explorer','Settings','Personalize','Other'],f'Taskbar menu: {items}')
        monitor=temp/'data/applications/zorin11-resource-monitor.desktop';monitor.unlink()
        def without():test('menu');return test()['menu'][0]=='Task Manager'
        check(soon(without),'Without Resource Monitor that entry opens Task Manager')
        if 'File Explorer' in items:
            opened.unlink(missing_ok=True);test('open File_Explorer');until(opened.exists)
            check(opened.read_text().split()==['--explorer'],'Files opens File Explorer')
        sheets=[]
        for name in ('ZorinBlue-Light','ZorinBlue-Dark','ZorinBlue-Light'):
            setting(*theme,name);sheets.append(soon(lambda:name in test()['sheet']))
        check(all(sheets),f'Dark/light reaches the Shell {sheets}')
        contrast=[]
        for value,wanted in (('true',True),('false',False)):
            setting('org.gnome.desktop.a11y.interface','high-contrast',value);contrast.append(soon(lambda:('high-contrast' in test()['base'])==wanted))
        check(all(contrast),f'High contrast reaches the Shell {contrast}')
        reload();test('disable '+USER_THEME);soon(lambda:test()['user']==2);state=test()
        check(state['user']==2 and not state['missing'],f"User Themes turns off cleanly (state {state['user']}, {state['missing']} missing files)")
        log.flush();text=(output/'shell.log').read_text()
        check('Error opening file /tmp/axentra-appearance' not in text,'No deleted style file in the log')
    finally:
        for child in (process,helper):
            if child.poll() is None:child.kill();child.wait()
        log.close()
    assert not failures,failures

if __name__=='__main__':
    if '--systemd-fixture' in sys.argv:systemd_fixture()
    elif '--session' in sys.argv:session(Path(sys.argv[-2]),Path(sys.argv[-1]))
    else:
        output=Path(os.environ.get('ZORIN11_TEST_OUTPUT','/tmp/zorin11-shortcut-clash-test'));output.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='zorin11-shortcut-clash-') as directory:
            temp=Path(directory)
            for name in ('data','config','cache','runtime'):(temp/name).mkdir(mode=0o700)
            env=dict(os.environ,XDG_DATA_HOME=str(temp/'data'),XDG_CONFIG_HOME=str(temp/'config'),XDG_CACHE_HOME=str(temp/'cache'),XDG_RUNTIME_DIR=str(temp/'runtime'),GSETTINGS_BACKEND='dconf',XDG_CURRENT_DESKTOP='zorin:GNOME',XDG_SESSION_TYPE='wayland',GTK_USE_PORTAL='0',WAYLAND_DISPLAY='clash-test',DISPLAY='',XAUTHORITY='')
            result=subprocess.run(['dbus-run-session','--','/usr/bin/python3',__file__,'--session',str(temp),str(output)],env=env,capture_output=True,text=True,timeout=120)
            print(result.stdout)
            if result.returncode:print(result.stderr[-3000:]);print((output/'shell.log').read_text()[-4000:])
            raise SystemExit(result.returncode)
