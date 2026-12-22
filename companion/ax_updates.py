"""Unified review page. Package managers keep their own authentication and choices."""
from datetime import datetime
from json import JSONDecodeError
import shutil

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

import ax_updates_model as model


def checked(probe):
    """Every outcome, including timeouts, releases the Check button."""
    try:
        value = probe()
    except (JSONDecodeError, OSError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
        return 'Unreadable provider response. Try the native updater.'
    except ValueError as exc:
        return str(exc)
    return f'{value}\nChecked at {datetime.now():%H:%M}'


def build(ui):
    root = ui.box()
    labels = {}
    # Never replace a newer explicit result with the initial local snapshot.
    requested = set()
    state = dict(warning='The compatibility check is still loading.', inventory=None)
    top = ui.card(root, model.restart_status(),
                  'Checks list candidates without installing them. Use the linked managers to review changes. '
                  'Only APT uses the automatic desktop backup hooks.')
    review = ui.row()
    top.pack_start(review, False, False, 0)

    def route(name):
        if name == 'apt' and state['warning']:
            if not ui.confirm('Continue to package review?', state['warning'] +
                              '\n\nContinue to the package manager for review?'):
                return
        model.launch(name)

    def action(row, name, callback):
        button = ui.button(name, callback)
        row.pack_start(button, False, False, 0)
        return button

    def section(key, title, description, initial='Reading local status…'):
        card = ui.card(root, title, description)
        label = labels[key] = ui.label(initial)
        card.pack_start(label, False, False, 0)
        row = ui.row()
        card.pack_start(row, False, False, 0)
        return row

    probes = {}

    def check(key):
        probe, button = probes[key]

        def finish(result):
            labels[key].set_text(result)
            button.set_sensitive(True)

        if not ui.run(lambda: checked(probe), finish, key='updates:'+key):
            ui.notify('An update check for this source is already in progress.')
            return
        requested.add(key)
        button.set_sensitive(False)
        labels[key].set_text('Checking…')

    def register(row, key, name, probe):
        button = action(row, name, lambda: check(key))
        probes[key] = probe, button

    def check_all():
        if any('updates:'+key in ui.running_actions for key in probes):
            ui.notify('Wait for the current checks to finish before checking all sources.')
            return
        if ui.confirm('Check available sources?', 'This reads local APT and firmware metadata and contacts Flatpak '
                      'remotes, the Snap Store and GitHub where supported. Review desktop extension updates separately.'):
            for key in probes:
                check(key)

    action(review, 'Check available sources…', check_all)
    action(review, 'Recovery Center', lambda: ui.open('recovery'))
    action(review, 'Update history', lambda: route('installed'))

    row = section('apt', 'System packages', 'Use Update policy to refresh repositories or manage scheduled installations.')
    register(row, 'apt', 'Scan APT cache', model.scan_apt)
    action(row, 'Review packages', lambda: route('apt'))
    action(row, 'Update policy', lambda: route('policy'))

    row = section('shell', 'Desktop upgrade preview',
                  'Checks the installed and candidate Shell versions from APT. Enter a different target '
                  'major version to preview a release upgrade. This advisory does not block package changes.')
    target = Gtk.SpinButton.new_with_range(40, 99, 1)
    target.get_accessible().set_name('Target desktop major version')
    target.set_sensitive(False)
    row.pack_start(ui.label('Target version'), False, False, 0)
    row.pack_start(target, False, False, 0)
    action(row, 'Inspect extensions', lambda: ui.open('recovery'))

    def preview(*_):
        if state['inventory'] is None:
            return
        installed, candidate, inventory, _ = state['inventory']
        note, _ = model.compatibility(target.get_value_as_int(), inventory)
        labels['shell'].set_text(f'Installed {installed or "unknown"}   ·   APT candidate {candidate or "unknown"}\n{note}')

    def loaded(data):
        state['inventory'] = data
        installed, candidate, inventory, staged = data
        note, risk = model.compatibility(candidate or installed, inventory)
        warning = []
        if not installed or not candidate:
            warning.append('Could not determine both desktop versions. Review the proposed package list.')
        elif candidate != installed:
            warning.append(f'APT proposes a desktop major version change from {installed} to {candidate}.')
        if risk:
            warning.append(note)
        state['warning'] = '\n'.join(warning)[:700]
        target.set_value(candidate or installed or 46)
        target.set_sensitive(True)
        preview()
        labels['extensions'].set_text(model.summary(staged, 'Reported or staged extension updates') if staged else
                                      'No local updates reported. Open the extension manager to check upstream.')

    target.connect('value-changed', preview)
    row = section('guard', 'Recovery protection',
                  'A working backup destination is required before APT changes packages.')
    action(row, 'Check backups', lambda: ui.open('recovery'))

    for key, title, probe, executable in [('flatpak', 'Flatpak', model.flatpak, 'flatpak'),
                                          ('snap', 'Snap', model.snaps, 'snap')]:
        available = bool(shutil.which(executable))
        row = section(key, title, 'Review updates in Software with the corresponding provider installed.',
                      'Online check available on request.' if available else f'{title} command unavailable.')
        if available:
            register(row, key, 'Check online', probe)
        action(row, 'Open Software', lambda: route('software'))

    row = section('firmware', 'Device firmware',
                  'Uses fwupd metadata already on this PC. Open Software for refreshed metadata and installation.')
    register(row, 'firmware', 'Check local metadata', model.firmware)
    if model.AGENT.with_name('firmware.py').is_file():
        action(row, 'Axentra firmware', lambda: route('policy'))
    action(row, 'Open Software', lambda: route('software'))

    row = section('extensions', 'Desktop extensions',
                  'Staged changes take effect on a subsequent login. Without a native manager the button '
                  'opens the extensions website and may require the browser connector.')
    action(row, 'Manage extensions', lambda: route('extensions'))

    revision = model.reference()
    row = section('github', 'Windows 11 desktop',
                  'Compare the installed project reference with the desktop folder on master. '
                  'Private access uses your GitHub CLI sign-in. Back up and preview changes before installing.',
                  f'Project reference   ·   {revision[:10] or "unknown"}')
    register(row, 'github', 'Check GitHub', model.github)
    action(row, 'Review commits', lambda: route('changes'))

    row = section('history', 'Recent activity', 'Recent scheduled runs and local APT transactions.')
    action(row, 'Reliability Monitor', lambda: ui.open('reliability'))

    def render(result):
        for key, text in result.items():
            if key not in requested:
                labels[key].set_text(text)

    ui.run(model.shell_check, loaded)
    ui.run(model.local, render)
    root.primary_action = check_all
    return root
