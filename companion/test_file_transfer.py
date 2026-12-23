import contextlib
import ctypes
import errno
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
import file_transfer as ft


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/'source';self.dest=self.root/'dest'
        self.source.mkdir();self.dest.mkdir()

    def job(self,names,cut=False,decide=lambda data:'keep-both'):
        events=[]
        def notify(data):
            events.append(data)
            if data['state'] in ('conflict','error'):
                answer=decide(data)
                if answer=='cancel':job.cancel()
                else:job.respond(data['problem']['id'],answer)
        job=ft.Transfer([self.source/n for n in names],self.dest,cut,notify)
        job.run();self.assertFalse(job.active);self.assertFalse(list(self.dest.rglob('.zorin11-transfer-*')))
        return job,events

    def test_keep_both_replace_and_skip_do_not_change_unselected_files(self):
        for choice in ('keep-both','replace','skip'):
            (self.source/'item.txt').write_text('new');(self.dest/'item.txt').write_text('old')
            job,_=self.job(['item.txt'],decide=lambda _,c=choice:c)
            self.assertEqual(job.state,'completed')
            self.assertEqual((self.dest/'item.txt').read_text(),'new' if choice=='replace' else 'old')
            self.assertEqual((self.source/'item.txt').read_text(),'new')
        self.assertEqual((self.dest/'item - Copy.txt').read_text(),'new')

    def test_move_merge_keeps_skipped_sources_and_unrelated_destination_files(self):
        (self.source/'folder').mkdir();(self.dest/'folder').mkdir()
        (self.source/'folder/a').write_text('A');(self.source/'folder/b').write_text('B')
        (self.dest/'folder/b').write_text('old');(self.dest/'folder/unrelated').write_text('keep')
        job,_=self.job(['folder'],True,lambda d:'merge' if d['problem']['source']['kind']=='folder' else 'skip')
        self.assertEqual(job.state,'completed');self.assertFalse((self.source/'folder/a').exists())
        self.assertTrue((self.source/'folder/b').exists());self.assertEqual((self.dest/'folder/b').read_text(),'old')
        self.assertEqual((self.dest/'folder/unrelated').read_text(),'keep')

    def test_cancel_mid_file_removes_staging_and_keeps_move_source(self):
        path=self.source/'large';path.write_bytes(b'x'*(5*1024*1024))
        job=ft.Transfer([path],self.dest,True)
        original=job.checkpoint
        def checkpoint():
            if job.done_bytes>=1024*1024:job.cancel()
            original()
        job.rename_item=lambda *_:False  # As between two drives, where a move has to copy.
        job.checkpoint=checkpoint;job.run()
        self.assertEqual(job.state,'cancelled');self.assertTrue(path.exists())
        self.assertEqual(list(self.dest.iterdir()),[]);self.assertEqual(job.done_bytes,0)

    def test_cancel_conflict_does_not_replace_existing_file(self):
        (self.source/'a').write_text('new');(self.dest/'a').write_text('keep')
        job,_=self.job(['a'],True,lambda _:'cancel')
        self.assertEqual(job.state,'cancelled');self.assertEqual((self.dest/'a').read_text(),'keep')
        self.assertTrue((self.source/'a').exists())

    def test_no_replace_option_for_same_file_or_file_folder_mismatch(self):
        (self.source/'a').write_text('new');(self.dest/'a').mkdir()
        job,events=self.job(['a'])
        self.assertNotIn('replace',next(d['problem']['choices'] for d in events if d['state']=='conflict'))
        self.assertTrue((self.dest/'a').is_dir());self.assertEqual((self.dest/'a - Copy').read_text(),'new')
        job=ft.Transfer([self.source/'a'],self.source,True);job.run()
        self.assertEqual(job.skipped,1);self.assertTrue((self.source/'a').exists())

    def test_folders_without_atomic_rename_still_take_files(self):
        # Network folders and some drives answer EINVAL to renameat2's no-replace flag.
        class Libc:
            def renameat2(self,*_):ctypes.set_errno(errno.EINVAL);return -1
        for links in (True,False):
            for cut in (False,True):
                with self.subTest(links=links,cut=cut):
                    for folder in (self.source,self.dest):shutil.rmtree(folder);folder.mkdir()
                    (self.source/'a').write_text('new');(self.source/'d').mkdir();(self.source/'d/b').write_text('inner')
                    (self.source/'l').symlink_to('a');(self.source/'c').write_text('new');(self.dest/'c').write_text('old')
                    refused=patch.object(ft.os,'link',side_effect=PermissionError(errno.EPERM,'no links'))
                    with patch.object(ft.ctypes,'CDLL',return_value=Libc()),(contextlib.nullcontext() if links else refused):
                        job,_=self.job(['a','d','l','c'],cut)
                    self.assertEqual((job.state,job.skipped),('completed',0))
                    self.assertEqual((self.dest/'a').read_text()+(self.dest/'d/b').read_text(),'newinner')
                    self.assertEqual(((self.dest/'c').read_text(),(self.dest/'c - Copy').read_text(),os.readlink(self.dest/'l')),('old','new','a'))
                    self.assertEqual((self.source/'a').exists(),not cut)

    def test_folders_move_where_a_name_is_never_taken_over(self):
        # Some servers refuse a rename even over the empty folder that was just made for it.
        (self.source/'d/e').mkdir(parents=True);(self.source/'d/e/f').write_text('deep');inode=(self.source/'d/e/f').stat().st_ino
        (self.dest/'taken').mkdir();(self.source/'taken').mkdir();(self.source/'taken/a').write_text('new');rename=os.rename
        def refuse(source,target,**options):
            if os.path.lexists(target):raise FileExistsError(errno.EEXIST,'File exists',str(target))
            rename(source,target,**options)
        with patch.object(ft,'publish_new',ft.publish_plain),patch.object(ft.os,'rename',refuse):job,_=self.job(['d','taken'],True)
        self.assertEqual((job.state,job.skipped,job.done_items),('completed',0,job.total_items))
        self.assertEqual((self.dest/'d/e/f').stat().st_ino,inode);self.assertEqual((self.dest/'taken - Copy/a').read_text(),'new')
        self.assertFalse(list(self.source.iterdir()));self.assertFalse(list((self.dest/'taken').iterdir()))

    def test_a_name_that_is_taken_but_not_shown_is_asked_about_once(self):
        (self.source/'d').mkdir();(self.source/'d/a').write_text('inner');(self.source/'a').write_text('new');questions=[]
        taken=FileExistsError(errno.EEXIST,'File exists')
        def decide(data):questions.append(data['state']);return 'skip'
        with patch.object(ft,'publish_new',side_effect=taken),patch.object(ft.Path,'mkdir',side_effect=taken):
            job,_=self.job(['a','d'],True,decide)
        self.assertEqual((job.state,job.skipped,questions),('completed',2,['error','error']))
        self.assertEqual((self.source/'a').read_text()+(self.source/'d/a').read_text(),'newinner')

    def test_links_move_after_their_target_did(self):
        (self.source/'a').write_text('x');(self.source/'l').symlink_to('a');(self.dest/'l').write_text('old')
        job,_=self.job(['a','l'],True)
        self.assertEqual((job.state,job.skipped),('completed',0));self.assertFalse(list(self.source.iterdir()))
        self.assertEqual((os.readlink(self.dest/'l - Copy'),(self.dest/'l').read_text()),('a','old'))

    def test_moving_within_a_drive_renames(self):
        (self.source/'d/e').mkdir(parents=True);(self.source/'d/e/f').write_text('deep');(self.source/'a').write_text('new')
        (self.dest/'a').write_text('old');inode=(self.source/'d/e/f').stat().st_ino,(self.source/'a').stat().st_ino
        with patch.object(ft.Transfer,'_copy_file',side_effect=AssertionError('copied')):job,_=self.job(['d','a'],True,lambda _:'replace')
        self.assertEqual((job.state,job.done_items,job.done_bytes),('completed',job.total_items,job.total_bytes))
        self.assertEqual(inode,((self.dest/'d/e/f').stat().st_ino,(self.dest/'a').stat().st_ino))
        self.assertFalse(list(self.source.iterdir()))

    def test_atomic_publication_rechecks_a_late_collision(self):
        (self.source/'a').write_text('new');original=ft.publish_new;first=[True]
        def race(source,target):
            if first[0]:first[0]=False;target.write_text('arrived during copy')
            return original(source,target)
        with patch.object(ft,'publish_new',side_effect=race):job,events=self.job(['a'])
        self.assertEqual(job.state,'completed');self.assertEqual((self.dest/'a').read_text(),'arrived during copy')
        self.assertEqual((self.dest/'a - Copy').read_text(),'new')

    def test_changed_destination_requires_new_decision(self):
        (self.source/'a').write_text('new');(self.dest/'a').write_text('old');questions=[]
        def decide(data):
            questions.append(data['problem']['id'])
            if len(questions)==1:(self.dest/'a').write_text('changed while deciding')
            return 'replace' if len(questions)==1 else 'skip'
        job,_=self.job(['a'],decide=decide)
        self.assertEqual(len(questions),2);self.assertEqual((self.dest/'a').read_text(),'changed while deciding')

    def test_error_retry_and_skip_preserve_source(self):
        (self.source/'a').write_text('new');original=ft.publish_new;calls=[0]
        def fail_once(source,target):
            calls[0]+=1
            if calls[0]==1:raise PermissionError('Test destination is read-only')
            original(source,target)
        with patch.object(ft,'publish_new',side_effect=fail_once):job,_=self.job(['a'],True,lambda _:'retry')
        self.assertEqual(job.state,'completed');self.assertEqual(job.done_bytes,3)
        self.assertFalse((self.source/'a').exists())
        (self.source/'b').write_text('keep')
        with patch.object(ft,'publish_new',side_effect=OSError(errno.ENOSPC,'Disk full')):job,_=self.job(['b'],True,lambda _:'skip')
        self.assertEqual(job.skipped,1);self.assertTrue((self.source/'b').exists());self.assertFalse((self.dest/'b').exists())

    def test_symlinks_are_copied_without_following_and_self_copy_is_rejected(self):
        (self.source/'a').symlink_to('/etc/passwd')
        job,_=self.job(['a']);self.assertEqual(os.readlink(self.dest/'a'),'/etc/passwd')
        job=ft.Transfer([self.source],self.source);job.run();self.assertEqual(job.state,'failed')
        os.mkfifo(self.source/'pipe');job=ft.Transfer([self.source/'pipe'],self.dest);job.run()
        self.assertEqual(job.state,'failed')

    def test_pause_resume_and_apply_to_remaining_conflicts(self):
        for name in ('a','b'):(self.source/name).write_text('new');(self.dest/name).write_text('old')
        questions=[];job=ft.Transfer([self.source/'a',self.source/'b'],self.dest)
        def notify(data):
            if data['state']=='conflict':
                questions.append(data['problem']['id']);job.respond(data['problem']['id'],'skip',True)
        job.notify=notify;job.pause(True);job.start()
        self.assertEqual(job.done_bytes,0);job.pause(False);job.thread.join(5)
        self.assertFalse(job.thread.is_alive());self.assertEqual(len(questions),1);self.assertEqual(job.skipped,2)

    def test_source_changes_and_metadata_failure_do_not_publish_partial_content(self):
        source=self.source/'a';source.write_text('original');copystat=ft.shutil.copystat
        refused=patch.object(ft.Transfer,'rename_item',return_value=False);refused.start();self.addCleanup(refused.stop)  # A move that has to copy.
        def changed(src,dst,**kwargs):
            source.write_text('changed while copying');return copystat(src,dst,**kwargs)
        with patch.object(ft.shutil,'copystat',side_effect=changed):job,_=self.job(['a'],True,lambda _:'skip')
        self.assertEqual(source.read_text(),'changed while copying');self.assertFalse((self.dest/'a').exists())
        self.assertEqual(job.done_bytes,0)
        with patch.object(ft.shutil,'copystat',side_effect=PermissionError('Metadata unavailable')):
            job,_=self.job(['a'],True,lambda _:'skip')
        self.assertEqual(job.done_bytes,0);self.assertFalse((self.dest/'a').exists())

    def test_changed_destination_parent_is_not_followed(self):
        source=self.source/'a';source.write_text('new')
        outside=self.root/'outside';outside.mkdir();(self.dest/'linked').symlink_to(outside,target_is_directory=True)
        job=ft.Transfer([source],self.dest)
        with self.assertRaises(ValueError):job.copy_file(source,self.dest/'linked/a',None,'new')
        self.assertEqual(list(outside.iterdir()),[])


if __name__=='__main__':unittest.main()
