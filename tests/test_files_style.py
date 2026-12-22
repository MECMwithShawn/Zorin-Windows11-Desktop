import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'companion'))
import files_style


class FilesStyleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'gtk-4.0/gtk.css'

    def test_every_rule_is_limited_to_the_files_window(self):
        body = files_style.RULES.split('*/', 1)[1].rsplit('/*', 1)[0]
        selectors = [s.strip() for rule in body.split('}')[:-1] for s in rule.split('{')[0].split(',')]
        self.assertGreater(len(selectors), 10)
        for selector in selectors:
            self.assertTrue(selector.startswith(files_style.ROOT), selector)
        self.assertNotIn('@define-color', files_style.RULES)

    def test_switching_off_removes_only_our_file(self):
        self.assertTrue(files_style.sync(True, self.path))
        self.assertFalse(files_style.sync(True, self.path), 'no rewrite when nothing changed')
        self.assertTrue(files_style.sync(False, self.path))
        self.assertFalse(self.path.exists())

    def test_personal_rules_survive_both_ways(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('label { color: red; }')
        files_style.sync(True, self.path)
        self.assertTrue(self.path.read_text().startswith('label { color: red; }\n'))
        files_style.sync(False, self.path)
        self.assertEqual(self.path.read_text(), 'label { color: red; }\n')

    def test_linked_dotfiles_are_left_alone(self):
        self.path.parent.mkdir(parents=True)
        target = self.path.with_name('mine.css')
        target.write_text('')
        self.path.symlink_to(target)
        self.assertFalse(files_style.sync(True, self.path))
        self.assertEqual(target.read_text(), '')


if __name__ == '__main__':
    unittest.main()
