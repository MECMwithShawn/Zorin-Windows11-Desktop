import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup


class DownloadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data = b'tool'
        lock = {'tool': {'url': 'https://example.invalid/tool', 'sha256': hashlib.sha256(data).hexdigest()}}
        for name, value in (('CACHE', Path(folder.name)), ('LOCK', lock)):
            patcher = patch.object(setup, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fetch(self, *results):
        with patch.object(setup.urllib.request, 'urlopen', side_effect=results) as opened, patch('builtins.print'):
            try:
                return setup.download('tool').read_bytes(), opened.call_count
            except RuntimeError as error:
                return str(error), opened.call_count

    def test_a_stalled_connection_is_retried(self):
        self.assertEqual(self.fetch(TimeoutError('timed out'), io.BytesIO(b'tool')), (b'tool', 2))

    def test_it_gives_up_with_a_clear_message(self):
        message, calls = self.fetch(*[TimeoutError('timed out')]*3)
        self.assertIn('Check the connection', message)
        self.assertEqual(calls, 3)

    def test_a_wrong_file_is_rejected(self):
        self.assertIn('Checksum mismatch', self.fetch(io.BytesIO(b'other'))[0])
        self.assertEqual(list(setup.CACHE.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
