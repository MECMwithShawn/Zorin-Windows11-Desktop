"""Appearance input stays within the small set of supported values."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'companion'))
import ax_surface


class SurfaceTests(unittest.TestCase):
    def test_no_automatic_overrides_or_arbitrary_styles(self):
        for bad in ({}, {'--unknown':'url(test)'}, {'--accent':'#333333; color: red'},
                    {'--ax-radius':100}, {'--ax-panel':'rgba(0,0,0,1);display:none'}):
            self.assertEqual(ax_surface.stylesheet(bad), '')

    def test_explicit_customization(self):
        css = ax_surface.stylesheet({'--accent':'#7788ff', '--ax-panel':'rgba(0, 5, 8, 0.9)',
                                     '--ax-blur':'15px', '--ax-speed':'130ms'})
        for name in ['#7788ff', 'rgba(0, 5, 8, 0.9)', '15px', '130ms', 'prefers-reduced-motion']:
            self.assertIn(name, css)
