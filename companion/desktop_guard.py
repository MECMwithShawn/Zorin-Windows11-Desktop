"""Give Alt+Tab and the other native shortcuts back if the desktop extension did not load.

The extension blanks these shortcuts while it runs, and GNOME does not call
disable() at sign-out. Runs once after sign-in; the extension takes the
shortcuts over again whenever it loads.
"""
import json
import os
from pathlib import Path
import time

from gi.repository import Gio, GLib

UUID = 'zorin11@zorin-os-fixes'
BACKUP = Path.home()/'.config/zorin11-gnome/integration-backup.json'
ENABLED = 1  # GNOME Shell's ExtensionState
KEYS = {
    'org.gnome.shell.keybindings': ('toggle-application-view', 'focus-active-notification', 'toggle-quick-settings'),
    'org.gnome.shell.extensions.zorin-taskbar': ('intellihide-key-toggle',),
    'org.gnome.desktop.wm.keybindings': ('switch-applications', 'switch-applications-backward',
                                         'switch-windows', 'switch-windows-backward'),
}


def extension_loaded(bus):
    info = bus.call_sync('org.gnome.Shell', '/org/gnome/Shell', 'org.gnome.Shell.Extensions',
                         'GetExtensionInfo', GLib.Variant('(s)', (UUID,)), None, Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
    return int(info.get('state', 0)) == ENABLED


def wait_loaded(check, limit=30, sleep=time.sleep):
    """True or False once the Shell has answered; None if it never did."""
    answer = None
    for _ in range(limit):
        try:
            answer = check()
            if answer:
                return True
        except GLib.Error:
            pass  # The Shell is still starting.
        sleep(1)
    return answer


def restore_shortcuts(path=BACKUP):
    """Only fill shortcuts that are still blank."""
    try:
        records = {(r['schema'], r['key']): r['old'] for r in json.loads(path.read_text())}
    except (OSError, ValueError, KeyError, TypeError):
        records = {}
    restored = []
    source = Gio.SettingsSchemaSource.get_default()
    for schema, keys in KEYS.items():
        spec = source.lookup(schema, True)
        if spec is None:
            continue
        settings = Gio.Settings.new(schema)
        for key in keys:
            if not spec.has_key(key) or settings.get_strv(key):
                continue
            old = GLib.Variant.parse(None, records[schema, key], None, None) if (schema, key) in records else settings.get_default_value(key)
            if old.unpack() and settings.set_value(key, old):
                restored.append(key)
    Gio.Settings.sync()
    return restored


def notify(bus):
    text = ('Windows 11 desktop is not loaded', "Zorin's own shortcuts are back on. Sign out and in again, or check Extensions.")
    bus.call_sync('org.freedesktop.Notifications', '/org/freedesktop/Notifications', 'org.freedesktop.Notifications', 'Notify',
                  GLib.Variant('(susssasa{sv}i)', ('Windows 11 desktop', 0, 'dialog-warning', *text, [], {}, -1)),
                  None, Gio.DBusCallFlags.NONE, 3000, None)


def main():
    if 'GNOME' not in os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':'):
        return
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    # Without a clear answer the extension may be running, so change nothing.
    if wait_loaded(lambda: extension_loaded(bus)) is not False:
        return
    if restore_shortcuts():
        try:
            notify(bus)
        except GLib.Error as error:
            print('Could not show a notification:', error.message)


if __name__ == '__main__':
    main()
