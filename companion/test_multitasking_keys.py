"""Task View edits must consume Escape before the containing window closes."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gdk, GLib
from multitasking import Multitasking
from taskview import TaskView
from windowing import Windows

class KeyboardPolishTests(unittest.TestCase):
    def setUp(self):
        self.text='';self.name='Draft';self.saved=[];self.focus=None
        self.entry=NS(set_text=lambda value:setattr(self,'name',value))
        self.search=NS(get_text=lambda:self.text,set_text=lambda value:setattr(self,'text',value),
                       grab_focus=self.focus_search,select_region=Mock())
        self.view=TaskView.__new__(TaskView)
        self.view.search=self.search;self.view.menu=None;self.view.editing=True
        self.view.rename_entries=[(self.entry,{'name':'Desktop 1'})];self.view.filter=Mock()
        self.win=NS(get_focus=lambda:self.focus,get_title=lambda:'Task view')
        self.view.win=self.win;self.view.alive=lambda:True
        self.m=NS(task_view=self.view,close=Mock())
    def focus_search(self):
        # Simulate the existing focus-out rename callback.
        if self.focus is self.entry and self.name!='Desktop 1':self.saved.append(self.name)
        self.focus=self.search
    def key(self,key,state=0):return Multitasking.key(self.m,self.win,NS(keyval=key,state=state))
    def test_escape_cancels_rename_before_focus_out(self):
        self.focus=self.entry
        self.assertTrue(self.key(Gdk.KEY_Escape))
        self.assertEqual(self.name,'Desktop 1');self.assertEqual(self.saved,[])
        self.assertIs(self.focus,self.search);self.assertFalse(self.view.editing)
        self.m.close.assert_not_called()
    def test_search_escape_clears_then_closes(self):
        self.text='Browser';self.focus=self.search
        self.assertTrue(self.key(Gdk.KEY_Escape));self.assertEqual(self.text,'')
        self.m.close.assert_not_called();self.view.filter.assert_called_once()
        self.assertTrue(self.key(Gdk.KEY_Escape));self.m.close.assert_called_once()
    def test_ctrl_f_focuses_and_selects_search(self):
        self.assertTrue(self.key(Gdk.KEY_f,Gdk.ModifierType.CONTROL_MASK))
        self.assertIs(self.focus,self.search);self.search.select_region.assert_called_once_with(0,-1)
        self.assertFalse(self.key(Gdk.KEY_f));self.m.close.assert_not_called()
    def test_escape_dismisses_menu_before_search_or_panel(self):
        self.view.menu=Mock();self.text='Browser'
        self.assertTrue(self.key(Gdk.KEY_Escape));self.view.menu.popdown.assert_called_once()
        self.assertEqual(self.text,'Browser');self.m.close.assert_not_called()
    def test_layout_number_skips_disabled_zones(self):
        first=Mock();first.get_sensitive.return_value=False
        second=Mock();second.get_sensitive.return_value=True
        self.m.task_view=None;self.m.layout_buttons=[[first,second]];self.win.get_title=lambda:'Snap layouts'
        self.assertTrue(self.key(Gdk.KEY_1));first.grab_focus.assert_not_called();second.grab_focus.assert_called_once()
        second.get_sensitive.return_value=False;second.grab_focus.reset_mock()
        self.assertTrue(self.key(Gdk.KEY_1));second.grab_focus.assert_not_called()

def window(xid,minimized=False,desktop=0):
    return NS(get_xid=lambda:xid,is_minimized=lambda:minimized,is_in_viewport=lambda here:desktop==here)

class FocusTests(unittest.TestCase):
    """Closing a panel must not pull up a minimized window or another desktop."""
    def windows(self,rows,focused=None):
        w=Windows.__new__(Windows);w.mru=[];w.activate=Mock()
        w.screen=NS(force_update=lambda:None,get_active_window=lambda:focused,get_active_workspace=lambda:0)
        w.eligible=lambda x:x is not None;w.windows=lambda:rows
        w.get=lambda xid:next((r for r in rows if r.get_xid()==xid),None)
        return w
    def test_only_a_window_in_view_counts_as_active(self):
        rows=[window(1,minimized=True),window(2,desktop=1),window(3)]
        self.assertEqual(self.windows(rows).active().get_xid(),3)
        self.assertIsNone(self.windows(rows[:2]).active())
        focused=self.windows(rows,window(2,desktop=1));self.assertEqual(focused.active().get_xid(),2)
        self.assertEqual(focused.mru,[2])
    def test_close_returns_only_to_a_window_in_view(self):
        rows=[window(1,minimized=True),window(2,desktop=1),window(3)]
        for origin,expected in ((1,0),(2,0),(3,1),(None,0)):
            m=NS(generation=0,clear_preview=Mock(),window=None,origin=origin,windows=self.windows(rows))
            Multitasking.close(m);self.assertEqual(m.windows.activate.call_count,expected)
    def test_failed_task_view_leaves_nothing_open(self):
        m=NS(window=None,close=Mock())
        with patch('taskview.TaskView',side_effect=TypeError('icon')),self.assertRaises(TypeError):Multitasking.show_tasks(m)
        m.close.assert_called_once_with(False)

class TitleTests(unittest.TestCase):
    def test_changed_title_keeps_its_card(self):
        text='Song 1';shown=Mock();shown.get_text.side_effect=lambda:text;card=Mock()
        child=NS(xid=1,status='Desktop 1 · Player',get_child=lambda:card,preview_title=shown)
        view=TaskView.__new__(TaskView);view.alive=lambda:True;view.editing=False;view.hold_focus=lambda:False
        view.d=NS(busy=False);view.revision='same';view.fingerprint=lambda:'same';view.render=Mock();view.filter=Mock()
        view.search=NS(get_text=lambda:'song')
        view.m=NS(windows=NS(screen=NS(get_windows=lambda:[NS(get_xid=lambda:1,get_name=lambda:'Song 2')])),flow=NS(get_children=lambda:[child]))
        self.assertTrue(view.refresh())
        view.render.assert_not_called();shown.set_text.assert_called_once_with('Song 2');view.filter.assert_called_once()
        self.assertEqual(child.search_text,'song 2 desktop 1 · player')
        # A Shell that is busy for a moment must not stop the updates.
        view.fingerprint=Mock(side_effect=GLib.Error('Timeout was reached'));self.assertTrue(view.refresh())
        view.fingerprint=lambda:'same';self.assertTrue(view.refresh());view.render.assert_called_once()

if __name__=='__main__':unittest.main()
