import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'companion'))
import taskbar_size


class Taskbar:
    def __init__(self, sizes):
        self.values = {'panel-sizes': sizes, 'panel-size': 48}

    get_string = get_int = lambda self, key: self.values[key]
    set_string = set_int = lambda self, key, value: self.values.__setitem__(key, value)


class TaskbarSizeTests(unittest.TestCase):
    def test_every_known_display_gets_the_same_size(self):
        taskbar = Taskbar('{"laptop": 48, "desk": 56}')
        with patch.object(taskbar_size, 'size_app_icons') as tray:
            taskbar_size.save(40, taskbar)
        tray.assert_called_once_with(20)
        self.assertEqual(json.loads(taskbar.values['panel-sizes']), {'laptop': 56, 'desk': 56})
        self.assertEqual(taskbar.values['panel-size'], 56)
        self.assertEqual(taskbar_size.current(taskbar), 40)

    def test_unset_or_damaged_sizes_use_the_shared_value(self):
        for sizes in ('', '{}', '[]', 'broken'):
            self.assertEqual(taskbar_size.current(Taskbar(sizes)), 32)

    def test_other_values_are_rejected(self):
        for value in (0, 33, '40', True, None):
            with self.assertRaises(ValueError):
                taskbar_size.save(value, Taskbar('{}'))


if __name__ == '__main__':
    unittest.main()
