"""Monitor changes, stale compositor replies and Task View resizing."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
from app import Hub
from taskview import card_layout, TaskView
from gi.repository import Gtk


class PanelPlacementTests(unittest.TestCase):
    @patch('app.is_gnome', return_value=True)
    @patch('app.Gdk.Display.get_default')
    def test_source_panel_on_left_and_disconnected_fallback(self, get_display, _):
        display=get_display.return_value
        monitor=display.get_monitor_at_point.return_value
        monitor.get_geometry.return_value=NS(x=-1280,y=0,width=1280,height=800)
        args=['--toggle-start','--start-area','-1280','0','1280','750']
        area=Hub.start_area(args)
        self.assertEqual((area.x,area.width,area.height),(-1280,1280,750))
        monitor.get_geometry.return_value=NS(x=0,y=0,width=1920,height=1080)
        for invalid in (args, args[:-1], args+['x'], args[:-1]+['0'], args[:-1]+['bad']):
            self.assertIsNone(Hub.start_area(invalid))
        hub=NS(primary_point=(-1279,1))
        self.assertIs(Hub.monitor_geometry(hub,True),display.get_primary_monitor().get_workarea())

    @patch('display_details.layout_rows',return_value=[{'scale':1.25}])
    def test_newest_layout_wins_and_dbus_failure_falls_back(self, _):
        bus=Mock()
        hub=NS(display_revision=0,get_dbus_connection=lambda:bus,surfaces={})
        Hub.refresh_displays(hub)
        previous=bus.call.call_args.args[-1]
        Hub.refresh_displays(hub)
        newest=bus.call.call_args.args[-1]
        bus.call_finish.return_value.unpack.return_value=(1, [], [(100,200,1.25,0,True)])
        newest(bus,object())
        previous(bus,object())
        self.assertEqual(bus.call_finish.call_count,1)
        self.assertEqual(hub.primary_point,(101,201))
        self.assertEqual(hub.display_rows,[{'scale':1.25}])
        bus.call_finish.side_effect=ValueError('display waking')
        Hub.refresh_displays(hub)
        bus.call.call_args.args[-1](bus,object())
        self.assertIsNone(hub.primary_point)
        self.assertEqual(hub.display_rows,[])
        bus.call_sync.assert_not_called()

    def test_filter_enlarges_visible_cards_and_restores_grid(self):
        self.assertEqual(card_layout(1480,920,1),(1,480,260))
        self.assertEqual(card_layout(1480,920,2),(2,400,240))
        self.assertEqual(card_layout(1480,920,7),(4,230,136))
        self.assertEqual(card_layout(500,650,2)[0],1)
        child=NS(get_child_visible=lambda:True,preview_title=Mock(),preview_image=Mock(),xid=1)
        flow=Mock()
        flow.get_children.return_value=[child]
        view=NS(width=1480,height=920,m=NS(flow=flow,preview_cache={}))
        TaskView.size_cards(view,1)
        flow.set_halign.assert_called_with(Gtk.Align.CENTER)
        self.assertEqual(child.preview_size,(480,260))
        TaskView.size_cards(view,7)
        flow.set_halign.assert_called_with(Gtk.Align.FILL)
        self.assertEqual(child.preview_size,(230,136))
