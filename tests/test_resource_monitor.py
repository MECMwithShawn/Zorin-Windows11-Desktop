import configparser
import re
import unittest
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import resource_monitor_install as monitor


class ResourceMonitorTests(unittest.TestCase):
    def test_reads_rust_versions(self):
        self.assertEqual(monitor.version('rustc 1.97.1 (abc 2026-08-01)'),(1,97))
        self.assertLess(monitor.version('rustc 1.75.0'),monitor.NEEDED)
        self.assertEqual(monitor.version('not found'),(0,0))

    def test_launcher_pages_exist_in_the_app(self):
        entry=configparser.ConfigParser(interpolation=None);entry.optionxform=str
        entry.read_string(monitor.launcher(Path('/x/app')))
        self.assertEqual(entry['Desktop Entry']['Name'],'Resource Monitor')
        source=(ROOT/'resource-monitor/src/main.rs').read_text()
        pages=set(re.findall(r'\(Page::\w+, "(\w+)"',source))
        for action in entry['Desktop Entry']['Actions'].strip(';').split(';'):
            self.assertIn(action,pages)
            self.assertEqual(entry[f'Desktop Action {action}']['Exec'],f'"/x/app" {action}')

    def test_paths_agree(self):
        units=ROOT/'resource-monitor/packaging'
        socket=(units/f'{monitor.READER}.socket').read_text();service=(units/f'{monitor.READER}@.service').read_text()
        path=re.search(r'SOCKET: &str = "([^"]+)"',(ROOT/'resource-monitor/src/helper.rs').read_text())[1]
        self.assertIn(f'ListenStream={path}\n',socket)
        self.assertIn('SocketMode=0660\n',socket)
        self.assertIn(f'ExecStart={monitor.HELPER}\n',service)

    def test_name_is_plain(self):
        for path in [ROOT/'resource_monitor_install.py',*(ROOT/'resource-monitor').rglob('*')]:
            if path.is_file() and 'target' not in path.parts and path.suffix!='.png':
                self.assertNotIn('axentra',path.read_text().lower(),path)


if __name__=='__main__':unittest.main()
