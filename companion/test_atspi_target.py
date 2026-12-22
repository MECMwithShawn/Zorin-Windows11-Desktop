"""The caption helper must never contact an app other than its target."""

import unittest
from unittest.mock import patch

from gi.repository import Gio, GLib

import atspi_target


SHELL, TARGET, GONE = ':1.1', ':1.2', ':1.3'
ROOT = '/org/a11y/atspi/accessible/root'
DAEMON, REGISTRY = 'org.freedesktop.DBus', 'org.a11y.atspi.Registry'


class Bus:
    def __init__(self):
        self.contacted = []

    def call_sync(self, name, path, interface, member, arguments, *_rest):
        self.contacted.append(name)
        if name == REGISTRY:
            return GLib.Variant('(a(so))', ([(SHELL, ROOT), (GONE, ROOT), (TARGET, ROOT)],))
        if name == DAEMON:
            pid = {SHELL: 10, TARGET: 20}.get(arguments.unpack()[0])
            if pid is None:
                raise GLib.Error.new_literal(Gio.dbus_error_quark(), 'gone', Gio.DBusError.NAME_HAS_NO_OWNER)
            return GLib.Variant('(u)', (pid,))
        if member == 'DoAction' and name == TARGET and arguments.unpack() == (0,):
            return GLib.Variant('(b)', (True,))
        if member == 'GetState':
            return GLib.Variant('(au)', ([1 << 8, 1 << 1],))
        if member == 'GetChildAtIndex':
            return GLib.Variant('((so))', ((SHELL if arguments.unpack()[0] else TARGET, '/child'),))
        raise AssertionError(member)


class TargetOnlyTests(unittest.TestCase):
    @patch.object(atspi_target.Path, 'read_text', return_value='gtk4-app\n')
    def test_only_the_matching_process_is_contacted(self, comm):
        bus = Bus()
        app, = atspi_target.applications(bus, lambda pid: pid == 20)
        self.assertIsNotNone(app.get_child_at_index(0))
        self.assertIsNone(app.get_child_at_index(1), 'followed a node into another process')
        self.assertEqual(set(bus.contacted), {REGISTRY, DAEMON, TARGET})

    def test_even_a_misdirected_request_skips_shell_or_a_missing_process(self):
        for answer in ('gnome-shell\n', FileNotFoundError()):
            bus = Bus()
            with patch.object(atspi_target.Path, 'read_text', side_effect=[answer]):
                self.assertEqual(list(atspi_target.applications(bus, lambda pid: pid == 10)), [])
            self.assertEqual(set(bus.contacted), {REGISTRY, DAEMON})

    def test_no_match_contacts_no_app(self):
        bus = Bus()
        self.assertEqual(list(atspi_target.applications(bus, lambda pid: pid == 99)), [])
        self.assertEqual(set(bus.contacted), {REGISTRY, DAEMON})

    def test_panel_recovery_action_is_scoped_to_its_node(self):
        bus = Bus()
        self.assertTrue(atspi_target.Node(bus, TARGET, '/button').do_action(0))
        self.assertEqual(bus.contacted, [TARGET])

    def test_state_bits_span_both_words(self):
        states = atspi_target.Node(Bus(), TARGET, ROOT).get_state_set()
        self.assertEqual([n for n in range(64) if states.contains(n)], [8, 33])


if __name__ == '__main__':
    unittest.main()
