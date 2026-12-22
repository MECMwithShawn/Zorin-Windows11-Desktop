"""One icon size for every taskbar. Zorin draws app icons 16px smaller than the bar."""
import json

from gi.repository import Gio

SCHEMA = 'org.gnome.shell.extensions.zorin-taskbar'
MARGIN = 16
SIZES = (24, 32, 40, 48)
TRAY = 'org.gnome.shell.extensions.zorin-appindicator'
TRAY_SIZES = {40: 20, 48: 24}  # 0 keeps the tray's own size


def settings():
    source = Gio.SettingsSchemaSource.get_default()
    return Gio.Settings.new(SCHEMA) if source and source.lookup(SCHEMA, True) else None


def bars(taskbar):
    data = json.loads(taskbar.get_string('panel-sizes') or '{}')
    return data if isinstance(data, dict) else {}


def current(taskbar=None):
    taskbar = taskbar or settings()
    if taskbar is None:
        return None
    try:
        values = [v for v in bars(taskbar).values() if type(v) is int]
    except ValueError:
        values = []
    return (values[0] if values else taskbar.get_int('panel-size')) - MARGIN


def save(size, taskbar=None):
    if type(size) is not int or size not in SIZES:
        raise ValueError('Choose one of the listed taskbar icon sizes.')
    taskbar = taskbar or settings()
    if taskbar is None:
        raise ValueError('Zorin Taskbar is not available.')
    data = {name: size + MARGIN for name in bars(taskbar)}
    # Monitors connected later start from the shared value.
    taskbar.set_int('panel-size', size + MARGIN)
    taskbar.set_string('panel-sizes', json.dumps(data))
    size_app_icons(TRAY_SIZES.get(size, 0))
    Gio.Settings.sync()


def size_app_icons(size):
    """Icons that apps add to the tray have their own size setting."""
    source = Gio.SettingsSchemaSource.get_default()
    if source and source.lookup(TRAY, True):
        Gio.Settings.new(TRAY).set_int('icon-size', size)


def restore():
    """Undo only a size this module could have set."""
    source = Gio.SettingsSchemaSource.get_default()
    if source and source.lookup(TRAY, True):
        tray = Gio.Settings.new(TRAY)
        if tray.get_int('icon-size') in TRAY_SIZES.values():
            tray.reset('icon-size')
        Gio.Settings.sync()
