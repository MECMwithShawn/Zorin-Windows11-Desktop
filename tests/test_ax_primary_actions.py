"""Offline Overview action tests. Never access a backup folder or update provider."""
from concurrent.futures import Future
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'companion'))
import ax_center
import ax_recovery
import ax_updates


class ActionTests(unittest.TestCase):
    def setUp(self):
        # Drive the real job dispatcher manually, without a GTK display or worker threads.
        self.ui = ui = Mock(generation=1, pending=0, closed=False, running_actions=set())
        ui.run = ax_center.Center.run.__get__(ui)
        ui.box.side_effect = Mock
        self.jobs = []

        def enqueue(worker):
            job = Future()
            self.jobs.append((worker, job))
            return job

        ui.pool.submit.side_effect = enqueue
        self.enterContext(patch.object(ax_center.GLib, 'idle_add', lambda fn, *args: fn(*args)))
        self.gtk = self.enterContext(patch.object(ax_recovery, 'Gtk'))
        self.enterContext(patch.object(ax_updates, 'Gtk'))
        self.recovery = self.enterContext(patch.object(ax_recovery, 'model'))
        self.recovery.shell.return_value = None
        self.recovery.backup.extension_choices.return_value = []
        self.updates = self.enterContext(patch.object(ax_updates, 'model'))
        self.updates.reference.return_value = ''
        self.enterContext(patch.object(ax_updates.shutil, 'which', return_value=None))

    def test_create_once_even_after_navigation_and_release_on_failure(self):
        backup = self.recovery.backup
        backup.SETTINGS.exists.return_value = True
        page = ax_recovery.build(self.ui)
        self.assertEqual(len(self.jobs), 1)  # Only the local list.
        page.primary_action()
        worker, job = self.jobs[-1]
        self.assertIs(worker, backup.create_snapshot)
        self.ui.generation += 1
        fresh = ax_recovery.build(self.ui)
        fresh.primary_action()
        self.assertEqual(sum(fn is worker for fn, _ in self.jobs), 1)
        job.set_exception(OSError('Offline'))
        fresh.primary_action()
        self.assertEqual(sum(fn is worker for fn, _ in self.jobs), 2)

    def test_first_backup_respects_destination_consent(self):
        self.recovery.backup.SETTINGS.exists.return_value = False
        page = ax_recovery.build(self.ui)
        chooser = self.gtk.FileChooserDialog.return_value
        chooser.run.return_value = self.gtk.ResponseType.OK
        chooser.get_filename.return_value = '/example'
        self.ui.confirm.return_value = False
        page.primary_action()
        self.assertFalse(self.jobs)
        self.ui.confirm.return_value = True
        page.primary_action()
        self.assertEqual(len(self.jobs), 1)
        worker, _ = self.jobs[0]
        worker()
        self.recovery.backup.create_snapshot.assert_called_once_with('/example')
        self.recovery.backup.remember_destination.assert_called_once_with('/example')

    def test_check_only_on_consent_and_no_overlap_across_pages(self):
        page = ax_updates.build(self.ui)
        self.assertEqual([fn for fn, _ in self.jobs], [self.updates.shell_check, self.updates.local])
        self.ui.confirm.return_value = False
        page.primary_action()
        self.assertEqual(len(self.jobs), 2)
        self.ui.confirm.return_value = True
        page.primary_action()
        checks = self.jobs[2:]
        self.assertEqual(len(checks), 3)  # APT, firmware, GitHub.
        self.ui.generation += 1
        fresh = ax_updates.build(self.ui)
        before = len(self.jobs)
        fresh.primary_action()
        self.assertEqual(len(self.jobs), before)
        for worker, job in checks:
            job.set_result(worker())
        self.updates.github.assert_called_once_with()
        self.assertFalse(self.ui.running_actions)
        fresh.primary_action()
        self.assertEqual(len(self.jobs), before+3)
