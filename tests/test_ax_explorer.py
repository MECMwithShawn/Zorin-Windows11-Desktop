from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'companion'))
import ax_explorer_model as files


def entry(path):
    return files.Entry(path, files.identity(path.lstat()))


class ExplorerToolsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src, self.dst = self.root / 'left', self.root / 'right'
        self.src.mkdir()
        self.dst.mkdir()
        self.prefs = self.root / 'state/prefs.json'
        self.item = self.src / 'Résumé.txt'
        self.item.write_text('Notes')
        self.target = self.dst / self.item.name

    def test_copy_preserves_source_and_detects_later_edit(self):
        op = files.perform('Copy', entry(self.item), self.target)
        self.assertEqual(self.item.read_bytes(), self.target.read_bytes())
        self.target.write_text('Later edit')
        with self.assertRaises(ValueError):
            files.undo(op)
        self.assertEqual(self.target.read_text(), 'Later edit')

    def test_copy_undo_requires_existing_unchanged_source(self):
        op = files.perform('Copy', entry(self.item), self.target)
        self.item.unlink()
        with self.assertRaises(FileNotFoundError):
            files.undo(op)
        self.assertEqual(self.target.read_text(), 'Notes')

    def test_nested_copy_checks_descendants(self):
        other = self.dst / 'left'
        op = files.perform('Copy', entry(self.src), other)
        child = other / self.item.name
        self.assertEqual(child.read_text(), 'Notes')
        child.write_text('Later')
        with self.assertRaises(ValueError):
            files.undo(op)

    def test_move_and_undo_never_replace_existing(self):
        op = files.perform('Move', entry(self.item), self.target)
        self.assertFalse(self.item.exists())
        self.item.write_text('Keep this')
        with self.assertRaises(FileExistsError):
            files.undo(op)
        self.assertEqual(self.item.read_text(), 'Keep this')
        self.item.unlink()
        files.undo(op)
        self.assertEqual(self.item.read_text(), 'Notes')
        self.assertFalse(self.target.exists())

    def test_symlinks_and_special_files_excluded(self):
        pointer = self.src / 'link'
        pointer.symlink_to(self.item)
        fifo = self.src / 'pipe'
        os.mkfifo(fifo)
        for item in (pointer, fifo, self.src):
            with self.subTest(item=item), self.assertRaises(ValueError):
                files.perform('Copy', entry(item), self.dst / item.name)
        self.assertFalse(list(self.dst.iterdir()))

    def test_stale_source_and_recursion_rejected(self):
        selected = entry(self.item)
        self.item.write_text('Updated')
        with self.assertRaises(ValueError):
            files.perform('Move', selected, self.target)
        with self.assertRaises(ValueError):
            files.perform('Copy', entry(self.src), self.src / 'nested')

    def test_atomic_publish_handles_new_conflict(self):
        publish = files.file_transfer.publish_new
        def conflict(src, dst):
            if dst == self.target:
                self.target.write_text('Race')
            publish(src, dst)
        with patch.object(files.file_transfer, 'publish_new', side_effect=conflict):
            with self.assertRaises(FileExistsError):
                files.perform('Copy', entry(self.item), self.target)
        self.assertEqual(self.target.read_text(), 'Race')
        self.assertEqual(self.item.read_text(), 'Notes')
        self.assertEqual(list(self.dst.iterdir()), [self.target])

    def test_rename_preview_and_preflight_all(self):
        second = self.src / 'Other.txt'
        second.write_text('Second')
        plan = files.rename_plan([entry(self.item), entry(second)], '21-', '.txt', '.md')
        self.assertEqual([d.name for _, d in plan], ['21-Résumé.md', '21-Other.md'])
        self.assertTrue(second.exists())
        plan[1][1].write_text('Conflict')
        done, error = files.batch('Rename', plan)
        self.assertTrue(error)
        self.assertFalse(done)
        self.assertTrue(self.item.exists())
        plan[1][1].unlink()
        done, error = files.batch('Rename', plan)
        self.assertFalse(error)
        self.assertEqual(len(done), 2)
        for op in reversed(done):
            files.undo(op)
        self.assertTrue(second.exists())
        self.assertTrue(self.item.exists())

    def test_rename_rejects_invalid_and_duplicate_names(self):
        other = self.src / 'A.txt'
        other.write_text('')
        for find, repl in [('Résumé.txt', '..'), ('Résumé', '../q'), ('a', 'b'), ('Résumé', 'a' * 255)]:
            with self.assertRaises(ValueError):
                files.rename_plan([entry(self.item)], '', find, repl)
        third = self.src / 'AA.txt'
        third.touch()
        with self.assertRaises(ValueError):
            files.rename_plan([entry(other), entry(third)], '', 'A', '')

    def test_partial_move_keeps_undo_data(self):
        other = self.src / 'Other'
        other.touch()
        perform = files.perform
        def partial(action, item, dst):
            if item.path == other:
                raise OSError('Simulated I/O error')
            return perform(action, item, dst)
        with patch.object(files, 'perform', side_effect=partial):
            done, error = files.batch('Move', [(entry(self.item), self.target), (entry(other), self.dst / 'Other')])
        self.assertIn('Simulated', error)
        self.assertEqual(len(done), 1)
        files.undo(done[0])
        self.assertTrue(self.item.exists())

    def test_views_and_colors_private(self):
        files.save('views', [self.src], dict(hidden=True, sort='Size'), self.prefs)
        files.save('tags', [self.item], dict(color='Green', tag='Docs'), self.prefs)
        (self.src / '.dot').touch()
        self.assertEqual(self.prefs.stat().st_mode & 0o777, 0o600)
        folder, items, view, skipped, partial = files.listing(self.src, prefs=self.prefs)
        self.assertEqual(items[0].tag, 'Docs')
        self.assertEqual(items[0].color, files.COLORS['Green'])
        self.assertEqual(len(items), 2)
        self.assertTrue(view['hidden'])
        self.assertFalse(files.listing(self.dst, prefs=self.prefs)[2])
        self.assertTrue(files.listing(self.src, 1, self.prefs)[-1])

    def test_network_bookmarks_reject_userinfo_and_unsafe_schemes(self):
        for url in ('file:///tmp', 'smb://key:secret@share', 'smb://foo%40secret',
                    'sftp://host/path?api=secret', 'sftp://', 'https://web', 'smb://x\ny'):
            with self.assertRaises(ValueError):
                files.network_uri(url)
        url = 'davs://host/share'
        files.save('network', [], url, self.prefs)
        self.assertEqual(files.preferences(self.prefs)['network'], [url])
        files.save('network', [], url, self.prefs)
        self.assertEqual(files.preferences(self.prefs)['network'], [])

    def test_badges_do_not_follow_links(self):
        with patch('os.getxattr', return_value=b'pinned') as get:
            self.assertEqual(files.sync_badge(self.item), 'Pinned')
            get.assert_called_once_with(self.item, 'user.axentra.onedrive.status', follow_symlinks=False)

    def test_excluded_mount_detection(self):
        mounts = self.root / 'mountinfo'
        mounts.write_text('1 2 3 / / rw - ext4 device rw\n2 3 4 / /Cloud\\040Drive rw - fuse.cloud host rw\n')
        self.assertFalse(files.local_root(Path('/Cloud Drive/Docs'), mounts))
        self.assertTrue(files.local_root(Path('/home/Docs'), mounts))
        with patch.object(files, 'local_root', return_value=False), self.assertRaises(ValueError):
            files.scan(self.src, True)

    @patch.object(files, 'local_root', return_value=True)
    def test_duplicate_scan_skips_hardlinks_hidden_and_symlinks(self, _):
        sibling = self.src / 'same'
        sibling.write_bytes(self.item.read_bytes())
        (self.src / 'diff').write_text('Other')
        (self.src / '.hidden').write_text('Notes')
        (self.src / 'link').symlink_to(self.item)
        (self.src / 'hard').hardlink_to(self.item)
        sizes, groups, skipped, partial = files.scan(self.src, True)
        self.assertEqual(sum(v for _, v in sizes), 15)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0][1]), 2)
        self.assertIn(sibling, groups[0][1])
        self.assertFalse(partial)
        self.assertTrue(files.scan(self.src, True, byte_limit=1)[-1])
        self.assertTrue(files.scan(self.src, limit=1)[-1])
