"""Test the actual Settings WebView, native panel geometry and shared navigation."""
import os
import json
import pwd
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.environ.get('TEST_SETTINGS_RUNTIME', str(Path(__file__).resolve().parents[1]/'companion')))
import app
from app import Gtk, Gdk, Gio, WebKit2
from settings_pages import PANELS


assert os.environ.get('GSETTINGS_BACKEND') == 'memory'
assert Path.home().resolve() != Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
assert app.CONFIG.resolve().is_relative_to(Path.home().resolve())
assert not (app.CONFIG / 'settings-navigation.json').exists()


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.01)


class Fixture(Gtk.Application):
    resource = app.Hub.resource
    background = app.Hub.background
    settings_action = app.Hub.settings_action
    settings_busy = False
    desktop_glass = SimpleNamespace(enabled=True, active=True, image=None)
    apps = {}
    store = SimpleNamespace(state={'groups_visible': False})
    settings_data = dict(facts=dict(desktop='GNOME', model='Laptop', hostname='Studio',
                                  tools={'ax-center':True, 'events':True}), network='Studio', wifi=True)
    errors = []

    def dispatch(self, surface, message):
        try:
            app.Hub.dispatch(self, surface, message)
        except Exception as e:
            self.errors.append(str(e))
            raise

    def payload(self):
        return dict(user='Demo', avatar=None)

    def recent_history_allowed(self):
        return True


def wait(fn):
    end = time.monotonic()+12
    while not fn() and time.monotonic()<end:
        pump(.05)
    assert fn(), (ui.active, ui.current, ui.bounds, hub.errors)


def evaluate(code):
    results = []

    def done(view, result, *_):
        results.append(json.loads(view.evaluate_javascript_finish(result).to_json(0)))

    win.js(code, done)
    wait(lambda: results)
    return results[0]


def opacity(x, y):
    """How solid the window itself is at this place, below the page."""
    import cairo
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, win.get_allocated_width(), win.get_allocated_height())
    win.clear_background(win, cairo.Context(surface))
    surface.flush()
    return surface.get_data()[y*surface.get_stride() + x*4 + 3]


def shot(name):
    target = os.environ.get('ZORIN11_TEST_OUTPUT')
    if target:
        allocation = win.get_allocation()
        image = Gdk.pixbuf_get_from_window(win.get_window(), 0, 0, allocation.width, allocation.height)
        image.savev(str(Path(target)/(name+'.png')), 'png', [], [])


# Feed the real dashboard temporary inventory and recovery records.
config = Path.home()/'.config/zorin11-hub'
config.mkdir(parents=True, exist_ok=True)
with (config/'update-status.json').open('x') as record:
    json.dump(dict(checked=time.time(), security=0, count=1), record)
guard = Path.home()/'.local/state/zorin11-update-guard/state.json'
guard.parent.mkdir(parents=True, exist_ok=True)
with guard.open('x') as record:
    json.dump(dict(created=time.time(), status='checked'), record)


hub = Fixture(application_id='local.Settings.PanelTest',flags=Gio.ApplicationFlags.NON_UNIQUE)
hub.register()
hub.workers = ThreadPoolExecutor(max_workers=4)
hub.context = WebKit2.WebContext.new_ephemeral()
hub.context.register_uri_scheme('zorin11', hub.resource)
hub.context.get_security_manager().register_uri_scheme_as_local('zorin11')
hub.context.get_security_manager().register_uri_scheme_as_secure('zorin11')
win = app.Surface(hub, mode='settings')
hub.surfaces = {'settings':win}
ui = win.pages
win.show_all()
wait(lambda: ui.active=='home' and ui.summary.get('meters'))
pump(.45)
shot('home')
win.send(dict(type='show', page='diagnostics'))
wait(lambda: ui.active == 'diagnostics' and 'health' not in ui.sampling)
pump(.2)
assert len(ui.summary['health']['checks']) == 4
assert evaluate("document.querySelector('.health-toggle').getAttribute('aria-expanded') === 'false'")
win.js("document.querySelector('.health-toggle').click()")
wait(lambda: evaluate("document.querySelectorAll('#health-results:not([hidden]) .health-result').length === 4"))
pump(.25)
for name in ('Security updates', 'Restart status', 'System disk space', 'Desktop repair'):
    assert name in evaluate("document.querySelector('#health-results').innerText")
shot('diagnostics')
win.resize(820,600)
pump(.45)
assert evaluate("document.querySelector('.settings-content').scrollWidth <= document.querySelector('.settings-content').clientWidth+1")
shot('diagnostics-small')
win.resize(1120,760)
pump(.4)

# Disposable readings and coverage, without any live CPU changes or keyring access.
import hardware_settings as hardware
import hardware_health as sensors
import unittest.mock
private = hardware.SUPPORT
private.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
private.write_text(json.dumps(dict(tag='TEST123',code='11111111111',plan='Test Support',start='2024-01-01',
                                   end='2099-12-30',ship='2024-01-01',country='US',service='Test service')))
private.chmod(0o600)
db=sensors.database()
with db:
    for i in range(121):
        sensors.save(db,int(time.time())-i*15,dict(profile='cool',temp=55+i%22,cores={str(n):49+i%18 for n in range(24)},
            busy=16,watts=17,gpu=dict(temp=48,busy=7,watts=5),throttle={str(n):280 for n in range(24)},
            threads={str(n):[str(n%24),8,1600] for n in range(32)},package_ms=545,fans={'CPU 1':1800,'CPU 2':0},
            battery=dict(health=80,full=8,design=10,cycles=150,unit='Ah'),smart={},disks={'nvme0':42},boot='fixture'))
db.close()
fakepower=dict(mode='cool',installed=True,saved='cool')
with unittest.mock.patch.object(hardware,'power',return_value=fakepower), \
        unittest.mock.patch.object(hardware,'select',return_value=dict(saved='balanced')) as select:
    for page,check in [('power','Intel Turbo Boost'),('about','Support & warranty'),('hardware','Recording every 5 seconds')]:
        win.send(dict(type='show',page=page))
        wait(lambda: ui.active==page and check in evaluate("document.body.innerText"))
        pump(.3)
        shot(page)
        if page=='power':
            win.js('''let ctl=document.querySelector('select[aria-label="CPU profile"]');ctl.value='balanced';ctl.dispatchEvent(new Event("change",{bubbles:true}));''')
            wait(lambda: 'Balanced applied' in evaluate('document.body.innerText'))
            select.assert_called_once_with('balanced')
        if page=='about':
            values = evaluate("Array.from(document.querySelectorAll('.settings-specs dd'), e=>e.innerText)")
            assert 'TEST123' in values and '11111111111' in values
            assert 'Show identifiers' not in evaluate('document.body.innerText')
        if page=='hardware':
            win.js("document.querySelector('.hw-details summary').click()")
            wait(lambda: evaluate("document.querySelectorAll('.hw-details tbody tr').length===24"))
            win.js("document.querySelector('.hw-details .setting-button').click()")
            wait(lambda:'Report saved' in evaluate('document.body.innerText'))
            assert list((Path.home()/'Documents').glob('Hardware-*/Hardware.pdf'))
        win.resize(820,600)
        pump(.35)
        assert evaluate("document.querySelector('.settings-content').scrollWidth <= document.querySelector('.settings-content').clientWidth+1"),page
        shot(page+'-small')
        win.resize(1120,760)
        pump(.3)
print('PASS hardware history, visible support identifiers, profile dispatch, CSV/PDF export and narrow layouts',flush=True)

for page, key in PANELS.items():
    win.send(dict(type='show',page=page))
    wait(lambda: ui.current == key and ui.panel.get_mapped() and ui.bounds)
    pump(.45)
    rect = ui.panel.get_allocation()
    x, y = ui.panel.translate_coordinates(win, 0, 0)
    assert x > 180 and y > 55 and rect.width > 400, (page,x,y,rect.width)
    # WebKit can leave holes here without 3D graphics. The desktop must not show through.
    assert opacity(x+5, y+5) == opacity(x+rect.width-5, y+rect.height-5) == 255 and opacity(2, 2) == 0, page
    view = ui.scroll.get_child().get_child()
    assert not isinstance(view, Gtk.Label), (key,view.get_text())
    assert win.get_title()=='Settings' and not hub.errors, hub.errors
    print(page, x, y, rect.width, rect.height, flush=True)
    shot(page)
ui.open('reliability')
wait(lambda: ui.current=='reliability' and ui.panel.get_mapped())
win.resize(820,600)
pump(.65)
shot('small')
assert ui.panel.get_allocated_width()<700
ui.send('back')
wait(lambda: ui.current=='privacy')
win.send(dict(type='show',page='home'))
wait(lambda: ui.active=='home' and not ui.panel.get_mapped())
assert ui.current is None and not ui.scroll.get_child() and not hub.errors, hub.errors
assert opacity(400, 300) == 0
pump(.5)
shot('home-small')
win.destroy()
pump(.15)
hub.workers.shutdown(wait=True)
print('PASS one Settings window, all native pages, resize, back and cleanup')
