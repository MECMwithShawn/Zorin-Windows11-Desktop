#!/usr/bin/python3
"""Terminal helper: preserve arguments without evaluating shell strings."""
import os
from pathlib import Path
import shutil
import sys


def command(args, home):
    wezterm = home/'.local/bin/wezterm'
    if not wezterm.exists():
        # Installed with --skip-terminal: use the desktop's own terminal.
        for name, separator in (('gnome-terminal', '--'), ('x-terminal-emulator', '-e')):
            if shutil.which(name):
                return [shutil.which(name), *((separator, *args) if args else ())]
    argv = [str(wezterm), 'start']
    if args:
        argv += ['--', *args]
    return argv


if __name__ == '__main__':
    argv = command(sys.argv[1:], Path.home())
    os.execv(argv[0], argv)
