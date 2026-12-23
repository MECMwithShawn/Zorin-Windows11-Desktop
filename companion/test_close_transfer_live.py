"""Closing a File Explorer window during a copy: the real question, on a private display."""

if __name__ != '__main__':
    import unittest
    raise unittest.SkipTest('Run this GUI integration fixture directly.')

import os
import subprocess
import sys

if '--private' not in sys.argv:
    raise SystemExit(subprocess.run(['xvfb-run', '-a', 'dbus-run-session', '--', '/usr/bin/python3', __file__, '--private'],
                                    env=dict(os.environ, GDK_BACKEND='x11', GSETTINGS_BACKEND='memory')).returncode)

from types import SimpleNamespace
import app
from app import Gtk


class Window(Gtk.Window):
    confirm_close = app.Surface.confirm_close
    on_delete = app.Surface.on_delete
    mode, file_monitor, request_id, closed = 'explorer', None, 0, False

    def destroy(self):
        self.closed = True
        super().destroy()


class Transfer:
    active, cancelled, cut = True, False, False  # It stays active until its thread notices the cancel.

    def cancel(self):
        self.cancelled = True


def settle():
    while Gtk.events_pending():
        Gtk.main_iteration()


def window(transfer):
    result = Window()
    result.hub, result.transfer = SimpleNamespace(surfaces={}), transfer
    result.show(); settle()
    return result


w = window(Transfer())
assert w.on_delete() and w.closing and not w.closed and not w.transfer.cancelled
question = w.closing
w.on_delete()
assert w.closing is question, 'one question, however often Close is pressed'
question.response(Gtk.ResponseType.CANCEL); settle()
assert not w.closing and not w.closed and not w.transfer.cancelled, 'Keep copying'
w.on_delete()
w.closing.response(Gtk.ResponseType.ACCEPT); settle()
assert w.closed and w.transfer.cancelled and not w.closing, 'Stop and close asks only once'
for transfer in (None, SimpleNamespace(active=False, cancelled=False, cancel=lambda: None)):
    w = window(transfer)
    w.on_delete()
    assert w.closed, 'nothing running: closes at once'
print('PASS')
