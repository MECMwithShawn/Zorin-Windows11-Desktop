import json
import tempfile
import unittest
from pathlib import Path
from saved_groups import Recipes,validate,identify,matches_member
from types import SimpleNamespace
from unittest.mock import patch


def members():return [dict(app='one.desktop',**{'class':'One'},rect=[0,0,.5,1]),dict(app='two.desktop',**{'class':'Two'},rect=[.5,0,.5,1])]


class RecipeTests(unittest.TestCase):
    def test_wayland_app_identity_overrides_shared_or_changed_classes(self):
        member=dict(app='one.desktop',**{'class':'Electron'})
        one=SimpleNamespace(get_application_id=lambda:'one.desktop',get_class_group_name=lambda:'NewWaylandClass')
        wrong=SimpleNamespace(get_application_id=lambda:'two.desktop',get_class_group_name=lambda:'Electron')
        self.assertEqual(identify(one,{'one.desktop':object()}),'one.desktop')
        self.assertTrue(matches_member(one,member))
        self.assertFalse(matches_member(wrong,member))
        self.assertFalse(matches_member(SimpleNamespace(get_application_id=lambda:'hidden.desktop'),member))

    def test_x11_and_unidentified_clients_keep_class_fallback(self):
        member=dict(app='one.desktop',**{'class':'Electron'})
        old=SimpleNamespace(get_class_group_name=lambda:'electron')
        unknown=SimpleNamespace(get_application_id=lambda:'',get_class_group_name=lambda:'Electron')
        self.assertTrue(matches_member(old,member))
        self.assertTrue(matches_member(unknown,member))
        self.assertFalse(matches_member(old,dict(member,**{'class':'Other'})))

    def test_restart_rename_update_and_remove_without_window_ids(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'snap-groups.json';store=Recipes(path)
            ident=store.put(members(),name='Work')
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            store=Recipes(path);self.assertEqual(store.groups[0]['id'],ident)
            self.assertEqual(store.put(members()),ident)
            store.rename(ident,'Writing');self.assertEqual(Recipes(path).groups[0]['name'],'Writing')
            changed=members();changed[0]['rect']=[0,0,.6,1];changed[1]['rect']=[.6,0,.4,1]
            store.put(changed,ident=ident);self.assertEqual(len(store.groups),1)
            self.assertNotIn('xid',path.read_text());self.assertNotIn('command',path.read_text())
            store.remove(ident);self.assertEqual(Recipes(path).groups,[])

    def test_invalid_geometry_launcher_and_schema_are_rejected(self):
        for field,value in [('app','../../bad.desktop'),('rect',[0,0,float('nan'),1]),('rect',[0,0,4,1]),('class','')]:
            data={'version':1,'groups':[dict(id='a'*32,name='Test',members=members())]}
            data['groups'][0]['members'][0][field]=value
            with self.assertRaises(ValueError):validate(data)
        with self.assertRaises(ValueError):validate({'version':2,'groups':[]})

    def test_full_list_drops_the_oldest_unasked_group_only(self):
        apps={i:SimpleNamespace(get_display_name=lambda n=n:n) for i,n in (('one.desktop','One'),('two.desktop','Two'))}
        def group(i):
            rows=members();rows[0]['rect']=[0,0,(i+1)/100,1];return rows
        with tempfile.TemporaryDirectory() as root,patch('saved_groups.catalog',return_value=apps):
            store=Recipes(Path(root)/'snap-groups.json')
            named=store.put(group(0),name='Work')
            kept=store.put(group(1),name='One + Two')  # Saved by the user under the name Snap Assist would give.
            renamed=store.put(group(2),name='One + Two',automatic=True);store.rename(renamed,'Writing')
            layout=store.put([dict(app='one.desktop',**{'class':'One'},state='normal',rect=[0,0,1,1],
                                   monitor=dict(index=0,model='',manufacturer='',area=[0,0,9,9]))],name='Desk',kind='layout')
            oldest=store.put(group(3),name='One + Two',automatic=True)
            old_format=store.put(group(4),name='One + Two',automatic=True);old_named=store.put(group(5),name='Mine',automatic=True)
            for g in store.groups:
                if g['id'] in (old_format,old_named):del g['automatic']
            for i in range(6,39):store.put(group(i),name='One + Two',automatic=True)
            self.assertEqual(len(store.groups),40)
            store.put(group(50),name='One + Two',automatic=True);ids={g['id'] for g in store.groups}
            self.assertNotIn(oldest,ids);self.assertIn(old_format,ids)
            for i in range(51,90):store.put(group(i),name='One + Two',automatic=True)
            ids={g['id'] for g in store.groups};self.assertEqual(len(ids),40)
            self.assertNotIn(old_format,ids);self.assertLessEqual({named,kept,renamed,layout,old_named},ids)
            # Snapping a group again does not turn the user's group into an unasked one.
            store.put(group(1),ident=kept,automatic=True);self.assertFalse(store.groups[0]['automatic'])
            for g in store.groups:
                if g.get('kind')!='layout':g['automatic']=False
            with self.assertRaisesRegex(ValueError,'full'):store.put(group(95),automatic=True)

    def test_corrupt_original_is_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'snap-groups.json';path.write_text('{broken')
            store=Recipes(path);self.assertTrue(store.error)
            with self.assertRaises(ValueError):store.put(members())
            self.assertEqual(path.read_text(),'{broken')


if __name__=='__main__':unittest.main()
