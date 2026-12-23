import datetime
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import explorer

class ExplorerTests(unittest.TestCase):
    def test_times_can_be_told_apart_in_every_language(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'notes.txt';file.touch()
            for language,setting,half,early,late in (
                    ('en_US.UTF-8','24h','AM','12:05 AM','07:05 PM'),('C','24h','AM','12:05 AM','07:05 PM'),
                    ('de_DE.UTF-8','24h','','00:05','19:05'),('de_DE.UTF-8','12h','','00:05','19:05'),
                    ('en_GB.UTF-8','24h','am','00:05','19:05'),('en_GB.UTF-8','12h','am','12:05 AM','07:05 PM')):
                with self.subTest(language=language,setting=setting),patch.object(explorer.locale,'setlocale',return_value=language),\
                        patch.object(explorer.Gio.Settings,'new') as settings,patch.object(explorer,'time',Mock(strftime=Mock(return_value=half))):
                    settings.return_value.get_string.return_value=setting
                    for hour,clock in ((0,early),(19,late)):
                        os.utime(file,(0,datetime.datetime(2026,12,21,hour,5).timestamp()))
                        self.assertEqual(explorer.entry(file)['date'],'12/21/2026 '+clock)

    def test_drive_rename_changes_display_label_only(self):
        with tempfile.TemporaryDirectory() as directory:
            names=Path(directory)/'names.json';registry=Path(directory)/'letters.json'
            drive=dict(path='/',name='Local Disk (C:)',driveId='path:/')
            with patch.object(explorer,'DRIVE_NAMES',names),patch.object(explorer,'listing',return_value={'entries':[drive]}):
                explorer.rename_drive('/','Zorin System')
                with self.assertRaises(ValueError):explorer.rename_drive('/unmounted','Other')
                for invalid in ('','bad/name','bad\\name','bad\nname','a'*65):
                    with self.assertRaises(ValueError):explorer.rename_drive('/',invalid)
            result=explorer.label_drives([dict(drive)],registry,names)
            self.assertEqual(result[0]['name'],'Zorin System (C:)')
            self.assertEqual(result[0]['path'],'/')
            self.assertEqual(result[0]['driveLetter'],'C')
    def test_system_drive_first_and_letters_survive_reconnect(self):
        with tempfile.TemporaryDirectory() as directory:
            registry=Path(directory)/'letters.json'
            def rows():
                return [dict(path='/media/usb',name='AXENTRA_OS',driveId='uuid:usb',removable=True),
                        dict(path='/',name='System'),dict(path='/media/os',name='OS',driveId='uuid:os')]
            drives=explorer.label_drives(rows(),registry)
            self.assertEqual([d['name'] for d in drives],['Local Disk (C:)','OS (D:)','AXENTRA_OS (E:)'])
            self.assertEqual([d['path'] for d in drives],['/','/media/os','/media/usb'])
            self.assertEqual(explorer.label_drives([rows()[0]],registry)[0]['driveLetter'],'E')
            reconnect=rows();reconnect[0]['path']='/media/renamed'
            self.assertEqual([d['driveLetter'] for d in explorer.label_drives(reconnect[::-1],registry)],['C','D','E'])

    def test_drive_letter_registry_rejects_reserved_and_duplicate_letters(self):
        with tempfile.TemporaryDirectory() as directory:
            registry=Path(directory)/'letters.json'
            registry.write_text('{"uuid:usb":"C","uuid:os":"D","old":"D"}')
            result=explorer.label_drives([dict(path='/',name='System'),
                dict(path='/media/usb',name='USB',driveId='uuid:usb')],registry)
            self.assertEqual([d['driveLetter'] for d in result],['C','E'])

    def test_listing_and_hidden_files(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            (p/'Folder').mkdir();(p/'note.txt').write_text('hello');(p/'.hidden').touch()
            data=explorer.listing(directory)
            self.assertEqual([x['name'] for x in data['entries']],['Folder','note.txt'])
            self.assertEqual(data['entries'][1]['size'],5)
            self.assertEqual(len(explorer.listing(directory,True)['entries']),3)

    def test_copy_move_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);a=p/'source';b=p/'target';a.mkdir();b.mkdir()
            source=a/'note.txt';source.write_text('source');(b/'note.txt').write_text('existing')
            result=explorer.paste([str(source)],str(b))
            self.assertEqual(Path(result[0]).name,'note - Copy.txt')
            self.assertEqual((b/'note.txt').read_text(),'existing')
            self.assertEqual(source.read_text(),'source')
            c=p/'moved';c.mkdir()
            result=explorer.paste([str(source)],str(c),True)
            self.assertFalse(source.exists());self.assertEqual(Path(result[0]).read_text(),'source')

    def test_create_rename_and_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            explorer.create_folder(directory,'new')
            explorer.rename(str(p/'new'),'renamed')
            self.assertTrue((p/'renamed').is_dir())
            (p/'occupied').write_text('keep')
            with self.assertRaises(FileExistsError):explorer.rename(str(p/'renamed'),'occupied')
            self.assertEqual((p/'occupied').read_text(),'keep')
            for invalid in ('','..','../outside','name/child'):
                with self.assertRaises(ValueError):explorer.create_folder(directory,invalid)

    def test_recursive_copy_and_self_copy_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);src=p/'source';src.mkdir();(src/'nested').mkdir();(src/'nested/file').write_text('content')
            target=p/'target';target.mkdir()
            explorer.paste([str(src)],str(target))
            self.assertEqual((target/'source/nested/file').read_text(),'content')
            with self.assertRaises(ValueError):explorer.paste([str(src)],str(src/'nested'))

    def test_onedrive_gets_its_own_navigation_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);drive=root/'OneDrive';(drive/'Docs').mkdir(parents=True)
            config=root/'config/axentra/onedrive';config.mkdir(parents=True)
            (config/'config.toml').write_text(f'client_id = "x"\nmount_point = "{drive}"\n')
            with patch.dict(explorer.os.environ,{'XDG_CONFIG_HOME':str(root/'config')}),\
                 patch.object(explorer,'_onedrive_name',return_value='OneDrive - Personal'),\
                 patch.dict(explorer.CLOUD_CACHE,{'at':-60.0,'value':[]}):
                self.assertEqual(explorer.cloud_places(),[dict(name='OneDrive - Personal',path=str(drive),icon='axentra-onedrive')])
                data=explorer.listing(str(drive))
                self.assertEqual(data['title'],'OneDrive - Personal')
                self.assertEqual(data['clouds'][0]['path'],str(drive))
                self.assertNotIn(str(drive),[e['path'] for e in explorer.listing('::computer')['entries']])
            with patch.dict(explorer.os.environ,{'XDG_CONFIG_HOME':str(root/'missing')}),\
                 patch.dict(explorer.CLOUD_CACHE,{'at':-60.0,'value':[]}):
                self.assertEqual(explorer.cloud_places(),[])

    def test_known_folders_follow_their_real_names(self):
        with patch.object(explorer,'place_paths',return_value=[dict(name='Documents',path='/x/Dokumente'),dict(name='Downloads',path='/y')]):
            self.assertEqual(explorer.known_folders('Downloads','Documents'),[Path('/y'),Path('/x/Dokumente')])

    def test_virtual_locations_are_real_paths(self):
        entries=explorer.listing('::home')['entries']+explorer.listing('::computer')['entries']
        self.assertTrue(all(Path(e['path']).exists() for e in entries))
        self.assertTrue(any(e['path']=='/' for e in entries))

    def test_search_can_stop_inside_a_single_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            for i in range(20):
                (Path(directory)/str(i)).touch()
            checks = iter([False, False, True])
            with patch.object(explorer, 'cloud_places', return_value=[]):
                self.assertIsNone(explorer.search(directory, '*', cancelled=lambda: next(checks)))
                expired = explorer.search(directory, '*', seconds=0)
                self.assertTrue(expired['limited'])
                self.assertEqual(expired['entries'], [])

    def test_running_out_of_folder_watches_stops_nothing(self):
        import app
        with patch('app.Gio.File.new_for_path') as file:
            file.return_value.monitor_directory.side_effect = app.GLib.Error('Unable to find default local file monitor type')
            self.assertIsNone(app.watch_folder('/example', lambda *_: None))

    def test_folder_monitor_cannot_cancel_newer_search_or_navigation(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app import Hub
        surface = SimpleNamespace(location='/example', request_id=0, ready=False,
            set_title=Mock(), update=Mock(), file_monitor=None)
        hub = SimpleNamespace(background=Mock(), load_folder=Mock(), surfaces={str(id(surface)):surface})
        with patch('app.Gio.File.new_for_path') as file, patch('app.GLib.timeout_add') as timer, \
             patch('app.file_thumbnails.prefetch'):
            Hub.load_folder(hub, surface, '/example')
            hub.background.call_args.args[1](dict(path='/example', title='example', entries=[]))
            monitor = file.return_value.monitor_directory.return_value
            changed = monitor.connect.call_args.args[1]
            changed(monitor)
            Hub.search_folder(hub, surface, 'notes')
            timer.call_args.args[1]()
            changed(monitor)
            timer.call_args.args[1]()
            hub.load_folder.assert_not_called()
            hub.background.call_args.args[1](dict(path='/example', title='notes', search='notes', entries=[]))
            changed(monitor)
            timer.call_args.args[1]()
            hub.load_folder.assert_not_called()
            Hub.load_folder(hub, surface, '/other')
            hub.background.call_args.args[1](dict(path='/other', title='other', entries=[]))
            monitor.connect.call_args.args[1](monitor)
            timer.call_args.args[1]()
            hub.load_folder.assert_called_once_with(surface, '/other', False)

    def test_recursive_search_casefolds_names(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory)/'Straße.txt').touch()
            with patch.object(explorer, 'cloud_places', return_value=[]):
                result = explorer.search(directory, 'strasse')
            self.assertEqual([e['name'] for e in result['entries']], ['Straße.txt'])

    def test_delayed_commands_reject_missing_selection_as_a_unit(self):
        from types import SimpleNamespace
        from app import Hub
        surface = SimpleNamespace(file_state={'entries':[{'path':'/example/visible'}]})
        for action in ('file-copy','file-cut','file-trash','file-copy-path','file-rename','file-rename-drive'):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, 'file list changed'):
                Hub.file_action(None, surface, dict(action=action, path='/example/gone',
                    paths=['/example/visible','/example/gone']))

    def test_search_matches_wildcards_in_subfolders(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name in ('top.mrimgx','a/b/deep.MRIMGX','a/notes.txt','.hidden/secret.mrimgx','[1].txt'):
                (root/name).parent.mkdir(parents=True,exist_ok=True);(root/name).write_text('x')
            (root/'a/loop').symlink_to(root)
            with patch.object(explorer,'cloud_places',return_value=[]):
                found=lambda q,**k:sorted(e['name'] for e in explorer.search(directory,q,**k)['entries'])
                self.assertEqual(found('*.mrimgx'),['deep.MRIMGX','top.mrimgx'])
                self.assertEqual(found('*.mrimgx',hidden=True),['deep.MRIMGX','secret.mrimgx','top.mrimgx'])
                self.assertEqual(found('note'),['notes.txt'])
                self.assertEqual(found('?op*'),['top.mrimgx'])
                self.assertEqual(found('[1]*'),['[1].txt'])
                result=explorer.search(directory,'deep')
                self.assertEqual(result['entries'][0]['within'],str(root/'a/b'))
                self.assertEqual(result['search'],'deep');self.assertFalse(result['limited'])
                self.assertTrue(explorer.search(directory,'*',limit=2)['limited'])
                self.assertIsNone(explorer.search(directory,'x',cancelled=lambda:True))
                with self.assertRaises(ValueError):explorer.search(directory,'  ')

    def test_drive_monitor_is_created_on_the_main_loop(self):
        # GIO updates a VolumeMonitor only on the thread that created it. Explorer lists
        # drives in worker threads, so the app must create the monitor first, on the main
        # loop, or drives plugged in later never appear in This PC.
        source=(Path(__file__).parent/'app.py').read_text()
        init=source.index('self.workers = ThreadPoolExecutor')
        self.assertIn('Gio.VolumeMonitor.get()',source[init:init+400])

if __name__=='__main__':unittest.main()
