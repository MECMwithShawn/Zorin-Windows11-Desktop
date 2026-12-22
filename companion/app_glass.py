"""The Claude and Codex transparency switch, shared with gnome-glass-extension."""
import json
import os
from pathlib import Path

UUID = 'zorin11-glass@zorin-os-fixes'
PATH = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'zorin11-hub/desktop-glass.json'
LAUNCHERS = {'Claude': ('com.anthropic.Claude.desktop', 'claude-desktop.desktop'),
             'Codex': ('chatgpt.desktop', 'codex.desktop')}


def apps(folders=None):
    """Names of the supported apps on this computer."""
    if folders is None:
        home = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
        shared = (os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share').split(':')
        folders = [home, *(Path(p) for p in shared if p)]
    return [name for name, files in LAUNCHERS.items()
            if any((folder/'applications'/file).is_file() for folder in folders for file in files)]


def _load(path):
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def read(shell=None, path=None, folders=None):
    """None hides the switch: no supported app, or the extension is off."""
    names = apps(folders)
    if not names:
        return None
    if shell is None:
        from gi.repository import Gio
        shell = Gio.Settings.new('org.gnome.shell')
    if UUID not in shell.get_strv('enabled-extensions') or UUID in shell.get_strv('disabled-extensions'):
        return None
    return {'enabled': _load(path or PATH).get('enabled') is not False, 'apps': names}


def save(value, path=None):
    if not isinstance(value, bool):
        raise ValueError('App transparency is either on or off.')
    path = path or PATH
    state = {**_load(path), 'enabled': value}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name+'.tmp')
    temp.write_text(json.dumps(state)+'\n')
    os.replace(temp, path)
