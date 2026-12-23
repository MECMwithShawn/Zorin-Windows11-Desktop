import json
from datetime import date, datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'companion'))
import ax_health as h


class PerformanceTests(unittest.TestCase):
    def test_device_model_fallback_and_whitespace(self):
        with tempfile.TemporaryDirectory() as temp:
            model = Path(temp) / 'product_name'
            self.assertEqual(h.device_name(model), 'This PC')
            model.write_text('System Product Name\n')
            self.assertEqual(h.device_name(model), 'This PC')
            model.write_text('  Laptop  15\nPro\n')
            self.assertEqual(h.device_name(model), 'Laptop 15 Pro')

    def test_overview_timestamps_retain_sync_warnings_and_older_dates(self):
        stamp = datetime(2024, 2, 29, 16, 5)
        self.assertTrue(h.friendly_time(stamp, stamp.date()).startswith('today at 4:05'))
        self.assertIn('2024', h.friendly_time(stamp, date(2025, 2, 28)))
        self.assertTrue(h.restore_label('Latest snapshot · 2024-02-29 16:05 · OneDrive paused')
                        .endswith(' · OneDrive paused'))
        for message in ('Latest snapshot · unavailable', 'Latest snapshot is incomplete · check Recovery'):
            self.assertEqual(h.restore_label(message), message)

    def test_overview_clock_follows_the_language(self):
        import explorer
        for clock, hour, expected in (('%I:%M %p', 16, 'today at 4:05 PM'), ('%I:%M %p', 0, 'today at 12:05 AM'),
                                      ('%H:%M', 16, 'today at 16:05'), ('%H:%M', 0, 'today at 00:05')):
            stamp = datetime(2024, 2, 29, hour, 5)
            with patch.object(explorer, 'clock_format', return_value=clock):
                self.assertEqual(h.friendly_time(stamp, stamp.date()), expected)

    def test_processor_and_memory(self):
        first = h.cpu_ticks('cpu 1 2 3 4 5 6 7 8 9 10\ncpu1 1 2 3 4')
        self.assertEqual(first, (36, 9))
        self.assertEqual(h.utilization(first, (136, 29)), 80)
        self.assertIsNone(h.utilization(first, first))
        self.assertIsNone(h.utilization(first, (40, 31)))
        self.assertIsNone(h.cpu_ticks('cpu nan'))
        self.assertEqual(h.memory('MemTotal: 2097152 kB\nMemAvailable: 1048576 kB'), (50, '1.0 GiB free'))
        self.assertEqual(h.memory('MemTotal: 40'), (None, h.MISSING))

    def test_latest_snapshot_without_reading_the_archive(self):
        with tempfile.TemporaryDirectory() as temp, patch('ax_recovery_model.snapshots') as snapshots:
            folder = Path(temp) / '2026-12-19_09-27-00_abc01234'
            folder.mkdir()
            snapshots.return_value = [folder]
            self.assertIn('incomplete', h.latest_snapshot())
            for name in ('SHA256SUMS', 'manifest.json', 'desktop-snapshot.tar.gz', 'RESTORE-README.txt'):
                (folder / name).touch()
            self.assertIn('2026-12-19 09:27', h.latest_snapshot())
            snapshots.side_effect = OSError()
            self.assertIn('unavailable', h.latest_snapshot())

    def test_thermal_peak_and_fans_skip_faults(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            chip = root / 'hwmon1'
            chip.mkdir()
            for name, value in [('name', 'k10temp'), ('temp1_input', '71000'), ('temp2_input', '62500'),
                                ('temp3_input', 'not measured'), ('fan1_input', '750'), ('fan2_input', '99999')]:
                (chip / name).write_text(value)
            self.assertEqual(h.sensors(root), ('CPU 71 °C', '750 RPM'))

    @patch.object(h, '_query', return_value='46, 58')
    def test_discrete_card_asleep_not_polled(self, query):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            card = root / 'card1/device'
            (card / 'power').mkdir(parents=True)
            (card / 'vendor').write_text('0x10de')
            status = card / 'power/runtime_status'
            status.write_text('suspended')
            self.assertEqual(h.gpu(root), (None, h.MISSING))
            query.assert_not_called()
            status.write_text('active')
            self.assertEqual(h.gpu(root), (46, 'NVIDIA · 58 °C'))
            (card / 'vendor').write_text('0x1002')
            (card / 'gpu_busy_percent').write_text('52')
            self.assertEqual(h.gpu(root), (52, 'card1'))

    @patch.object(h, '_query', return_value='')
    def test_dashboard_optional_sources(self, query):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / '.config/zorin11-hub'
            config.mkdir(parents=True)
            (config / 'update-status.json').write_text('[')
            (config / 'firmware-status.json').write_text(json.dumps(dict(checked=1, devices=[dict(update='v2')])))
            data = h.dashboard(root)
            self.assertIn('available: 1', data['firmware'])
            self.assertEqual(data['boot'], h.MISSING)
            self.assertIn('No APT', data['packages'])
            self.assertEqual(data['last_check'], 'No recent package check')
            self.assertIn('No sync', data['drives'])

    @patch.object(h, '_query', return_value='ActiveState=active\nLoadState=loaded\n\nLoadState=not-found\nActiveState=inactive')
    def test_service_status_and_security_warning(self, query):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / '.config/zorin11-hub'
            config.mkdir(parents=True)
            (config / 'update-status.json').write_text(json.dumps(dict(checked=h.time.time(), count=2, security=1)))
            data = h.dashboard(root)
            self.assertEqual(data['drives'], 'OneDrive · active')
            self.assertTrue(data['last_check'].startswith('APT checked '))
            self.assertIn((False, 'Review pending security updates', 'updates'), data['checks'])


class ReliabilityTests(unittest.TestCase):
    def test_categories(self):
        for tag, snippet in [('Extension', 'JS ERROR: Extension shell'), ('Application crash', 'pid 42 dumped core'),
                             ('Sleep or resume', 'resume failed'), ('Driver or firmware', 'NVRM: GPU'),
                             ('Unexpected shutdown', 'previous unclean shutdown'),
                             ('Resource pressure', 'Out of memory'), ('Update', 'apt-daily.service')]:
            self.assertEqual(h.category('kernel', snippet), tag)

    def test_package_detail_and_corrupt_records(self):
        log = 'Start-Date: 2026-10-20  11:23:35\nUpgrade: linux-firmware (1,2)\nError: incomplete\n'
        records = list(h.update_events([False, {}, {'state': 'failed', 'time': []}], log))
        self.assertEqual(len(records), 1)
        stamp, tag, _, message, error = records[0]
        self.assertEqual(stamp, '2026-10-20 11:23:35')
        self.assertEqual(tag, 'Driver or firmware')
        self.assertIn('incomplete', message)
        self.assertTrue(error)

    def test_shell_crashes_are_separate_from_nested_sessions_and_deduplicated(self):
        day = date(2026, 12, 18)
        stamp = datetime(2026, 12, 17, 20, 10).timestamp()
        base = dict(__REALTIME_TIMESTAMP=int(stamp*1000000), PRIORITY='2',
                    COREDUMP_PID='112', COREDUMP_SIGNAL='11', SYSLOG_IDENTIFIER='systemd-coredump')
        session = json.dumps(dict(base, __CURSOR='one', COREDUMP_USER_UNIT='org.gnome.Shell@wayland.service',
                                  MESSAGE='private title\nStack trace of thread 112:\n#0 fn\n#1 libatk-bridge-2.0')).encode()
        nested = json.dumps(dict(base, __CURSOR='two', COREDUMP_USER_UNIT='app-test.scope',
                                 MESSAGE='libatk-bridge-2.0\nStack trace of thread 112:\n#0 libshell-14.so')).encode()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(h.event_logs, 'capture', side_effect=[
                    (session+b'\n'+nested, ''), (b'', ''), (session, '')]) as capture:
                _, events, note = h.timeline(day, Path(tmp)/'history', Path(tmp)/'apt')
            argv = capture.call_args_list[0].args[0]
            self.assertIn('COREDUMP_EXE=/usr/bin/gnome-shell', argv)
            self.assertIn(f'COREDUMP_UID={h.os.getuid()}', argv)
            self.assertEqual(len(events), 2)
            labels = {entry[1]:entry[3] for entry in events}
            self.assertIn('Accessibility bridge', labels['Desktop session crash'])
            self.assertIn('shell library', labels['Desktop shell process'])
            self.assertNotIn('private title', str(events))

    def test_long_package_history_keeps_the_newest_entries(self):
        entry = 'Start-Date: {}  10:00:00\nInstall: {}:amd64 (1.0)\nEnd-Date: {}  10:00:05\n\n'
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'apt'
            log.write_text(entry.format('2024-01-01', 'first', '2024-01-01')
                           + entry.format('2024-01-01', 'x'*200, '2024-01-01') * 5000
                           + entry.format('2024-02-29', 'newest', '2024-02-29'))
            self.assertGreater(log.stat().st_size, 1024 * 1024)
            with patch.object(h.event_logs, 'capture', return_value=(b'', '')):
                _, events, _ = h.timeline(date(2024, 2, 29), Path(tmp)/'history', log)
            self.assertTrue(any('newest' in str(event) for event in events), events[:3])
            self.assertEqual(h._read_end(Path(tmp)/'missing', 10), '')
            self.assertEqual(h._read_end(log, 1024 * 1024).split('\n')[-1], 'End-Date: 2024-02-29  10:00:05')

    def test_timeline_seven_day_scope_sorted_with_partial_journal(self):
        day = date(2026, 12, 18)
        timestamp = datetime(2026, 12, 14, 8, 0).timestamp()
        raw = json.dumps({'__REALTIME_TIMESTAMP': int(timestamp * 1000000), 'PRIORITY': '2',
                          'MESSAGE': 'segfault', 'SYSLOG_IDENTIFIER': 'test'}).encode()
        with tempfile.TemporaryDirectory() as folder:
            history, apt = Path(folder)/'history', Path(folder)/'apt'
            history.write_text(json.dumps([dict(time=timestamp + 1, state='completed', message='Done')]))
            apt.write_text('Start-Date: 2026-12-11  11:23:35\nInstall: editor\n')
            with patch.object(h.event_logs, 'capture', side_effect=[(b'', ''), (raw, ''), RuntimeError('Unavailable')]) as query:
                today, events, note = h.timeline(day, history, apt)
                self.assertIn('--since=2026-12-12', query.call_args.args[0])
                self.assertEqual(today, day)
                self.assertEqual([e[1] for e in events], ['Update', 'Application crash'])
                self.assertEqual([e[-1] for e in events], [False, True])
                self.assertIn('Application journal unavailable', note)
