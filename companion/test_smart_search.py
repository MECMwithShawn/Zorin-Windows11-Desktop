from datetime import datetime
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile
import file_index
import smart_search
from start_preferences import Preferences

NOW = datetime(2026, 12, 23, 15, 0)  # A Wednesday.


class ParseTests(unittest.TestCase):
    def parse(self, query):
        value = smart_search.parse(query, NOW)
        return value['terms'], value['exts'], value['category']

    def test_words_types_and_kinds(self):
        for query in ('resume + pdf', 'resume pdf', 'resume+pdf', 'pdf resume', 'resume .pdf', 'resume *.pdf', 'resume type:pdf',
                      'find my resume in pdf', 'Résumé PDF'):
            with self.subTest(query):
                self.assertEqual(self.parse(query), (['resume'], ['pdf'], None))
        self.assertEqual(self.parse('budget excel'), (['budget'], 'xls xlsx xlsm ods csv'.split(), None))
        self.assertEqual(self.parse('beach photos'), (['beach'], [], 'image'))
        self.assertEqual(self.parse('.dwg'), ([], ['dwg'], None))
        # A lone type word, or an everyday word, is something to look for.
        self.assertEqual(self.parse('pdf'), (['pdf'], [], None))
        self.assertEqual(self.parse('front door key'), (['front', 'door', 'key'], [], None))
        self.assertEqual(self.parse('the'), (['the'], [], None))
        self.assertEqual(self.parse(''), ([], [], None))

    def test_dates(self):
        day = lambda *a: datetime(*a).timestamp()
        for query, since, until in (('notes today', day(2026,12,23), None), ('notes yesterday', day(2026,12,22), day(2026,12,23)),
                ('photos last week', day(2026,12,14), day(2026,12,21)), ('photos from last month', day(2026,11,1), day(2026,12,1)),
                ('taxes last year', day(2025,1,1), day(2026,1,1)), ('taxes this year', day(2026,1,1), None)):
            with self.subTest(query):
                value = smart_search.parse(query, NOW)
                self.assertEqual((value['since'], value['until']), (since, until))
        self.assertIsNone(smart_search.parse('today', NOW)['since'])


class IndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root, self.path = Path(temp.name)/'home', Path(temp.name)/'cache/index.db'
        self.root.mkdir()
        self.preferences = Preferences(Path(temp.name)/'preferences.json', [str(self.root)])
        self.preferences.state['wholeHome'] = False

    def add(self, name, content='x'):
        path = self.root/name;path.parent.mkdir(parents=True, exist_ok=True);path.write_text(content);return path

    def update(self, **options):
        return file_index.update(self.preferences, self.path, blocked=options.pop('blocked', []), **options)

    def read(self):
        db = file_index.writer(self.path);file_index.read_documents(db, threading.Event(), lambda _: True);db.close()

    def find(self, query, **options):
        return smart_search.search(query, threading.Event(), index=self.path, **options)

    def names(self, query, **options):
        return [r['name'] for r in self.find(query, **options)['results']]

    def test_private_and_excluded_items_are_never_recorded(self):
        self.add('plan.txt');self.add('.hidden/plan b.txt');self.add('node_modules/plan c.txt');private = self.add('Private/plan d.txt').parent
        (self.root/'plan link').symlink_to(private);os.mkfifo(self.root/'plan pipe')
        self.preferences.state['exclusions'] = [str(private)]
        self.update()
        self.assertEqual(self.names('plan'), ['plan.txt'])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.preferences.state['exclusions'] = []
        self.update(full=True);self.assertEqual(len(self.names('plan')), 2)
        # A new exclusion applies at once, and then leaves the index.
        self.assertEqual(self.names('plan', exclusions=[str(private)]), ['plan.txt'])
        self.preferences.state['exclusions'] = [str(private)];self.update()
        self.assertEqual(self.names('plan'), ['plan.txt'])

    def test_updates_follow_new_changed_moved_and_deleted_files(self):
        old = self.add('Trips/Rome plan.txt');self.update()
        self.assertEqual(self.update(), 0)
        old.rename(self.root/'Trips/Paris plan.txt');self.add('Trips/2026/Oslo plan.txt');self.update()
        self.assertNotIn('Rome plan.txt', self.names('plan'))
        self.assertEqual(set(self.names('plan')), {'Paris plan.txt', 'Oslo plan.txt'})
        (self.root/'Trips').rename(self.root/'Journeys');self.update()
        self.assertTrue(all('/Journeys' in r['path'] for r in self.find('plan')['results']))
        import shutil;shutil.rmtree(self.root/'Journeys')
        self.assertEqual(self.names('plan'), [])  # Even before the next update.
        self.update()
        db = file_index.connect(self.path, readonly=True)
        self.assertEqual([db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('files', 'dirs')], [0, 1]);db.close()

    def test_interrupted_first_run_resumes(self):
        for i in range(6):self.add(f'a/b{i}/c/file{i}.txt')
        stopped = threading.Event();scan = file_index.Indexer.scan;count = []
        def limited(indexer, *args):
            count.append(1)
            if len(count) == 3:stopped.set()
            return scan(indexer, *args)
        with patch.object(file_index.Indexer, 'scan', limited):self.update(stopped=stopped)
        self.assertFalse(self.find('file')['ready'])
        self.update();self.assertEqual(len(self.names('file')), 6);self.assertTrue(self.find('file')['ready'])

    def test_types_dates_sorting_and_fallbacks(self):
        self.add('Alex Resume.pdf');self.add('Alex Resume.docx');self.add('convert pdf.py');old = self.add('resume old.txt', 'long text')
        os.utime(old, (1e9, 1e9));self.update()
        self.assertEqual(self.names('resume + pdf'), ['Alex Resume.pdf'])
        self.assertEqual(self.names('resume', ext='docx'), ['Alex Resume.docx'])
        self.assertEqual(set(self.names('resume', category='document', modified='week')), {'Alex Resume.pdf', 'Alex Resume.docx'})
        self.assertEqual(self.names('resume', sort='newest')[-1], 'resume old.txt')
        self.assertEqual(self.names('resume', sort='largest')[0], 'resume old.txt')
        self.assertEqual(self.names('convert pdf'), ['convert pdf.py'])  # No such PDF: use the words themselves.
        self.assertEqual(set(self.names('cv')), set(self.names('resume')))
        self.assertEqual(self.find('resmue')['corrected'], 'resume')
        self.assertEqual(self.names('resmue', exact=True), [])
        partial = self.find('resume zebra');self.assertTrue(partial['partial'] and partial['results'])
        for bad in (dict(category='x'), dict(modified='x'), dict(sort='x'), dict(ext="a' OR 1")):
            with self.assertRaises(ValueError):self.find('resume', **bad)
        for odd in ('"', "'; DROP TABLE files", '%', '***', 'a"b OR c', '(', 'c++', '🎉', 'é'):self.find(odd)

    def test_own_files_rank_above_projects_and_folders_count(self):
        self.add('site/package.json', '{}')
        for i in range(5):self.add(f'site/src/report{i}.js')
        self.add('Report March.docx');self.add('Zebra/scan1.txt');self.update()
        self.assertEqual(self.names('report')[0], 'Report March.docx')
        self.assertEqual(set(self.names('zebra')), {'Zebra', 'scan1.txt'});self.assertEqual(self.names('scan zebra'), ['scan1.txt'])

    def test_words_inside_documents(self):
        self.add('scan.txt', 'Invoices from Orchid Supplies')
        with zipfile.ZipFile(self.root/'letter.docx', 'w') as archive:
            archive.writestr('word/document.xml', '<w:t>Dear landlord &amp; friends</w:t>');archive.writestr('other.xml', 'secretword')
        (self.root/'broken.docx').write_text('not a zip');self.update();self.read()
        result = self.find('orchid invoice')['results'];self.assertEqual([r['name'] for r in result], ['scan.txt']);self.assertTrue(result[0]['inside'])
        self.assertEqual(self.names('landlord letter'), ['letter.docx']);self.assertEqual(self.names('secretword'), [])
        self.add('scan.txt', 'Nothing here now at all');self.update(full=True);self.read();self.assertEqual(self.names('orchid'), [])
        db = file_index.writer(self.path);file_index.forget_documents(db);db.close();self.assertEqual(self.names('landlord'), [])

    def test_cloud_folder_is_separate_and_never_touched_while_searching(self):
        cloud = self.add('Cloud/photo plan.txt').parent;self.add('plan.txt')
        self.update(blocked=[cloud]);self.assertEqual(self.names('plan'), ['plan.txt'])
        self.update(cloud=cloud, blocked=[cloud]);self.update(blocked=[cloud])
        with patch.object(smart_search, 'unsafe_mounts', return_value=[cloud]):
            rows = {r['name']: r for r in self.find('plan')['results']}
        self.assertEqual(set(rows), {'plan.txt', 'photo plan.txt'});self.assertTrue(rows['photo plan.txt']['online'])

    def test_damaged_index_is_rebuilt_and_missing_index_is_reported(self):
        with self.assertRaises((sqlite3.Error, OSError)):self.find('plan')
        self.add('plan.txt');self.path.parent.mkdir(exist_ok=True);self.path.write_bytes(b'broken' * 5000)
        self.update();self.assertEqual(self.names('plan'), ['plan.txt'])

    def test_existing_folder_choices_are_kept(self):
        import json
        file = self.root/'p.json';file.write_text(json.dumps(dict(roots=['/a'], exclusions=[], recentDocuments=True)))
        self.assertFalse(Preferences(file, ['/b']).snapshot()['wholeHome'])
        file.write_text(json.dumps(dict(roots=['/b'], exclusions=[], recentDocuments=True)))
        chosen = Preferences(file, ['/b']);self.assertTrue(chosen.snapshot()['wholeHome'])
        self.assertEqual(chosen.search_roots(), ['/b', str(Path.home())])


if __name__ == '__main__':unittest.main()
