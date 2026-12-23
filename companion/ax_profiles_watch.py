"""Explicitly enabled, session-local hardware transition rules. No app launches."""
import json
import os
import subprocess
import time

from gi.repository import Gio
import ax_profiles_model as model

EVENTS = {
    'battery': 'Switch to battery', 'ac': 'Connect AC power',
    'multi': 'Connect another display', 'single': 'Return to one display',
    'phones': 'Use headphones', 'speakers': 'Leave headphones',
}


def validate(rules):
    if not isinstance(rules, dict) or any(k not in EVENTS or v not in model.PROFILES for k, v in rules.items()):
        raise ValueError('Invalid desktop profile rule.')
    return rules


def save_rules(rules):
    validate(rules)
    with model.lock('profile-switch.lock'):
        model.save(model.RULES, rules)
        if rules:
            model.start_watcher()


def power():
    from hardware_controls import power_supplies
    supplies = list(power_supplies())
    if not any((s/'type').read_text().strip() == 'Battery' for s in supplies):
        return None
    connections = [(s/'online').read_text().strip() for s in supplies if (s/'online').is_file()]
    if connections:
        return 'ac' if '1' in connections else 'battery'


def displays():
    name = 'org.gnome.Mutter.DisplayConfig'
    data = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
        name, '/org/gnome/Mutter/DisplayConfig', name, 'GetCurrentState',
        None, None, 0, 2000, None).unpack()
    count = sum(len(logical[5]) for logical in data[2])
    if count:
        return 'multi' if count > 1 else 'single'


def classify_sink(sinks, default):
    for sink in sinks:
        if sink.get('name') != default:
            continue
        info = sink.get('properties', {})
        fields = ('device.form_factor', 'device.icon_name', 'device.description')
        description = ' '.join([str(info.get(k, '')) for k in fields]+[str(sink.get('active_port', ''))]).lower()
        if any(word in description for word in ('headphone', 'headset', 'earbud', 'airpod')):
            return 'phones'
        return 'speakers'


def output():
    def query(*args):
        return subprocess.check_output(['pactl', *args], text=True, timeout=3,
                                       stderr=subprocess.DEVNULL).strip()
    return classify_sink(json.loads(query('-f', 'json', 'list', 'sinks')), query('get-default-sink'))


PROBES = ((power, ('ac', 'battery')), (displays, ('multi', 'single')), (output, ('phones', 'speakers')))


def sample(rules):
    snapshot = {}
    for probe, pair in PROBES:
        if not any(key in rules for key in pair):
            continue
        try:
            event = probe()
            if event:
                snapshot[pair] = event
        except Exception:
            # An inaccessible sensor is not a disconnect.
            continue
    return snapshot


class Transitions:
    def __init__(self):
        self.last = {}
        self.pending = {}

    def update(self, snapshot, rules):
        changed = set()
        for pair, new in snapshot.items():
            if self.last.setdefault(pair, new) != new and self.pending.get(pair) == new:
                self.last[pair] = new
                changed.add(new)
        self.pending = snapshot
        return next((k for k in EVENTS if k in changed and k in rules), None)


def notify(text):
    try:
        subprocess.run(['notify-send', 'Desktop profiles', text], timeout=3, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def watch():
    from layout_startup import locked, session_key
    session = session_key()
    with model.lock('profile-watcher.lock'):
        transitions = Transitions()
        previous = None
        while session_key() == session:
            rules = validate(model.load(model.RULES, {}))
            if not rules:
                break
            if rules != previous:
                transitions = Transitions()
                previous = rules
            event = transitions.update(sample(rules), rules)
            if event:
                try:
                    profile = rules[event]
                    proposal = model.preview(profile)
                    if (not locked() and rules == model.load(model.RULES, {})
                            and proposal['previous'].get('profile') != profile):
                        model.activate(proposal, rules)
                        notify(EVENTS[event]+' — '+profile+' applied. Undo in Desktop profiles.')
                except Exception as error:
                    notify('Could not switch profiles. '+str(error)[:150])
            time.sleep(12)


if __name__ == '__main__':
    if os.geteuid() != 0 and 'GNOME' in os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':'):
        try:
            watch()
        except BlockingIOError:
            pass
