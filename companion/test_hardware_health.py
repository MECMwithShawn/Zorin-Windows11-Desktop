"""No test touches the host CPU limits, prompts for a password or writes real events."""
from pathlib import Path
import json
import tempfile
import time
import unittest
from unittest.mock import patch

import hardware_admin as admin
import hardware_health as hw
import hardware_settings as ui


class Hardware(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.saved = self.root/'choice'
        for key,value in [('status','active'),('max_perf_pct','100'),('no_turbo','0')]:
            (self.root/key).write_text(value)

    def test_limits_and_restore(self):
        for mode,limits in [('cool',(1,100)), ('balanced',(0,70)), ('performance',(0,100)), ('cool',(1,100))]:
            admin.apply(mode,self.root,self.saved)
            self.assertEqual(admin.limits(self.root),limits)
            self.assertEqual(self.saved.read_text().strip(),mode)
        with self.assertRaises(ValueError):
            admin.apply('../../other',self.root,self.saved)
        with patch.object(admin,'atomic',side_effect=OSError),self.assertRaises(OSError):
            admin.apply('balanced',self.root,self.saved)
        self.assertEqual(admin.limits(self.root),(1,100))
        self.assertEqual(self.saved.read_text().strip(),'cool')

    def test_rejects_unsupported_and_unauthorized(self):
        (self.root/'status').write_text('passive')
        with self.assertRaises(ValueError):
            admin.apply('cool',self.root,self.saved)
        with patch.object(ui,'power',return_value=dict(installed=True,mode='cool',saved='cool')), \
                patch.object(ui.subprocess,'run') as run:
            for invalid in (None,{},'--install','--boot','../admin'):
                with self.assertRaises(ValueError):
                    ui.select(invalid)
            run.assert_not_called()
            run.return_value.returncode=126
            with self.assertRaises(RuntimeError):
                ui.select('balanced')
            run.return_value.returncode=0
            with self.assertRaises(RuntimeError):
                ui.select('performance')
            self.assertEqual(ui.select('cool')['mode'],'cool')

    def test_filtered_journal(self):
        for line in ('Enabled event mce:mce_record','mce:mce_record event enabled',
                     'rasdaemon: Recording mce_record events','EDAC MC: Ver: 3.0.0',
                     'Family 6 Model b7 CPU: only decoding architectural errors'):
            self.assertIsNone(hw.classify(line))
        for category,line in [('CPU machine check','mce: [Hardware Error]: CPU 0: Machine Check: 0 Bank 4'),
                              ('CPU machine check','bank=4, status= ace, mcgstatus= 0'),
                              ('Memory','EDAC MC0: 1 CE on controller'),
                              ('GPU','NVRM: Xid (PCI:0000:02:00): 79'),
                              ('Kernel stability','watchdog: BUG: soft lockup'),
                              ('NVMe','nvme0: I/O 4 timeout, reset controller')]:
            self.assertEqual(hw.classify(line),category)

    def test_history_incidents_and_export(self):
        db=hw.database(self.root)
        self.addCleanup(db.close)
        path=self.root/'health.sqlite'
        now=int(time.time())
        sample=dict(temp=67, profile='cool', cores={'0':58}, busy=5, watts=18, fans={'CPU':0},
                    throttle={'0':120}, threads={'0':['0',5,1400]}, disks={}, battery={}, gpu={},
                    package_ms=320, boot='test', smart={})
        with db:
            for t in (now-91*hw.DAY,now-hw.DAY*2,now):
                hw.save(db,t,sample)
            hw.prune(db,now)
        self.assertEqual(db.execute('select count(*) from samples').fetchone()[0],2)
        for _ in range(2):
            hw.record(db,'cursor',now-300,'GPU','=test')
        self.assertEqual(len(ui.incidents(0,100,path)),1)
        summary=ui.snapshot(path)
        self.assertTrue(summary['running'])
        self.assertEqual(summary['latest'],sample)
        self.assertEqual(summary['profiles'],[('cool',1,67,67,58)])
        with patch.object(ui,'support',side_effect=AssertionError):
            target=ui.export(path,self.root)
            # The desktop's own Documents folder, which can have another name or place.
            from gi.repository import GLib
            with patch.object(GLib,'get_user_special_dir',return_value=str(self.root/'Dokumente')):
                self.assertEqual(ui.export(path).parent,self.root/'Dokumente')
        self.assertEqual(len((target/'samples.csv').read_text().splitlines()),2)
        self.assertIn("'=test",(target/'incidents.csv').read_text())
        self.assertTrue((target/'Hardware.pdf').read_bytes().startswith(b'%PDF'))
        self.assertEqual(target.stat().st_mode & 0o077,0)

    def test_coverage_requires_private_file(self):
        file=self.root/'support.json'
        file.write_text(json.dumps(dict(plan='Support',start='2020-01-01',end='2099-01-01',other='ignored')))
        file.chmod(0o644)
        self.assertEqual(ui.support(file),{})
        file.chmod(0o600)
        self.assertEqual(ui.support(file)['status'],'Active')
        self.assertNotIn('other',ui.support(file))
        file.write_text('invalid')
        self.assertEqual(ui.support(file),{})

    def test_counters_and_sensors(self):
        self.assertEqual(hw.utilization((40,10),(140,40)),70)
        self.assertIsNone(hw.utilization((40,10),(40,10)))
        chip=self.root/'hwmon5'
        chip.mkdir()
        for name,value in [('name','coretemp'),('temp1_label','Package id 0'),('temp1_input','74000'),
                           ('temp2_label','Core 0'),('temp2_input','69000'),('fan1_input','0'),('fan2_input','0')]:
            (chip/name).write_text(value)
        with patch.object(hw,'HWMON',self.root):
            self.assertEqual(hw.sensors(),(74,{'0':69},{},{'Fan 1':0,'Fan 2':0}))

    def test_hardware_timeline_merges_duplicate_journal_row(self):
        import ax_health
        from datetime import date, datetime
        now=int(time.time())
        message='mce: [Hardware Error]: CPU 0: Machine Check: 0 Bank 4'
        row=dict(id='x', source='kernel', time=datetime.fromtimestamp(now).isoformat(' '),message=message)
        with patch.object(ui,'incidents',return_value=[(now,'CPU machine check',message)]), \
             patch.object(ax_health,'shell_crashes',return_value=({},False)), \
             patch.object(ax_health.event_logs,'capture',return_value=(b'',False)), \
             patch.object(ax_health.event_logs,'parse',return_value=([row],0)):
            _,events,_=ax_health.timeline(date.today(),self.root/'nohistory',self.root/'noapt')
        self.assertEqual(len(events),1)
        self.assertEqual(events[0][1],'Hardware')

    @patch('hardware_health.shutil.which',return_value='/usr/bin/notify-send')
    @patch('hardware_health.subprocess.run')
    def test_alert_first_and_third_only(self,run,_):
        db=hw.database(self.root)
        self.addCleanup(db.close)
        for i in (1,1,2,3,4):
            hw.record(db,str(i),int(time.time()),'Memory','EDAC example')
        self.assertEqual(run.call_count,2)
        self.assertNotIn('EDAC example',str(run.call_args_list))
