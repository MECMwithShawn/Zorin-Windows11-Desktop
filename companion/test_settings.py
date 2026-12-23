"""Boundary and recovery tests; never change the live desktop."""
import datetime
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock,patch,Mock
import settings_backend as settings
import wallpaper

class SettingsTests(unittest.TestCase):
    def test_gnome_offers_its_single_screen_timeout(self):
        with patch.object(settings,'is_gnome',return_value=True):
            state=settings.snapshot()
        self.assertIsNone(state['batteryTimeout']);self.assertIn('screenTimeout',state)

    def test_rejects_untrusted_commands_and_wrong_types(self):
        with patch.object(settings,'run') as run,patch.object(settings,'set_property') as set_property:
            for name,value in [('volume',True),('volume',101),('muted','false'),('screenTimeout',True),('screenTimeout',999),('wifi',1),('bluetooth','on'),('dnd',0),('shell','touch /tmp/unwanted')]:
                with self.subTest(name=name,value=value),self.assertRaises(ValueError):settings.apply(name,value)
            run.assert_not_called();set_property.assert_not_called()
        with self.assertRaises(ValueError):settings.launch('sh -c anything')
    def test_taskbar_routes_to_motion_host_when_installed(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            host=home/'.local/share/gnome-shell/extensions/zorin11-motion@zorin-os-fixes/taskbar-settings.js'
            env = {'DISPLAY': ':8'}
            with patch.object(settings.Path,'home',return_value=home),patch.object(settings,'is_gnome',return_value=True),patch.object(settings.shutil,'which',return_value='/usr/bin/gjs'),patch.object(settings.subprocess,'Popen') as launch,patch.object(settings,'child_environment',return_value=env):
                settings.launch('panel')
                launch.assert_called_with(settings.TOOLS['panel'],start_new_session=True,env=env)
                host.parent.mkdir(parents=True);host.write_text('// installed host')
                settings.launch('panel')
                launch.assert_called_with(['gjs','-m',str(host)],start_new_session=True,env=env)
                with patch.object(settings,'is_gnome',return_value=False):
                    settings.launch('panel')
                    launch.assert_called_with(settings.TOOLS['panel'],start_new_session=True,env=env)

    def test_missing_sound_output_is_not_applied(self):
        with patch.object(settings,'sound_outputs',return_value=[{'id':'speaker','name':'Speakers'}]),patch.object(settings,'run') as run:
            with self.assertRaises(ValueError):settings.apply('output','removed-device')
            run.assert_not_called()
    def test_missing_bluetooth_service_is_not_waited_for(self):
        with tempfile.TemporaryDirectory() as directory:
            bus=Mock();bus.name_has_owner.return_value=False
            with patch.object(settings.dbus,'SystemBus',return_value=bus),patch.object(settings.dbus,'Interface') as interface:
                with patch.object(settings.hardware_controls,'BLUETOOTH',Path(directory)/'missing'):
                    self.assertEqual(settings.bluetooth_objects(),{})
                bus.get_object.assert_not_called()
                # An adapter without its service: asking is what starts the service.
                interface.return_value.GetManagedObjects.return_value={'/adapter':{}}
                with patch.object(settings.hardware_controls,'BLUETOOTH',Path(directory)):
                    self.assertEqual(settings.bluetooth_objects(),{'/adapter':{}})
        import platform_ui
        bus=MagicMock();bus.__enter__.return_value.name_has_owner.return_value=False
        with patch.object(settings.hardware_controls,'connection',return_value=bus),patch.object(platform_ui,'run',return_value='') as run:
            self.assertFalse(platform_ui.desktop_status()['bluetooth'])
            self.assertNotIn(['bluetoothctl','show'],[c.args[0] for c in run.call_args_list])

    def test_gnome_settings_pages_exist(self):
        if not settings.is_gnome():self.skipTest('GNOME only')
        # GNOME 46. It ignores a name it does not know and opens the page used last.
        known={'applications','background','bluetooth','display','keyboard','mouse','network','notifications',
               'power','printers','privacy','sound','system about','system datetime','system users','universal-access',''}
        for key,command in settings.TOOLS.items():
            if command[0]=='gnome-control-center':self.assertIn(' '.join(command[1:]),known,key)

    def test_batteries_of_accessories_are_not_the_pc(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(settings.hardware_controls,'POWER_SUPPLY',Path(directory)):
            def add(name,**files):
                (Path(directory)/name).mkdir()
                for key,value in files.items():(Path(directory)/name/key).write_text(value+'\n')
            add('hidpp_battery_0',type='Battery',scope='Device',capacity='55',status='Discharging')
            self.assertEqual(settings.snapshot()['batteries'],[])
            add('BAT0',type='Battery',capacity='80',status='Charging')
            self.assertEqual(settings.snapshot()['batteries'],[dict(percent=80,status='Charging')])

    def test_refused_change_never_shows_the_command(self):
        for error in (subprocess.CalledProcessError(1,['pactl'],stderr='Connection refused'),subprocess.TimeoutExpired(['pactl'],4)):
            with patch.object(settings.subprocess,'check_output',side_effect=error),patch.object(settings,'print',create=True) as log:
                with self.assertRaises(RuntimeError) as shown:settings.apply('muted',True)
            self.assertNotIn('pactl',str(shown.exception));log.assert_called_once()

    def test_extension_switches_show_the_new_value_at_once(self):
        from app import Hub
        for action,key,field in (('settings-task-view-button','task-view-button','taskViewButton'),('settings-tray-drawer','tray-drawer','trayDrawer')):
            for locked in (False,True):
                stored={key:True};shown=[]
                store=Mock(get_boolean=stored.get,set_boolean=lambda k,v:None if locked else stored.update({k:v}))
                hub=SimpleNamespace(extension_settings=lambda _:store,settings_data={field:True},settings_generation=4)
                hub.update_settings_surface=lambda:shown.append(hub.settings_data[field])
                with self.subTest(action=action,locked=locked):
                    Hub.settings_action(hub,SimpleNamespace(mode='settings'),dict(action=action,value=False))
                    self.assertEqual(shown,[locked]);self.assertEqual(hub.settings_generation,5)

    def test_boolean_preserves_dbus_type(self):
        with patch.object(settings,'set_property') as setter:
            settings.apply('bounceKeys',True)
            self.assertEqual(setter.call_args.args[:2],('accessibility','/BounceKeys'))
            self.assertIsInstance(setter.call_args.args[2],settings.dbus.Boolean)

class WallpaperTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=Path(self.temp.name)
        self.patches=[patch.object(wallpaper,'is_gnome',return_value=False),patch.object(wallpaper,'CONFIG',root),patch.object(wallpaper,'ROOT',root/'images'),patch.object(wallpaper,'STATE',root/'state.json')]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.temp.cleanup()
    def test_allowlist_rejects_insecure_and_lookalike_hosts(self):
        for url in ['http://www.bing.com/a','https://bing.com.example.com/a','https://user@bing.com/a','https://bing.com:444/a','file:///etc/passwd','https://127.0.0.1/a']:
            self.assertFalse(wallpaper.allowed_url(url),url)
        self.assertTrue(wallpaper.allowed_url('https://res.public.onecdn.static.microsoft/creativeservice/a.jpg'))
    def test_spotlight_extracts_only_image_metadata(self):
        ad={'title':'Landscape','copyright':'Photographer','landscapeImage':{'asset':'https://example.microsoft.com/image.jpg'},'trackingUrl':'https://example.microsoft.com/tracking'}
        payload={'batchrsp':{'items':[{'item':json.dumps({'ad':ad})}]}}
        with patch.object(wallpaper,'fetch',return_value=json.dumps(payload)) as fetch:
            result=wallpaper.candidates('spotlight')
            self.assertEqual(result,[{'url':ad['landscapeImage']['asset'],'title':'Landscape','credit':'Photographer'}])
            self.assertEqual(fetch.call_count,1)
    def test_bing_empty_response_uses_official_fallback(self):
        payload={'images':[{'urlbase':'/th?id=OHR.Test','title':'Test','copyright':'Credit'}]}
        with patch.object(wallpaper,'fetch',side_effect=[b'',json.dumps(payload)] ) as fetch:
            self.assertEqual(wallpaper.candidates('bing')[0]['title'],'Test')
            self.assertEqual(fetch.call_count,2)
            self.assertIn('www.bing.com/HPImageArchive.aspx',fetch.call_args.args[0])
    def test_daily_retry_and_success_guard(self):
        wallpaper.save({'source':'spotlight','daily':True,'lastDay':'2000-01-01','lastAttempt':0})
        self.assertTrue(wallpaper.due())
        state=wallpaper.load();state['lastAttempt']=wallpaper.time.time();wallpaper.save(state)
        self.assertFalse(wallpaper.due())
        state['lastAttempt']=0;state['lastDay']=datetime.date.today().isoformat();wallpaper.save(state)
        self.assertFalse(wallpaper.due())
        wallpaper.configure('source','current');self.assertFalse(wallpaper.due())
    def test_update_failure_keeps_previous_selection(self):
        wallpaper.save({'source':'spotlight','daily':True,'current':'existing','lastDay':'2000-01-01'})
        with patch.object(wallpaper,'download',side_effect=OSError('offline')):
            with self.assertRaises(OSError):wallpaper.update()
        state=wallpaper.load();self.assertEqual(state['current'],'existing');self.assertEqual(state['error'],'offline');self.assertFalse(wallpaper.due())
    def test_restore_preserves_later_manual_changes(self):
        wallpaper.save({'source':'spotlight','daily':True,'appliedPath':'managed.jpg','original':{'/a':'old.jpg','/b':None,'/c':'previous.jpg'}})
        xf=Mock();bus=Mock()
        with patch.object(wallpaper,'properties',return_value={'/a':'managed.jpg','/b':'managed.jpg','/c':'manual.jpg'}),patch.object(wallpaper.dbus,'SessionBus',return_value=bus),patch.object(wallpaper.dbus,'Interface',return_value=xf):
            wallpaper.restore()
        xf.SetProperty.assert_called_once_with('xfce4-desktop','/a','old.jpg');xf.ResetProperty.assert_called_once_with('xfce4-desktop','/b',False)
        self.assertFalse(wallpaper.load()['daily']);self.assertNotIn('original',wallpaper.load())
    def test_partial_apply_retains_recovery_paths(self):
        picture=Path(self.temp.name)/'image.jpg';picture.write_bytes(b'placeholder')
        wallpaper.save({'history':[],'appliedPath':'previous-managed.jpg','original':{'/a/last-image':'original.jpg'}})
        with patch.object(wallpaper,'image_path',return_value=picture),patch.object(wallpaper,'properties',side_effect=[{'/a/last-image':'previous-managed.jpg'},{}]),patch.object(wallpaper.subprocess,'check_output',return_value='DP-2 connected'),patch.object(wallpaper,'set_property',side_effect=RuntimeError('desktop service stopped')):
            with self.assertRaises(RuntimeError):wallpaper.apply('id')
        state=wallpaper.load();self.assertEqual(state['original']['/a/last-image'],'original.jpg');self.assertEqual(set(state['appliedPaths']),{str(picture),'previous-managed.jpg'})
    def test_history_path_cannot_escape_cache(self):
        for ident in ['../../etc/passwd','foo','a'*24]:
            with self.assertRaises(ValueError):wallpaper.image_path(ident)

if __name__=='__main__':unittest.main()
