import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import Mock, patch
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'companion'))
import ax_displays as ui
import ax_displays_watch as d


def config(docked=True, scale=1.5, port='DP-1', serial='External', position=1536):
    laptop = ('eDP-1', 'Maker', 'Panel', 'Internal')
    external = (port, 'Maker', 'Display', serial)
    def physical(spec, width, height):
        mode = ('mode', width, height, 60, 1, [1, 1.25, 1.5], {'is-current': True})
        return spec, [mode], {'display-name': spec[0]}
    logical = [(0, 0, 1.25, 0, True, [laptop], {})]
    monitors = [physical(laptop, 1920, 1080)]
    if docked:
        logical.append((position, 0, scale, 0, False, [external], {}))
        monitors.append(physical(external, 3840, 2160))
    return (42, monitors, logical, {'layout-mode': 1})


KEY = (25, 77, 'test', 0)
FRAME = (1792, 144, 1280, 720)
LAPTOP = (25, 87, 610, 350)


def row(**fields):
    return dict(dict(id=25, pid=77, app='test', workspace=0, type=0, resizable=True, rect=FRAME), **fields)


class MonitorTests(unittest.TestCase):
    def test_mixed_scale_and_taskbars_by_coordinate(self):
        screens = d.outputs(config(), [(1536, 0, 2560, 1375), (0, 28, 1536, 836)])
        self.assertEqual(screens[0].rect, (0, 0, 1536, 864))
        self.assertEqual(screens[0].area, (0, 28, 1536, 836))
        self.assertEqual(screens[1].area, (1536, 0, 2560, 1375))
        self.assertEqual(screens[1].panel_id, 'Maker-External')

    def test_negative_origin_diagram(self):
        left = d.outputs(config(position=-2560))
        main, external = ui.diagram(left, 600, 132)
        self.assertAlmostEqual(external[0] + external[2], main[0])
        self.assertGreaterEqual(external[0], 7)
        self.assertLess(main[0] + main[2], 600)

    def test_duplicate_serial_taskbar_connector_and_mirror_identity(self):
        screens = d.outputs(config(serial='Internal'))
        self.assertEqual(screens[0].panel_id, 'Maker-Internal')
        self.assertEqual(screens[1].panel_id, 'DP-1')
        state = config()
        state[2][0][5].append(state[1][1][0])
        state[2].pop()
        mirror = d.outputs(state)
        self.assertEqual(len(mirror), 1)
        self.assertIsNone(d.match(mirror[0], screens, mirror))

    def test_keyboard_safe_eligibility(self):
        excluded = [dict(fullscreen=True), dict(sticky=True), dict(maximized=True), dict(skip=True),
                    dict(minimized=True), dict(type=2), dict(resizable=False), dict(pid=0), dict(rect=[0, 0, 0, 1])]
        self.assertEqual(d.windows(dict(windows=[row(**args) for args in excluded])), {})
        self.assertEqual(d.windows(dict(windows=[row()])), {KEY: FRAME})

    def test_disconnect_reconnect_changed_port_and_scale(self):
        tracker = d.Tracker()
        old = d.outputs(config())
        self.assertEqual(tracker.observe(old, {KEY: FRAME}), {})
        self.assertEqual(tracker.observe(d.outputs(config(False)), {KEY: LAPTOP}), {})
        moves = tracker.observe(d.outputs(config(scale=1, port='DP-7')), {KEY: LAPTOP})
        self.assertEqual(moves[KEY], (1920, 216, 1920, 1080))
        self.assertFalse(tracker.missing)
        self.assertEqual(tracker.observe(d.outputs(config(scale=1, port='DP-7')), moves), {})

    def test_manual_change_undocked_cancels_restore(self):
        tracker = d.Tracker()
        tracker.observe(d.outputs(config()), {KEY: FRAME})
        new = d.outputs(config(False))
        tracker.observe(new, {KEY: LAPTOP})
        changed = {KEY: (70, 22, 501, 700)}
        tracker.observe(new, changed)
        self.assertEqual(tracker.observe(d.outputs(config()), changed), {})

    def test_unrelated_monitor_or_recycled_window_id_not_restored(self):
        tracker = d.Tracker()
        tracker.observe(d.outputs(config()), {KEY: FRAME})
        tracker.observe(d.outputs(config(False)), {KEY: LAPTOP})
        self.assertEqual(tracker.observe(d.outputs(config(serial='Other')), {KEY: LAPTOP}), {})
        changed = (25, 95, 'test', 0)
        self.assertEqual(tracker.observe(d.outputs(config()), {changed: LAPTOP}), {})

    def test_offscreen_rescue_and_restore(self):
        tracker = d.Tracker()
        connected, single = d.outputs(config()), d.outputs(config(False))
        tracker.observe(connected, {KEY: FRAME})
        moved = tracker.observe(single, {KEY: FRAME})
        self.assertTrue(d.reachable(moved[KEY], single))
        self.assertEqual(tracker.observe(single, moved), {})
        self.assertEqual(tracker.observe(connected, moved), {KEY: FRAME})
        self.assertEqual(d.Tracker().observe(single, {KEY: FRAME}), {})
        self.assertEqual(d.Tracker().observe(single, {KEY: FRAME}, manual=True), moved)

    def test_title_strip_requires_both_dimensions(self):
        screens = d.outputs(config(False))
        self.assertFalse(d.reachable((0, -31, 1500, 800), screens))
        self.assertFalse(d.reachable((1480, 20, 1000, 800), screens))
        self.assertTrue(d.reachable((1470, 20, 1000, 800), screens))

    def test_panel_resize_alone_does_not_move_windows(self):
        tracker = d.Tracker()
        tracker.observe(d.outputs(config(False)), {KEY: LAPTOP})
        areas = [(0, 128, 1536, 736)]
        self.assertEqual(tracker.observe(d.outputs(config(False), areas), {KEY: LAPTOP}), {})

    def test_out_of_bounds_clamp(self):
        target = (-1500, -200, 800, 600)
        self.assertEqual(d.fit((-300, 0, 6000, 1800), (0, 0, 1900, 900), target), target)
        self.assertEqual(d.fit((1650, 200, 500, 300), (0, 0, 2000, 1000), target), (-900, -80, 200, 180))

    @patch.object(d.gnome_bridge, 'call')
    @patch.object(d, 'state')
    def test_recheck_avoids_stale_window_moves(self, state, bridge):
        state.return_value = config()
        bridge.return_value = dict(windows=[row()])
        args = {KEY: LAPTOP}, 42, {KEY: FRAME}
        self.assertEqual(d.apply(*args), 1)
        bridge.assert_called_with('window', id=25, action='move', rect=list(LAPTOP))
        bridge.return_value = dict(windows=[row(maximized=True)])
        self.assertEqual(d.apply(*args), 0)
        bridge.return_value = dict(windows=[row(rect=LAPTOP)])
        self.assertEqual(d.apply(*args), 0)
        bridge.reset_mock()
        state.return_value = (43,)
        self.assertEqual(d.apply(*args), 0)
        bridge.assert_not_called()


class DisplayPreferencesTests(unittest.TestCase):
    def test_panel_merge_keeps_other_screens(self):
        prefs = {'panel-position': 'BOTTOM', 'panel-sizes': '{"0":45,"custom":55}',
                 'panel-positions': '{"Maker-Internal":"TOP"}'}
        settings = Mock()
        settings.get_string.side_effect = prefs.get
        settings.get_int.return_value = 48
        display = d.outputs(config())[1]
        ui.save_panel(settings, display, ('BOTTOM', 48), 'LEFT', 36)
        changes = {c.args[0]: json.loads(c.args[1]) for c in settings.set_string.call_args_list}
        self.assertEqual(changes['panel-positions'], {'Maker-Internal': 'TOP', 'Maker-External': 'LEFT'})
        self.assertEqual(changes['panel-sizes'], {'0': 45, 'custom': 55, 'Maker-External': 36})
        settings.apply.assert_called_once()

    def test_corrupt_or_changed_panel_config_refused(self):
        prefs = Mock()
        prefs.get_string.return_value = '[]'
        with self.assertRaises(ValueError):
            ui.save_panel(prefs, d.outputs(config())[1], ('BOTTOM', 48), 'TOP', 55)
        prefs.set_string.assert_not_called()
        with patch.object(ui, 'panel_values', return_value=('BOTTOM', 58)):
            with self.assertRaises(ValueError):
                ui.save_panel(prefs, d.outputs(config())[1], ('BOTTOM', 48), 'TOP', 55)
        prefs.set_string.assert_not_called()

    @patch.object(d.subprocess, 'run')
    def test_opt_in_service_custom_file_and_enable(self, run):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            unit = home / '.config/systemd/user' / d.UNIT
            script = home / '.local/share/zorin11-hub/ax_displays_watch.py'
            script.parent.mkdir(parents=True)
            script.touch()
            run.return_value = Mock(returncode=0, stdout='UnitFileState=enabled\nActiveState=active\n')
            self.assertEqual(d.set_service(True, home), (True, True))
            self.assertEqual(unit.read_text(), d.SERVICE)
            self.assertIn('enable', run.call_args_list[1].args[0])
            unit.write_text('# local override')
            run.reset_mock()
            with self.assertRaises(ValueError):
                d.set_service(False, home)
            self.assertEqual(unit.read_text(), '# local override')
            run.assert_not_called()
