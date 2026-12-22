"""Resolve the same local profile image in Settings and Control Center."""
import os
from pathlib import Path

from gi.repository import Gio, GLib


def account_photo(config):
    candidates = []
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        user_path = bus.call_sync('org.freedesktop.Accounts',
            '/org/freedesktop/Accounts', 'org.freedesktop.Accounts',
            'FindUserById', GLib.Variant('(x)', (os.getuid(),)),
            GLib.VariantType.new('(o)'), Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        icon = bus.call_sync('org.freedesktop.Accounts', user_path,
            'org.freedesktop.DBus.Properties', 'Get',
            GLib.Variant('(ss)', ('org.freedesktop.Accounts.User', 'IconFile')),
            GLib.VariantType.new('(v)'), Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        if icon:
            candidates.append(Path(icon))
    except GLib.Error:
        pass
    candidates.extend([Path.home()/'.face', Path.home()/'.face.icon', config/'reference-avatar.jpg'])
    for path in candidates:
        try:
            if path.is_file() and os.access(path, os.R_OK):
                return path
        except OSError:
            continue
    return None
