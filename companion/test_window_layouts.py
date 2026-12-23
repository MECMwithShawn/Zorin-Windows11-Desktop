import unittest,tempfile,json
from pathlib import Path
from window_layouts import encode,decode,repair
from saved_groups import Recipes,validate

OUTPUTS=[dict(index=0,model='Laptop',manufacturer='A',primary=True,area=[400,900,1600,1000]),dict(index=1,model='Dell',manufacturer='B',primary=False,area=[0,0,2400,900])]
def member(rect=(50,20,800,700)):
    return dict(app='one.desktop',**{'class':'One'},state='normal',**encode(rect,OUTPUTS))
class LayoutTests(unittest.TestCase):
    def test_geometry_round_trip_and_scale_and_reordered_outputs(self):
        for rect in [(50,20,800,700),(500,980,800,700)]:
            r=member(rect)
            self.assertEqual(decode(r,list(reversed(OUTPUTS))),rect)
        r=member();changed=[dict(OUTPUTS[1],area=[100,0,1200,450])]
        self.assertEqual(decode(r,changed),(125,10,400,350))
    def test_oversized_window_is_contained_on_present_monitor(self):
        laptop=OUTPUTS[0]
        r=dict(member(),monitor=laptop,rect=[-.4,-.02,2,1.7])
        self.assertEqual(decode(r,OUTPUTS),tuple(laptop['area']))

    def test_layouts_from_older_versions_at_200_percent(self):
        def output(index,area,**extra):return dict(index=index,model='4K',manufacturer='A',primary=index==0,area=area,**extra)
        areas=[[0,0,1920,1032],[1920,0,1920,1080]];old=[output(i,a) for i,a in enumerate(areas)]
        now=[output(i,a,scale=2) for i,a in enumerate(areas)]
        def saved(rects,outputs):return [dict(state='normal',**encode(r,outputs)) for r in rects]
        # Both halves of the first display and the left half of the second, in screen pixels.
        layout=saved([(0,0,1920,2064),(1920,0,1920,2064),(3840,0,1920,2160)],old)
        self.assertEqual([decode(r,now) for r in repair(layout,now)],[(0,0,960,1032),(960,0,960,1032),(1920,0,960,1080)])
        self.assertIs(repair(layout,old),layout)  # Nothing changes at 100%.
        halves=saved([(0,0,960,1032),(960,0,960,1032)],now)
        self.assertIs(repair(halves,now),halves)  # Saved by this version.
        full_hd=saved([(0,0,960,1032),(960,0,960,1032)],old)
        self.assertIs(repair(full_hd,now),full_hd)  # Saved at 100% on a display of the same size.
        other=saved([(0,0,3840,2064)],[output(0,[0,0,3840,2064])])
        self.assertIs(repair(other,now),other)  # Saved at 100% on this display.

    def test_missing_display_fits_to_remaining_display(self):
        rect=decode(member(),OUTPUTS[:1]);x,y,w,h=rect;a,b,c,d=OUTPUTS[0]['area']
        self.assertTrue(a<=x and b<=y and x+w<=a+c and y+h<=b+d)
    def test_persistence_and_legacy_groups(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'layouts.json';r=Recipes(p);ident=r.put([member() for _ in range(12)],name='Desk',kind='layout')
            loaded=Recipes(p);self.assertEqual(len(loaded.groups[0]['members']),12)
            loaded.rename(ident,'Work');self.assertEqual(Recipes(p).groups[0]['name'],'Work')
            loaded.remove(ident);self.assertFalse(Recipes(p).groups)

    def test_same_windows_can_be_saved_with_both_display_scopes(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Recipes(Path(folder) / 'layouts.json')
            members = [member()]
            all_displays = store.put(members, kind='layout', name='All displays')
            store.set_startup(all_displays)
            one_display = store.put(members, kind='layout', name='Dell', display_only=True)

            self.assertNotEqual(all_displays, one_display)
            reloaded = Recipes(store.path)
            recipes = {recipe['id']: recipe for recipe in reloaded.groups}
            self.assertEqual(recipes[all_displays]['name'], 'All displays')
            self.assertTrue(recipes[one_display]['display_only'])
            self.assertEqual(reloaded.data['startup_layout'], all_displays)

    def test_invalid_monitor_and_state_do_not_get_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Recipes(Path(folder)/'layout.json')
            for bad in [dict(member(),monitor={}),dict(member(),state='execute'),dict(member(),rect=[float('inf'),0,1,1])]:
                with self.assertRaises(ValueError):store.put([bad],kind='layout')
            self.assertFalse(store.path.exists())
if __name__=='__main__':unittest.main()
