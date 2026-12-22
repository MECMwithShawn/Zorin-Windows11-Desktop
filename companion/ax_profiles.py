"""Native profile picker with explicit previews, undo and optional device rules."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

import ax_profiles_model as model
import ax_profiles_watch as watcher

DETAILS = {
    'Work': 'Allow notification banners and use balanced power.',
    'Gaming': 'Use performance mode and gaming EQ. Pause animations, banners, system event sounds and scheduled photo previews.',
    'Media': 'Use movie EQ, dim when idle and mute banners and system event sounds.',
    'Presentation': 'Hide desktop icons, recent items, banners and lock screen notifications. '
                    'Prevent automatic sleep without disabling screen lock.',
    'Battery': 'Use power saver, reduce idle brightness, blank sooner, pause animations and scheduled photo previews.',
    'Privacy': 'Hide desktop icons, companion recent items, banners and lock screen notifications. '
               'Existing history stays intact.',
}


def display(key, value):
    if isinstance(value, bool):
        return 'On' if value else 'Off'
    if value == 0 and key.startswith('sleep-'):
        return 'Never'
    return str(value)


def describe(proposal):
    lines = [f'{model.LABELS[k]}    {display(k, a)}  →  {display(k, b)}'
             for k, (a, b) in proposal['edits'].items()]
    if not lines:
        lines.append('No setting changes required.')
    return '\n'.join(lines + proposal['skipped'])


def build(ui):
    def pack(parent, widget, expand=False):
        parent.pack_start(widget, expand, expand, 0)
        return widget

    def choices(card, title, options, selected):
        row = pack(card, ui.row())
        pack(row, ui.label(title), True)
        menu = pack(row, Gtk.ComboBoxText())
        menu.get_accessible().set_name(title)
        for key, label in options.items():
            menu.append(key, label[:35])
        menu.set_active_id(selected)
        return menu

    page = ui.box()
    active = model.load(model.STATE, {})
    if 'interrupted' in active:
        repair = ui.card(page, 'Interrupted change',
                         'Recover the previous settings before activating another profile. '
                         'Newer manual changes will be kept.')
        def restore():
            if ui.confirm('Recover desktop settings?', 'This will undo an interrupted profile switch.'):
                ui.run(model.recover, lambda _: ui.open('profiles'))
        pack(repair, ui.button('Recover previous settings', restore))
        return page

    current = active.get('profile') or 'None'
    card = ui.card(page, 'Active profile   ·   '+current, 'Review detected settings before applying. '
                   'Undo restores your original preferences and keeps later manual edits.')
    names = {name:name for name in DETAILS}
    menu = choices(card, 'Choose profile', names, current if current in names else 'Work')
    detail = pack(card, ui.label(''))
    saved = model.layouts()
    layout = choices(card, 'Open apps and arrange windows', {'none':'Keep current windows', **saved}, 'none')
    if not saved:
        layout.set_sensitive(False)
        pack(card, ui.label('Create a layout in Task View → Saved groups to use one here.'))
    row = pack(card, ui.row())
    preview = pack(card, ui.label(''))
    preview.set_selectable(True)
    proposal = [None]
    generation = [0]

    def clear(*_):
        generation[0] += 1
        proposal[0] = None
        detail.set_text(DETAILS[menu.get_active_id()])
        preview.set_text('')
        apply.set_sensitive(False)

    def inspect(profile):
        clear()
        token = generation[0]
        preview.set_text('Reading device and desktop settings…')
        def show(plan):
            if token != generation[0]:
                return
            proposal[0] = plan
            apply.set_label('Apply '+profile if profile else 'Undo profile')
            preview.set_text(describe(plan))
            apply.set_sensitive(True)
        ui.run(lambda: model.preview(profile), show)

    def commit():
        change = proposal[0]
        profile = change['profile']
        recipe = layout.get_active_id() if profile else 'none'
        title = 'Apply '+profile+'?' if profile else 'Restore original settings?'
        text = describe(change)
        if recipe != 'none':
            text += '\n\nOpen '+saved[recipe]+'. Undo leaves opened applications and window positions alone.'
        if not ui.confirm(title, text):
            return
        clear()
        def activate():
            model.activate(change)
            if recipe != 'none':
                try:
                    model.request_layout(recipe)
                except Exception:
                    return 'Profile applied. Open Task View → Saved groups to restore the layout manually.'
            if not profile and change['owned']:
                return 'Some unavailable settings are pending. Use Preview undo to retry.'
            return 'Profile applied.' if profile else 'Original preferences restored.'
        def finished(message):
            ui.open('profiles')
            ui.notify(message)
        ui.run(activate, finished)

    pack(row, ui.button('Preview profile', lambda: inspect(menu.get_active_id())))
    if active.get('profile') or active.get('owned'):
        pack(row, ui.button('Preview undo', lambda: inspect('')))
    apply = pack(row, ui.button('Apply', commit))
    menu.connect('changed', clear)
    layout.connect('changed', clear)
    clear()

    rules_card = ui.card(page, 'Automatic switching',
        'Off by default. Only stable device changes after sign-in trigger a profile. '
        'Power takes priority over displays, then headphones. Rules never open applications. '
        'An active profile stays in effect until you undo it or another one takes over.')
    rules = watcher.validate(model.load(model.RULES, {}))
    controls = {key:choices(rules_card, description, {'none':'No action', **names}, rules.get(key, 'none'))
                for key, description in watcher.EVENTS.items()}

    def save():
        requested = {k:c.get_active_id() for k,c in controls.items() if c.get_active_id() != 'none'}
        if requested:
            changes = '\n'.join(watcher.EVENTS[k]+' → '+v for k,v in requested.items())
            for name in dict.fromkeys(requested.values()):
                changes += '\n\n'+name+' • '+DETAILS[name]
            if not ui.confirm('Enable automatic settings changes?', changes):
                return
        watcher.save_rules(requested)
        ui.notify('Rules saved.' if requested else 'Automatic switching disabled.')

    pack(rules_card, ui.button('Save rules', save))
    return page
