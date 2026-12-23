"""Closing and creating desktops against a pretend Shell, including one that answers late."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import gi
gi.require_version('Gtk','3.0')
from gi.repository import GLib, Wnck
import desktops
from desktops import Desktops, UNFINISHED


class Space:
    def __init__(self,screen,index):self.screen=screen;self.index=index
    def __eq__(self,other):return self.index==other.index
    def get_number(self):return self.index
    def get_name(self):return self.screen.names[self.index]
    def change_name(self,name):self.screen.names[self.index]=name
    def activate(self,*_):self.screen.current=self.index


class App:
    """A window. Its dialogs follow it to another desktop, as in Mutter."""
    def __init__(self,screen,xid,desktop,dialogs=()):
        self.screen=screen;self.xid=xid;self.desktop=desktop;self.dialogs=dialogs
    def get_xid(self):return self.xid
    def get_window_type(self):return Wnck.WindowType.NORMAL
    def is_pinned(self):return False
    def get_workspace(self):return Space(self.screen,self.desktop)
    def move_to_workspace(self,space):
        if self.xid in self.screen.closing:
            self.screen.apps.remove(self);raise GLib.Error('That window has closed.')
        if self.xid in self.screen.stuck:return
        self.desktop=space.index
        for dialog in self.dialogs:dialog.desktop=space.index


class Shell:
    def __init__(self,count,current=0):
        self.names=[f'Desktop {i+1}' for i in range(count)];self.current=current
        self.apps=[];self.closing=set();self.stuck=set();self.failures=0;self.late=False
    def force_update(self):
        if self.failures:self.failures-=1;raise GLib.Error('Timeout was reached')
    def get_window_manager_name(self):return 'GNOME Mutter'
    def get_active_workspace(self):return Space(self,self.current)
    def get_workspaces(self):return [Space(self,i) for i in range(len(self.names))]
    def get_workspace(self,index):return Space(self,index)
    def get_windows(self):return list(self.apps)
    def change_workspace_count(self,count):
        self.names=(self.names+['']*count)[:count]
        if self.late:raise GLib.Error('Timeout was reached')


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.clock=[0.];self.timers=[]
        for target,name,value in [(desktops.time,'monotonic',lambda:self.clock[0]),
                                  (desktops.GLib,'timeout_add',lambda _,callback:self.timers.append(callback))]:
            p=patch.object(target,name,value);p.start();self.addCleanup(p.stop)

    def make(self,count,current=0):
        self.shell=Shell(count,current)
        windows=NS(screen=self.shell,timestamp=lambda:0)
        self.done=Mock();self.d=Desktops(NS(windows=windows,preferences={},save=Mock()))
        return self.d

    def run_timers(self,limit=400):
        while self.timers and limit:
            limit-=1;callback=self.timers.pop(0);self.clock[0]+=.06
            if callback():self.timers.append(callback)
        self.assertTrue(limit,'the desktop change never ended')

    def places(self):return {w.xid:w.desktop for w in self.shell.apps}

    def test_dialog_moves_once_with_its_window(self):
        d=self.make(3,1);dialog=App(self.shell,12,2);app=App(self.shell,11,2,[dialog])
        self.shell.apps=[app,dialog,App(self.shell,13,2),App(self.shell,14,1),App(self.shell,15,0)]
        d.remove(1,self.done);self.run_timers()
        self.done.assert_called_once_with(None,0);self.assertFalse(d.busy)
        self.assertEqual(self.places(),{11:1,12:1,13:1,14:0,15:0})
        self.assertEqual(self.shell.names,['Desktop 1','Desktop 3'])

    def test_window_that_closes_during_the_change_is_skipped(self):
        d=self.make(2,1);self.shell.apps=[App(self.shell,1,1),App(self.shell,2,1)];self.shell.closing={1}
        d.remove(1,self.done);self.run_timers()
        self.done.assert_called_once_with(None,0);self.assertEqual(self.places(),{2:0});self.assertFalse(d.busy)

    def test_refused_move_puts_the_windows_back(self):
        d=self.make(3,1);self.shell.apps=[App(self.shell,1,1),App(self.shell,2,2)];self.shell.stuck={2}
        d.remove(1,self.done);self.run_timers()
        self.done.assert_called_once_with(UNFINISHED,None);self.assertFalse(d.busy)
        self.assertEqual(self.places(),{1:1,2:2});self.assertEqual(len(self.shell.names),3);self.assertEqual(self.shell.current,1)

    def test_no_failure_leaves_the_change_running(self):
        for start in (lambda d:d.create(self.done),lambda d:d.remove(0,self.done),lambda d:d.reorder(0,1,self.done)):
            d=self.make(2);self.shell.failures=1;start(d)
            self.done.assert_called_once_with(UNFINISHED,None);self.assertFalse(d.busy)
            self.done.reset_mock();d.create(self.done);self.run_timers()
            self.done.assert_called_once_with(None,2)

    def test_slow_answers_are_asked_again(self):
        d=self.make(2);self.shell.late=True;d.create(self.done);self.shell.failures=3;self.run_timers()
        self.done.assert_called_once_with(None,2);self.assertFalse(d.busy)

    def test_shell_that_never_answers_ends_with_the_message(self):
        d=self.make(2);d.create(self.done);self.shell.failures=10**6;self.run_timers()
        self.done.assert_called_once_with(UNFINISHED,None);self.assertFalse(d.busy)

    def test_our_own_reasons_are_still_shown(self):
        d=self.make(1);d.remove(0,self.done)
        self.done.assert_called_once_with('Keep at least one desktop.',None);self.assertFalse(d.busy)


if __name__=='__main__':unittest.main()
