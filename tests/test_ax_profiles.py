"""Profile switches and hardware event tests always use simulated settings."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'companion'))
import ax_profiles_model as m
import ax_profiles_watch as watcher


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name)
        self.defaults = dict(thumbnails=True, banners=True, lock=True, icons=True, animations=True,
                             sounds=True, idle=300, dim=False, power='balanced', eq='custom',
                             private=False, **{'idle-brightness':40, 'sleep-ac':1200, 'sleep-battery':600})
        self.live = self.defaults.copy()
        paths = patch.multiple(m, CONFIG=self.config, RULES=self.config/'rules',
                               PRIVATE=self.config/'hide', STATE=self.config/'state')
        paths.start()
        self.addCleanup(paths.stop)

    def use_fake(self, writer=None):
        fake = patch.multiple(m, read=lambda key, desired=None:self.live.get(key),
                              write=writer or self.live.__setitem__)
        fake.start()
        self.addCleanup(fake.stop)

    def apply(self, name):
        return m.activate(m.preview(name))

    def test_power_source_ignores_a_wireless_mouse(self):
        import hardware_controls
        root = self.config/'supply'
        def add(name, **files):
            (root/name).mkdir(parents=True)
            for key, value in files.items():
                (root/name/key).write_text(value+'\n')
        with patch.object(hardware_controls, 'POWER_SUPPLY', root):
            add('hidpp_battery_0', type='Battery', scope='Device', status='Discharging', online='1')
            self.assertIsNone(watcher.power())
            add('BAT0', type='Battery', status='Discharging')
            add('AC', type='Mains', online='0')
            self.assertEqual(watcher.power(), 'battery')
            (root/'AC/online').write_text('1\n')
            self.assertEqual(watcher.power(), 'ac')

    def test_preview_all_profiles_and_undo(self):
        self.use_fake()
        for profile in m.PROFILES:
            with self.subTest(profile=profile):
                plan = m.preview(profile)
                self.assertEqual(self.live, self.defaults)
                m.activate(plan)
                for key, value in m.PROFILES[profile].items():
                    self.assertEqual(self.live[key], value)
                self.apply('')
                self.assertEqual(self.live, self.defaults)
        self.assertEqual(m.STATE.stat().st_mode & 0o777, 0o600)

    def test_switching_preserves_baseline_and_manual_edits(self):
        self.use_fake()
        self.apply('Gaming')
        self.live['animations'] = True
        self.live['power'] = 'power-saver'
        result = self.apply('Media')
        self.assertEqual(len(result['skipped']), 2)
        self.assertEqual(self.live['eq'], 'movies')
        self.apply('')
        self.assertEqual(self.live, dict(self.defaults, power='power-saver'))

    def test_manual_change_after_preview_prevents_activation(self):
        self.use_fake()
        proposed = m.preview('Presentation')
        self.live['icons'] = False
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            m.activate(proposed)
        self.assertFalse(m.STATE.exists())
        self.assertEqual(self.live, dict(self.defaults, icons=False))

    def test_partial_failure_undo(self):
        def fail(key, value):
            if key == 'icons':
                raise RuntimeError('Unavailable')
            self.live[key] = value
        self.use_fake(fail)
        with self.assertRaisesRegex(RuntimeError, 'Unavailable'):
            self.apply('Privacy')
        self.assertEqual(self.live, self.defaults)
        self.assertEqual(m.load(m.STATE, {}), {})

    def test_interruption_can_be_recovered_without_overwriting_manual_edits(self):
        self.use_fake()
        self.live.update(eq='balanced', power='performance')
        m.save(m.STATE, {'interrupted':{'eq':['custom','movies'],'power':['balanced','performance']}})
        with self.assertRaisesRegex(RuntimeError, 'interrupted'):
            self.apply('Media')
        m.recover()
        self.assertEqual(self.live, dict(self.defaults, eq='balanced'))

    def test_unavailable_settings_do_not_block_other_restores(self):
        self.use_fake()
        self.apply('Gaming')
        self.live.pop('power')
        self.apply('')
        self.assertEqual(self.live['eq'], 'custom')
        self.assertEqual(m.load(m.STATE, {})['owned'], {'power':['balanced','performance']})
        self.live['power'] = 'performance'
        self.apply('')
        self.assertEqual(self.live, self.defaults)

    def test_xfce_and_setup_do_not_launch_watcher(self):
        hub = Mock()
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='XFCE'), patch.object(m,'start_watcher') as start:
            m.watch_privacy(hub)
            start.assert_not_called()
            hub.connect.assert_not_called()
        self.assertEqual(list(self.config.iterdir()), [])

    def test_gnome_recents_mask_is_reversible_without_deletion(self):
        hub = Mock()
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='GNOME'), patch.object(m,'start_watcher') as start:
            m.watch_privacy(hub)
            start.assert_not_called()
            self.assertFalse(hub.profile_private)
            m.write('private', True)
            self.assertTrue(m.read('private'))
            m.write('private', False)
            self.assertFalse(m.read('private'))
            hub.connect.call_args.args[1]()

    def test_rule_opt_in(self):
        with patch.object(m, 'start_watcher') as start:
            with self.assertRaises(ValueError):
                watcher.save_rules({'multi':'Missing profile'})
            watcher.save_rules({})
            start.assert_not_called()
            watcher.save_rules({'multi':'Work'})
            start.assert_called_once()
            self.assertEqual(m.load(m.RULES, {}), {'multi':'Work'})

    def test_trigger_needs_stable_change_and_respects_priority(self):
        rules = {'multi':'Work', 'battery':'Battery'}
        state = watcher.Transitions()
        initial = {'power':'ac','screens':'single'}
        changed = {'power':'battery','screens':'multi'}
        self.assertIsNone(state.update(initial,rules))
        self.assertIsNone(state.update(changed,rules))
        self.assertIsNone(state.update({},rules))
        self.assertIsNone(state.update(changed,rules))
        self.assertEqual(state.update(changed,rules),'battery')
        self.assertIsNone(state.update(changed,rules))

    def test_headphone_detection_uses_only_default_sink(self):
        sinks = [dict(name='built-in', active_port='analog-output-headphones'),
                 dict(name='bt', properties={'device.form_factor':'headset'}), dict(name='tv')]
        self.assertEqual(watcher.classify_sink(sinks, 'built-in'), 'phones')
        self.assertEqual(watcher.classify_sink(sinks, 'bt'), 'phones')
        self.assertEqual(watcher.classify_sink(sinks, 'tv'), 'speakers')
        self.assertIsNone(watcher.classify_sink(sinks,'unplugged'))

    def test_restore_uses_validated_layouts_only(self):
        hub = Mock()
        saved = hub.multitasking.saved_groups
        saved.store.groups = [dict(id='valid',kind='layout'),dict(id='group')]
        with patch('layout_startup.locked',return_value=False):
            self.assertEqual(m.restore_layout(hub,'group'), 1)
            self.assertEqual(m.restore_layout(hub,'valid'), 0)
            saved.restore.assert_called_once_with('valid',hub.multitasking.layout_startup.notify)

    def test_changed_rules_cancel_an_automatic_apply(self):
        self.use_fake()
        proposal = m.preview('Work')
        with self.assertRaisesRegex(RuntimeError, 'Rules changed'):
            m.activate(proposal, {'multi':'Work'})
        self.assertEqual(self.live, self.defaults)

    def test_background_previews_are_paused_only_for_the_session(self):
        with patch.object(m.subprocess, 'run') as command:
            command.return_value.stdout = 'LoadState=loaded\nActiveState=active\n'
            self.assertTrue(m.read('thumbnails'))
            m.write('thumbnails', False)
            self.assertEqual(command.call_args.args[0],['systemctl','--user','stop',m.THUMBNAILS])
            m.write('thumbnails', True)
            self.assertEqual(command.call_args.args[0],['systemctl','--user','start',m.THUMBNAILS])

    def test_unattempted_setting_does_not_rollback_an_external_edit(self):
        def fail(key, value):
            self.live['icons'] = False
            raise RuntimeError('Intervening edit')
        self.use_fake(fail)
        with self.assertRaisesRegex(RuntimeError, 'Intervening edit'):
            self.apply('Privacy')
        self.assertFalse(self.live['icons'])
