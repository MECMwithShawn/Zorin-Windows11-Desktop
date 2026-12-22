"""Offline PowerToys tests. Live user shortcuts must never be changed."""
from pathlib import Path
import os
import sys
import subprocess
import unittest
from unittest.mock import Mock, patch

COMPANION = Path(__file__).resolve().parents[1] / 'companion'
sys.path.insert(0, str(COMPANION))
import ax_tools as tools
from ax_tools_clipboard import History
import ax_tools_keys as keys


class UtilityTests(unittest.TestCase):
    def test_recording_never_on_by_default(self):
        state = History()
        state.add('private', 0)
        self.assertFalse(state.items)
        state.enabled = True
        state.add('x'*4097, 0)
        self.assertFalse(state.items)
        state.add('kept', 0)
        self.assertIn('kept', state.items)
        state.clear()
        state.add('late callback', 0)
        self.assertFalse(state.items)

    def test_clipboard_owner_change_and_marked_secrets(self):
        read = tools.ax_tools_clipboard.read_change
        clip, atom, refresh = Mock(), Mock(), Mock()
        state = History()
        read(clip, None, state, refresh)
        clip.request_targets.assert_not_called()
        state.enabled = True
        # Gtk.ClipboardTargetsReceivedFunc includes an explicit array length.
        clip.request_targets.side_effect = lambda cb, extra: cb(clip, [atom], 1, extra)
        atom.name.return_value = 'x-kde-passwordManagerHint'
        read(clip, None, state, refresh)
        clip.request_text.assert_not_called()
        atom.name.return_value = 'UTF8_STRING'
        read(clip, None, state, refresh)
        callback, token = clip.request_text.call_args.args
        callback(clip, 'visible', token)
        self.assertIn('visible', state.items)
        refresh.assert_called_once()
        state.clear()
        callback(clip, 'too late', token)
        self.assertFalse(state.items)

    def test_expiry_and_pin(self):
        state = History()
        state.enabled = True
        with patch('ax_tools_clipboard.time.monotonic', return_value=0):
            state.add('one', 0)
            state.add('two', 0)
            state.pin('one')
        with patch('ax_tools_clipboard.time.monotonic', return_value=900):
            state.prune()
            self.assertEqual(list(state.items), ['one'])
            state.pin('one')
            self.assertFalse(state.items)

    def test_capacity_and_deduplication(self):
        state = History(limit=2)
        state.enabled = True
        for text in ['one', 'two', 'one']:
            state.add(text, 0)
        self.assertEqual(list(state.items), ['two', 'one'])
        state.pin('two')
        state.add('three', 0)
        state.pin('three')
        state.add('four', 0)
        self.assertEqual(list(state.items), ['two', 'three'])

    def test_shortcut_aliases(self):
        self.assertEqual(keys.normalize('Win+Shift+P'), keys.normalize('<shift><super>p'))
        self.assertEqual(keys.normalize('<Primary><Alt>P'), keys.normalize('Ctrl+Alt+P'))
        for text in ['x', 'Shift+f', 'Win+unknown', 'Win+Alt', '<Super>Control_L', 'Win+Z; echo']:
            self.assertEqual('', keys.normalize(text))

    def test_private_shortcut_lifecycle(self):
        # A child process forces the memory backend before any GTK initialization.
        script = """
import ax_tools_keys as k
m = k.settings(k.BASE)
external = '/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/test/'
m.set_strv(k.LIST, [external])
other = k.settings(k.CUSTOM, external)
other.set_string('binding','<Shift><Super>r')
for combo in ['Win+V','Win+Space','Win+Shift+F','Win+Shift+R','Ctrl+Alt+t']:
    try: k.assign('palette',combo,'')
    except ValueError as exc: assert 'Already assigned' in str(exc), str(exc)
    else: raise AssertionError(combo)
key = k.assign('palette','Win+Alt+P','')
assert k.current('palette') == key
assert m.get_strv(k.LIST) == [external,k.path_for('palette')]
try: k.assign('palette','Win+Alt+Y','')
except ValueError: pass
else: raise AssertionError('stale editor changed binding')
assert k.assign('palette','',key) == ''
assert m.get_strv(k.LIST) == [external]
assert other.get_string('binding')=='<Shift><Super>r'
mine = k.settings(k.CUSTOM,k.path_for('pointer'))
mine.set_string('command','mine')
try: k.assign('pointer','Win+Alt+P','')
except ValueError: pass
else: raise AssertionError('overwrote custom command')
assert mine.get_string('command')=='mine'
"""
        subprocess.run([sys.executable, '-B', '-c', script], check=True, cwd=COMPANION,
                       env=dict(os.environ, GSETTINGS_BACKEND='memory'), timeout=12)

    def test_color(self):
        self.assertEqual(tools.color_hex([1, 0.5, 0]), '#FF8000')
        for value in [(), (1, 2, 3), (1, float('nan'), 0)]:
            with self.assertRaises(ValueError):
                tools.color_hex(value)

    def test_drag_rectangle(self):
        self.assertEqual(tools.rect(90, 92, 20, 10), (20, 10, 70, 82))

    def test_palette(self):
        choices = [('Privacy settings', None), ('Color picker', None)]
        self.assertEqual(tools.filtered(choices, 'pick COL'), choices[1:])
        self.assertFalse(tools.filtered(choices, '; echo no'))

    def test_capture_is_user_initiated(self):
        for command, option in [('ocr', '--capture'), ('record', '--record')]:
            with patch.object(sys, 'argv', ['tools', command]), patch.object(subprocess, 'Popen') as run:
                self.assertEqual(0, tools.main())
                run.assert_called_once_with([str(Path.home()/'.local/bin/zorin11-snipping-tool'), option])


if __name__ == '__main__':
    unittest.main()
