#!/usr/bin/python3
"""Keep-on lock on a private GNOME Wayland session.

Locks through the real org.gnome.ScreenSaver service and watches ActiveChanged,
the signal gsd-power turns the displays off on. Never touches the real session.
"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from gnome_live import until, systemd_fixture

ROOT = Path(__file__).resolve().parents[1]
UUID = 'zorin11-lock-test@zorin-os-fixes'
OTHER = 'earlier-test@zorin-os-fixes'
SLOW = 'slow-test@zorin-os-fixes'
WRAPPER = r'''
import Base from './lockscreen.js';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
const XML='<node><interface name="local.zorin11.KeepTest"><method name="Call"><arg type="s" direction="in"/><arg type="s" direction="out"/></method></interface></node>';
export default class Test extends Base {
 enable(){super.enable();this.hook();if(this.bus)return;this.bus=Gio.DBusExportedObject.wrapJSObject(XML,this);this.bus.export(Gio.DBus.session,'/local/zorin11/KeepTest');this.owner=Gio.bus_own_name_on_connection(Gio.DBus.session,'local.zorin11.KeepTest',0,null,null);}
 hook(){if(!this._keepAwake)return;if(this.idle!==undefined)this._keepAwake._idleTime=()=>this.idle;}
 Call(text){const p=JSON.parse(text);Main.overview.hide();
  if(p.idle!==undefined)this.idle=p.idle;
  this.hook();
  if(p.unlock)Main.screenShield.deactivate(false);
  return JSON.stringify({active:Main.screenShield.active,locked:Main.screenShield.locked,black:Main.screenShield._shortLightbox.visible,slow:Main.extensionManager.lookup('slow-test@zorin-os-fixes')?.state,self:Main.extensionManager.lookup('zorin11-lock-test@zorin-os-fixes')?.state});}
}
'''


def session(temp):
    from gi.repository import Gio, GLib
    ext = temp/'data/gnome-shell/extensions'/UUID
    shutil.copytree(ROOT/'gnome-lockscreen-extension', ext)
    (ext/'extension.js').rename(ext/'lockscreen.js')
    (ext/'extension.js').write_text(WRAPPER)
    meta = json.loads((ext/'metadata.json').read_text()); meta['uuid'] = UUID
    (ext/'metadata.json').write_text(json.dumps(meta))
    subprocess.run(['glib-compile-schemas', '--strict', str(ext/'schemas')], check=True)
    shell = Gio.Settings.new('org.gnome.shell')
    # GNOME disables and re-enables a later extension whenever an earlier one
    # leaves for the lock screen, which is what happens on the real desktop.
    other = temp/'data/gnome-shell/extensions'/OTHER
    other.mkdir()
    (other/'metadata.json').write_text(json.dumps({'uuid': OTHER, 'name': 'Other', 'description': 'Other',
                                                   'shell-version': ['46'], 'session-modes': ['user']}))
    (other/'extension.js').write_text('export default class { enable() {} disable() {} }\n')
    # A desktop-only extension whose enable() takes a while, like the taskbar's.
    slow = temp/'data/gnome-shell/extensions'/SLOW
    slow.mkdir()
    (slow/'metadata.json').write_text(json.dumps({'uuid': SLOW, 'name': 'Slow', 'description': 'Slow',
                                                  'shell-version': ['46'], 'session-modes': ['user']}))
    (slow/'extension.js').write_text("import GLib from 'gi://GLib';\n"
        "export default class { async enable() { await new Promise(r => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 800, () => (r(), GLib.SOURCE_REMOVE))); } disable() {} }\n")
    shell.set_strv('enabled-extensions', [OTHER, UUID, SLOW])
    shell.set_string('welcome-dialog-last-shown-version', '46.0')
    Gio.Settings.sync()
    log = (temp/'shell.log').open('w'); children = []
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    signals = []
    bus.signal_subscribe('org.gnome.ScreenSaver', 'org.gnome.ScreenSaver', 'ActiveChanged', '/org/gnome/ScreenSaver', None, 0,
                         lambda c, s, p, i, n, v: signals.append(v.unpack()[0]))
    def pump(seconds=.4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            GLib.MainContext.default().iteration(False); time.sleep(.02)
    def call(**p):
        return json.loads(bus.call_sync('local.zorin11.KeepTest', '/local/zorin11/KeepTest', 'local.zorin11.KeepTest',
                                        'Call', GLib.Variant('(s)', (json.dumps(p),)), None, 0, 3000, None).unpack()[0])
    def lock():
        bus.call(  'org.gnome.ScreenSaver', '/org/gnome/ScreenSaver', 'org.gnome.ScreenSaver', 'Lock',
                 None, None, 0, 8000, None, None)
        until(lambda: (pump(.1), call()['active'])[1], seconds=8)
    try:
        children.append(subprocess.Popen([sys.executable, __file__, '--systemd-fixture'], stdout=log, stderr=subprocess.STDOUT))
        time.sleep(.3)
        children.append(subprocess.Popen(['gnome-shell', '--headless', '--wayland', '--virtual-monitor', '1280x800',
                                          '--wayland-display', 'lock-test'], stdout=log, stderr=subprocess.STDOUT))
        until(call, seconds=20)
        # Activate the ScreenSaver bridge and let Gio resolve its signal
        # sender before requesting the first lock on this fresh session bus.
        active, = bus.call_sync('org.gnome.ScreenSaver', '/org/gnome/ScreenSaver',
                                'org.gnome.ScreenSaver', 'GetActive', None,
                                GLib.VariantType.new('(b)'), Gio.DBusCallFlags.NONE,
                                8000, None).unpack()
        assert not active
        until(lambda: (pump(.1), call()['slow'] == 1)[1], seconds=8)
        assert 'Exception in callback' not in (temp/'shell.log').read_text()
        call(idle=0)
        for attempt in range(3):
            lock(); pump(1.5)
            state = call()
            assert state['active'] and not state['black'] and signals == [True], (attempt, state, signals)
            call(unlock=True); until(lambda: (pump(.1), not call()['active'])[1], seconds=5); pump(1.5)
            assert signals == [True, False], (attempt, signals)
            signals.clear()
        print('PASS a manual lock skips the fade and announces the lock at once, three times in a row', flush=True)
        call(idle=60000)
        lock(); pump(1.5)
        assert signals == [True] and call()['black'], (signals, call())
        print('PASS an idle lock tells the power service at once', flush=True)
        assert 'Exception in callback' not in (temp/'shell.log').read_text()
        # GNOME skips an extension that is still switching on when the screen locks,
        # so it finishes and stays on the lock screen. Closing the lid a moment after
        # unlocking does this to the taskbar. The guard switches it off again.
        call(unlock=True); until(lambda: (pump(.1), not call()['active'])[1], seconds=5); pump(1.5)
        assert call()['slow'] == 1, call()
        call(idle=0); lock(); pump(1)
        assert call()['slow'] == 2, call()
        call(unlock=True); until(lambda: (pump(.05), not call()['active'])[1], seconds=5)
        lock()
        until(lambda: (pump(.1), call()['slow'] == 1)[1], seconds=3)
        print('PASS reproduced: a slow desktop extension is left running on the lock screen', flush=True)
        until(lambda: (pump(.2), call()['slow'] == 2)[1], seconds=9)
        state = call()
        assert state['active'] and state['self'] == 1, state
        call(unlock=True); until(lambda: (pump(.1), not call()['active'])[1], seconds=5); pump(1.5)
        assert call()['slow'] == 1, call()
        assert 'Exception in callback' not in (temp/'shell.log').read_text()
        print('PASS it is switched off while locked, and returns after unlock', flush=True)
    finally:
        for p in reversed(children):
            p.terminate()
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: p.kill(); p.wait()


if '--systemd-fixture' in sys.argv:
    systemd_fixture(); raise SystemExit
if '--session' in sys.argv:
    session(Path(sys.argv[-1])); raise SystemExit
with tempfile.TemporaryDirectory(prefix='zorin11-lock-') as directory:
    temp = Path(directory)
    for name in ('runtime', 'config', 'data', 'cache'):
        (temp/name).mkdir(mode=0o700)
    env = dict(os.environ, HOME=str(temp), XDG_RUNTIME_DIR=str(temp/'runtime'), XDG_CONFIG_HOME=str(temp/'config'),
               XDG_DATA_HOME=str(temp/'data'), XDG_CACHE_HOME=str(temp/'cache'), GSETTINGS_BACKEND='keyfile',
               XDG_CURRENT_DESKTOP='GNOME', XDG_SESSION_TYPE='wayland', GNOME_SHELL_SESSION_MODE='user',
               WAYLAND_DISPLAY='lock-test', GIO_USE_VFS='local', GTK_USE_PORTAL='0')
    result = subprocess.run(['dbus-run-session', '--', sys.executable, __file__, '--session', str(temp)],
                            env=env, capture_output=True, text=True, timeout=150)
    print(result.stdout, end='')
    if result.returncode:
        print(result.stderr[-2500:])
        if (temp/'shell.log').exists():
            print((temp/'shell.log').read_text()[-3500:])
    raise SystemExit(result.returncode)
