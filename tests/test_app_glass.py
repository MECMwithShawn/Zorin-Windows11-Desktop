import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'companion'))
import app_glass


class Shell:
    def __init__(self, enabled=(app_glass.UUID,), disabled=()):
        self.values = {'enabled-extensions': list(enabled), 'disabled-extensions': list(disabled)}

    def get_strv(self, key):
        return self.values[key]


class AppGlassTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.home = Path(temp.name); (self.home/'applications').mkdir()
        self.path = self.home/'config/desktop-glass.json'

    def read(self, shell=None):
        return app_glass.read(shell or Shell(), self.path, [self.home])

    def test_hidden_without_a_supported_app_or_the_extension(self):
        self.assertIsNone(self.read())
        (self.home/'applications/com.anthropic.Claude.desktop').touch()
        self.assertEqual(self.read(), {'enabled': True, 'apps': ['Claude']})
        self.assertIsNone(self.read(Shell(enabled=())))
        self.assertIsNone(self.read(Shell(disabled=(app_glass.UUID,))))

    def test_saving_keeps_other_values_and_survives_damage(self):
        (self.home/'applications/chatgpt.desktop').touch()
        self.path.parent.mkdir()
        self.path.write_text('{"enabled": true, "panel": {"a": 1}}')
        app_glass.save(False, self.path)
        self.assertEqual(json.loads(self.path.read_text()), {'enabled': False, 'panel': {'a': 1}})
        self.assertEqual(self.read(), {'enabled': False, 'apps': ['Codex']})
        self.path.write_text('broken')
        self.assertTrue(self.read()['enabled'])
        with self.assertRaises(ValueError):
            app_glass.save('yes', self.path)

    def test_uuid_matches_the_extension(self):
        self.assertEqual(json.loads((ROOT/'gnome-glass-extension/metadata.json').read_text())['uuid'], app_glass.UUID)


if __name__ == '__main__':
    unittest.main()
