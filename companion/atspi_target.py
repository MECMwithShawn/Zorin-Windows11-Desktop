"""Read one application's accessibility tree without contacting any other app.

libatspi queries every application when it opens the desktop, including GNOME
Shell, whose accessibility bridge can crash while answering. Here the registry
lists bus names, the bus daemon identifies their processes, and only a matching
application receives a call.
"""

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from gi.repository import Gio, GLib


_PREFIX = 'org.a11y.atspi.'
_PROPERTIES = 'org.freedesktop.DBus.Properties'
_ROOT = '/org/a11y/atspi/accessible/root'
_NULL = '/org/a11y/atspi/null'
_TIMEOUT = 200


def _call(bus, name, path, interface, member, arguments=None):
    return bus.call_sync(name, path, interface, member, arguments, None,
                         Gio.DBusCallFlags.NO_AUTO_START, _TIMEOUT, None).unpack()


class Node:
    """The subset of Atspi.Accessible used for caption hit testing."""

    def __init__(self, bus, name, path):
        self._bus, self._name, self._path = bus, name, path

    def _method(self, interface, member, arguments=None):
        return _call(self._bus, self._name, self._path, _PREFIX + interface, member, arguments)

    def _property(self, interface, name):
        return _call(self._bus, self._name, self._path, _PROPERTIES, 'Get',
                     GLib.Variant('(ss)', (_PREFIX + interface, name)))[0]

    def get_child_count(self):
        return self._property('Accessible', 'ChildCount')

    def get_child_at_index(self, index):
        (name, path), = self._method('Accessible', 'GetChildAtIndex', GLib.Variant('(i)', (index,)))
        # A node embedded from another process is outside the target app.
        if path == _NULL or name != self._name:
            return None
        return Node(self._bus, name, path)

    def get_role(self):
        return self._method('Accessible', 'GetRole')[0]

    def get_name(self):
        return self._property('Accessible', 'Name')

    def get_description(self):
        return self._property('Accessible', 'Description')

    def get_attributes(self):
        return self._method('Accessible', 'GetAttributes')[0]

    def get_state_set(self):
        words = self._method('Accessible', 'GetState')[0]
        bits = sum(word << (32 * index) for index, word in enumerate(words))
        return SimpleNamespace(contains=lambda state: bool(bits >> int(state) & 1))

    def _interface(self, name):
        return self if _PREFIX + name in self._method('Accessible', 'GetInterfaces')[0] else None

    def get_component_iface(self):
        return self._interface('Component')

    def get_extents(self, coordinate):
        rect, = self._method('Component', 'GetExtents', GLib.Variant('(u)', (int(coordinate),)))
        return SimpleNamespace(**dict(zip(('x', 'y', 'width', 'height'), rect)))

    def get_action_iface(self):
        return self._interface('Action')

    def get_n_actions(self):
        return self._property('Action', 'NActions')

    def do_action(self, index):
        return self._method('Action', 'DoAction', GLib.Variant('(i)', (index,)))[0]

    def get_action_name(self, index):
        return self._method('Action', 'GetName', GLib.Variant('(i)', (index,)))[0]


def connect():
    session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    address, = _call(session, 'org.a11y.Bus', '/org/a11y/bus', 'org.a11y.Bus', 'GetAddress')
    return Gio.DBusConnection.new_for_address_sync(
        address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)


def is_target(pid, matches):
    # A stale window ID or incorrect caller must never direct a query at Shell.
    if pid <= 0 or not matches(pid):
        return False
    try:
        return (Path('/proc') / str(pid) / 'comm').read_text().strip() != 'gnome-shell'
    except (OSError, UnicodeError):
        return False


def applications(bus, matches):
    """Yield application roots whose process ID satisfies matches(pid)."""
    entries, = _call(bus, _PREFIX + 'Registry', _ROOT, _PREFIX + 'Accessible', 'GetChildren')
    for name, path in entries[:128]:
        try:
            pid, = _call(bus, 'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                         'GetConnectionUnixProcessID', GLib.Variant('(s)', (name,)))
        except GLib.Error:
            continue  # The application exited after the registry replied.
        if is_target(pid, matches):
            yield Node(bus, name, path)


@contextmanager
def xfce_panel():
    """Resolve the running panel by its session bus owner, never by scanning app names."""
    session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    pid, = _call(session, 'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                 'GetConnectionUnixProcessID', GLib.Variant('(s)', ('org.xfce.Panel',)))
    bus = connect()
    try:
        yield next(applications(bus, lambda candidate: candidate == pid), None)
    finally:
        bus.close_sync(None)
