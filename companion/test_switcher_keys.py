"""Modifier tracking must not require X11 or commit on a lost Shell bridge."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import gi
gi.require_version("Gtk","3.0")
gi.require_version("Gdk","3.0")
from gi.repository import GLib, Gdk
from switcher import AltKeys, Switcher

class ModifierTests(unittest.TestCase):
    def test_gnome_never_loads_x11(self):
        with patch('gnome_bridge.active',return_value=True), patch('switcher.C.CDLL') as dll, patch('gnome_bridge.call',return_value=int(Gdk.ModifierType.MOD1_MASK)) as call:
            keys=AltKeys()
            self.assertTrue(keys.held())
            call.return_value=0
            self.assertFalse(keys.held())
            keys.close();keys.close()
            dll.assert_not_called()

    def chooser(self):
        chooser=Switcher.__new__(Switcher)
        chooser.m=Mock();chooser.keys=Mock();chooser.window=object()
        chooser.timer=1;chooser.commit=Mock()
        return chooser

    def test_bridge_failure_cancels_without_activation(self):
        for callback in ('tick','check_release'):
            chooser=self.chooser()
            chooser.keys.held.side_effect=GLib.Error('bridge unavailable')
            self.assertFalse(getattr(chooser,callback)())
            chooser.m.close.assert_called_once_with(False)
            chooser.commit.assert_not_called()

    def test_release_commits(self):
        chooser=self.chooser();chooser.keys.held.return_value=False
        with patch('switcher.GLib.source_remove'), patch('switcher.GLib.idle_add',return_value=7) as idle:
            self.assertFalse(chooser.tick())
        # A tap made before the release may still be on its way, so nothing is chosen yet.
        chooser.commit.assert_not_called();self.assertEqual(chooser.timer,7)
        self.assertFalse(idle.call_args[0][0]())
        chooser.commit.assert_called_once_with()
        self.assertEqual(chooser.timer,0)

    def test_held_gnome_modifier_keeps_chooser_open(self):
        chooser=self.chooser();chooser.keys.held.return_value=True
        with patch('gnome_bridge.active',return_value=True):
            self.assertTrue(chooser.tick())
        chooser.commit.assert_not_called();chooser.m.close.assert_not_called()

class TapTests(unittest.TestCase):
    """Taps and releases in every order, without a window or a Shell."""
    def setUp(self):
        self.held=True;self.now=0.;self.sources={};self.serial=0;self.chosen=[];self.order=[1,2,3,4]
        def add(*args):self.serial+=1;self.sources[self.serial]=args[-1];return self.serial
        for target,value in [('switcher.GLib.timeout_add',add),('switcher.GLib.idle_add',add),
                             ('switcher.GLib.source_remove',lambda ident:self.sources.pop(ident)),
                             ('switcher.time.monotonic',lambda:self.now),
                             ('switcher.AltKeys',lambda:NS(held=lambda:self.held,close=lambda:None,gnome=True))]:
            p=patch(target,value);p.start();self.addCleanup(p.stop)
        w=lambda i:NS(get_xid=lambda:i)
        windows=NS(active=lambda:w(self.order[0]),get=w,activate=lambda x:self.activate(x.get_xid()),
                   screen=Mock(),eligible=lambda _:False)
        self.s=Switcher(NS(windows=windows,desktops=NS(busy=False),groups=[],close=Mock()))
        self.s.entries=lambda:[dict(key=('window',i)) for i in self.order]
        self.opened=0
        def opened():self.opened+=1;self.s.window=object()
        self.s.open=opened
        self.s.m.close=lambda restore=True:self.s.destroyed() if self.s.window else None

    def activate(self,xid):
        self.chosen.append(xid);self.order.remove(xid);self.order.insert(0,xid)

    def turn(self):
        for ident,callback in list(self.sources.items()):
            if ident in self.sources and not callback():self.sources.pop(ident,None)

    def test_quick_tap_switches_without_a_window(self):
        self.s.show(first=True);self.turn();self.held=False;self.turn();self.turn()
        self.assertEqual((self.chosen,self.opened,self.s.timer),([2],0,0))

    def test_window_opens_while_alt_stays_down(self):
        self.s.show(first=True);self.now=.1;self.turn();self.assertFalse(self.opened)
        self.now=.2;self.turn();self.assertEqual(self.opened,1);self.assertFalse(self.chosen)
        self.s.show();self.held=False;self.turn();self.turn();self.assertEqual(self.chosen,[3])

    def test_tap_that_arrives_with_the_release_counts(self):
        self.s.show(first=True);self.held=False;self.turn();self.s.show();self.turn();self.turn()
        self.assertEqual(self.chosen,[3])

    def test_two_quick_switches_go_there_and_back(self):
        # The release in between was not noticed. The Shell says that Alt went down again.
        self.s.show(first=True);self.s.show(first=True);self.held=False;self.turn();self.turn()
        self.assertEqual(self.chosen,[2,1])

    def test_repeat_only_moves_an_open_switch(self):
        self.s.show(repeat=True);self.assertFalse(self.s.timer or self.chosen)
        self.s.show(first=True);self.s.show(repeat=True);self.held=False;self.turn();self.turn()
        self.assertEqual(self.chosen,[3])

    def test_backwards_starts_at_the_last_window(self):
        self.s.show(True,first=True);self.held=False;self.turn();self.turn();self.assertEqual(self.chosen,[4])

    def test_failed_window_does_not_block_the_next_switch(self):
        self.s.open=Mock(side_effect=GLib.Error('Timeout was reached'))
        self.s.show(first=True);self.now=1
        with self.assertRaises(GLib.Error):self.turn()
        self.assertEqual(self.s.timer,0);self.sources.clear()
        self.now=0;self.s.show(first=True);self.held=False;self.turn();self.turn();self.assertEqual(self.chosen,[2])

    def test_held_key_repeated_by_xwayland_is_ignored(self):
        self.s.show(first=True)
        self.assertTrue(self.s.key(None,NS(keyval=Gdk.KEY_Tab,state=0)));self.assertEqual(self.s.selected,1)

if __name__=='__main__':unittest.main()
