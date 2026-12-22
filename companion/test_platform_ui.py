"""Panel geometry is scoped to Xfce and to its session bus owner."""
from contextlib import nullcontext
import os
import unittest
from unittest.mock import Mock, patch

import atspi_target
import platform_ui


class PanelButtonTests(unittest.TestCase):
    def test_gnome_never_opens_the_accessibility_desktop(self):
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='zorin:GNOME'), \
                patch.object(atspi_target, 'xfce_panel') as panel:
            self.assertIsNone(platform_ui.panel_button('Quick settings'))
            panel.assert_not_called()

    def test_xfce_uses_only_the_panel(self):
        panel, button = Mock(), Mock()
        panel.get_name.return_value = 'xfce4-panel'
        panel.get_child_count.return_value = 2
        panel.get_child_at_index.side_effect = [None, button]
        button.get_name.return_value = 'Start'
        button.get_role.return_value = platform_ui.Atspi.Role.PUSH_BUTTON
        button.get_component_iface.return_value.get_extents.return_value = Mock(x=5, y=10, width=45, height=30)
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='XFCE'), \
                patch.object(atspi_target, 'xfce_panel', return_value=nullcontext(panel)):
            self.assertEqual(platform_ui.panel_button('Start'), (5, 10, 45, 30))

    def test_only_session_bus_owner_is_accepted_and_bus_is_closed(self):
        with patch.object(atspi_target.Gio, 'bus_get_sync'), \
                patch.object(atspi_target, '_call', return_value=(42,)) as call, \
                patch.object(atspi_target, 'connect') as connect, \
                patch.object(atspi_target, 'applications', return_value=iter([])) as apps:
            with atspi_target.xfce_panel() as panel:
                self.assertIsNone(panel)
            self.assertEqual(call.call_args.args[-1].unpack(), ('org.xfce.Panel',))
            matches = apps.call_args.args[1]
            self.assertFalse(matches(41))
            self.assertTrue(matches(42))
            connect.return_value.close_sync.assert_called_once()
