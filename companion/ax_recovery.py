"""GTK recovery tools for verified Axentra desktop snapshots."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

import ax_recovery_model as model


def pack(parent, widget):
    parent.pack_start(widget, False, False, 0)
    return widget


def build(ui):
    page = ui.box()
    backup = model.backup
    library = ui.card(page, 'Restore points',
                      'Choose a trusted snapshot to verify every entry and preview changes. '
                      'Only selected preferences can be restored here. Code stays untouched.')
    destination = pack(library, ui.label('Looking for snapshots…'))
    snapshots = pack(library, Gtk.ComboBoxText())
    snapshots.get_accessible().set_name('Desktop snapshot')
    actions = pack(library, ui.row())
    preview = pack(library, ui.box())
    selection = [0]

    def clear(*_):
        selection[0] += 1
        for child in preview.get_children():
            child.destroy()

    def show_list(result):
        folder, paths = result
        snapshots.remove_all()
        verify.set_sensitive(bool(paths))
        snapshots.set_sensitive(bool(paths))
        destination.set_text(f'{len(paths)} snapshots   ·   {folder}')
        for folder in paths:
            snapshots.append(str(folder), folder.name.replace('_', '   '))
        if paths:
            snapshots.set_active(0)

    def refresh():
        if not backup.SETTINGS.exists():
            destination.set_text('Choose a backup folder to get started.')
            return
        ui.run(lambda: (backup.configured_destination(), model.snapshots()), show_list)

    def created(folder):
        ui.notify('Verified snapshot saved to '+str(folder))
        refresh()

    def create():
        if 'create-snapshot' in ui.running_actions:
            ui.notify('A restore point is already being created.')
            return
        if backup.SETTINGS.exists():
            ui.run(backup.create_snapshot, created, key='create-snapshot')
            return
        chooser = Gtk.FileChooserDialog(title='Choose a private backup folder', transient_for=ui.window,
                                        action=Gtk.FileChooserAction.SELECT_FOLDER)
        chooser.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Select', Gtk.ResponseType.OK)
        folder = chooser.get_filename() if chooser.run() == Gtk.ResponseType.OK else None
        chooser.destroy()
        if not folder:
            return
        if not ui.confirm('Use this backup location?', 'Future backups will also use '+folder+
                          '. Snapshots can include private preferences, paths and account photos.'):
            return

        def first_snapshot():
            result = backup.create_snapshot(folder)
            backup.remember_destination(folder)
            return result
        ui.run(first_snapshot, created, key='create-snapshot')

    def restored(previous):
        ui.notify('Preferences restored. Sign out and back in to reload desktop files. '
                  'Previous state saved in '+previous.name)
        refresh()

    def restore(change, folder):
        if 'create-snapshot' in ui.running_actions:
            ui.notify('Wait for the current restore point to finish before restoring preferences.')
            return
        if ui.confirm('Restore '+change.name+'?',
                      'Only use trusted backups. This will create a new restore point, then '
                      'apply the previewed changes from '+folder.name+'.'):
            clear()
            ui.run(lambda: model.apply(change), restored, key='create-snapshot')

    def compare():
        folder = snapshots.get_active_id()
        if not folder:
            return
        clear()
        generation = selection[0]
        path = model.Path(folder)

        def display(result):
            if generation != selection[0]:
                return
            count, changes, unavailable = result
            summary = f'Verified {count:,} entries. {len(changes)} preference groups differ.'
            if unavailable:
                summary += '\nUnavailable in this comparison — '+', '.join(unavailable)
            pack(preview, ui.label(summary))
            for change in changes:
                detail = pack(preview, ui.label(change.name+'\n'+change.preview()))
                detail.set_selectable(True)
                pack(preview, ui.button('Restore '+change.name, lambda c=change: restore(c, path)))
            preview.show_all()

        ui.run(lambda: model.compare(path), display)

    snapshots.connect('changed', clear)
    verify = pack(actions, ui.button('Verify and compare', compare))
    verify.set_sensitive(False)
    pack(actions, ui.button('Create restore point', create))
    pack(actions, ui.button('Refresh', refresh))

    card = ui.card(page, 'Safe desktop mode',
                   'Pause GNOME user extensions for troubleshooting. Your enabled list is preserved. '
                   'Reopen Recovery to resume.')
    health = pack(card, ui.label('Check for extension errors and compatibility problems.'))
    row = pack(card, ui.row())
    pack(row, ui.button('Check extensions', lambda: ui.run(model.extension_status, health.set_text)))
    shell = model.shell()
    if shell:
        paused = [shell.get_boolean('disable-user-extensions')]

        def toggle():
            if ui.confirm(button.get_label()+'?', 'This affects the entire GNOME session, including the taskbar.'):
                paused[0] = model.toggle_pause(paused[0])
                update_label()

        def update_label():
            button.set_label('Resume extensions' if paused[0] else 'Pause extensions')

        button = pack(row, ui.button('', toggle))
        update_label()

    extras = backup.extension_choices()
    if extras:
        card = ui.card(page, 'Additional extension backups',
                       'Opt in to reference copies of extension code, styles, metadata and schema XML. '
                       'Choose only extensions you trust to contain no embedded secrets.')
        selected = backup.selected_extensions()
        checks = {}
        for ident in extras:
            check = pack(card, Gtk.CheckButton(label=ident))
            check.set_active(ident in selected)
            checks[ident] = check

        def save():
            model.save_extensions([k for k, v in checks.items() if v.get_active()])
            ui.notify('Selection saved for future snapshots.')

        pack(card, ui.button('Save selection', save))
    refresh()
    page.primary_action = create
    return page
