"""Read-only inventory for the Updates page. Network checks are explicit."""
import filecmp
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib import request
from urllib.error import HTTPError

from ax_health import _read, _read_end, _load, _stamp, update_events

HOME = Path.home()
HUB = HOME / '.local/share/zorin11-hub'
AGENT = HUB / 'update_agent/agent.py'
STATUS = HOME / '.config/zorin11-hub'
REVISION = Path(__file__).with_name('ax_desktop_revision.txt')
PROJECT = 'MECMwithShawn/Zorin-Windows11-Desktop'
CHANGES = f'https://github.com/{PROJECT}/commits/master/'
COMMIT_PATH = f'repos/{PROJECT}/commits?sha=master&per_page=1'
API = 'https://api.github.com/' + COMMIT_PATH


def query(*argv, allowed=(0,), timeout=20):
    """No interaction, privilege escalation or write-capable package commands."""
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                                text=True, errors='replace', env=dict(os.environ, LC_ALL='C'))
    except subprocess.TimeoutExpired:
        raise ValueError(f'{Path(argv[0]).name} timed out. Try again later.') from None
    except OSError:
        raise ValueError(f'{Path(argv[0]).name} is unavailable.') from None
    if result.returncode not in allowed:
        raise ValueError(f'{Path(argv[0]).name} could not complete the check. Review in the native updater.')
    return result.stdout.strip(), result.stderr.strip()


def _clean(value):
    return ' '.join(str(value).split())[:130]


def summary(items, label, limit=6):
    items = list(items)
    rest = f'\n+ {len(items) - limit} more' if len(items) > limit else ''
    return '\n'.join([f'{label}   ·   {len(items)}', *map(_clean, items[:limit])]) + rest


def restart_status(marker=Path('/run/reboot-required'),
                   module=Path('/sys/module/nvidia/version'),
                   library=Path('/usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1')):
    if marker.exists():
        return 'Restart requested by the package manager'
    # Match the optional custom tray check without loading or waking the GPU.
    running = _read(module, 100)
    if running:
        try:
            installed = library.resolve(strict=True).name.partition('.so.')[2]
        except OSError:
            installed = ''
        if '.' in installed and running != installed:
            return 'Restart recommended for the new NVIDIA driver'
    return 'No system restart request detected'


def scan_apt():
    # The existing tray runs this same read-only inventory in a separate process.
    raw, _ = query('/usr/bin/python3', str(AGENT), '--scan', timeout=90)
    report = json.loads(raw)
    packages = report['packages']
    count = sum(bool(p.get('security')) for p in packages)
    stamp = _stamp(report.get('refreshed'))[:16] if report.get('refreshed') else 'unknown'
    names = (p['name'] + '   ' + p['version'] + ('   ·   held' if p.get('held') else '') for p in packages)
    return f'Security updates   ·   {count}     Metadata refresh   ·   {stamp}\n' + summary(names, 'APT candidates')


def flatpak():
    raw, warning = query('flatpak', 'remote-ls', '--updates', '--columns=application,version,branch', timeout=45)
    note = '\nSome sources reported warnings. Results may be incomplete.' if warning else ''
    return summary(raw.splitlines(), 'Available Flatpak updates') + note


def snaps():
    raw, warning = query('snap', 'refresh', '--list', timeout=45)
    lines = raw.splitlines()
    if raw.startswith('All snaps up to date.') or (not raw and warning == 'All snaps up to date.'):
        return 'Snap reports no pending updates.'
    if not lines or not lines[0].startswith('Name '):
        return 'No readable Snap inventory. Check Software for details.'
    note = '\nSnap reported a warning. Check Software for details.' if warning else ''
    return summary(lines[1:], 'Available Snap updates') + note


def firmware():
    raw, _ = query('fwupdmgr', 'get-updates', '--json', '--no-metadata-check', '--no-remote-check',
                   '--no-unreported-check', allowed=(0, 2))
    devices = json.loads(raw)['Devices']
    updates = []
    for device in devices:
        releases = device.get('Releases') or []
        if releases:
            updates.append(f"{device.get('Name', 'Device')}   →   {releases[0].get('Version', 'review release')}")
    return summary(updates, 'Firmware updates in cached metadata')


def reference(path=REVISION):
    revision = _read(path, 100)
    return revision if re.fullmatch(r'[0-9a-f]{40}', revision) else ''


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        # The repository query is fixed and does not follow redirects.
        return None


def _project_commit():
    """Let gh handle private access without reading its credentials."""
    req = request.Request(API, headers={'User-Agent': 'Axentra-Control-Center',
                                        'Accept': 'application/vnd.github+json'})
    try:
        with request.build_opener(NoRedirect()).open(req, timeout=12) as response:
            raw = response.read(262145)
    except HTTPError as exc:
        # Private repositories are invisible to unauthenticated clients.
        if exc.code != 404:
            raise
        gh = shutil.which('gh') or str(HOME/'.local/bin/gh')
        sha, _ = query(gh, 'api', '--hostname', 'github.com', '--method', 'GET',
                       COMMIT_PATH, '--jq', '.[0].sha', timeout=12)
        return sha
    if len(raw) > 262144:
        raise ValueError()
    return json.loads(raw)[0]['sha']


def github():
    """Query only the fixed project path. Never upload the local reference."""
    try:
        sha = _project_commit()
        if not re.fullmatch(r'[0-9a-f]{40}', sha):
            raise ValueError()
    except (HTTPException, OSError, ValueError, IndexError, KeyError, TypeError):
        raise ValueError('Could not verify the GitHub revision. Check your connection and GitHub CLI access for private repositories.') from None
    local = reference()
    if not local:
        return f'Project {sha[:10]}   ·   Local reference unknown'
    status = 'Same project revision' if sha == local else 'Different revisions. Review the changes.'
    return f'{status}\nProject {sha[:10]}   ·   Local reference {local[:10]}'


def shell_versions(text):
    def major(key):
        match = re.search(rf'^\s*{key}:\s*(?:\d+:)?(\d+)(?:[.~-]|$)', text, re.M)
        return int(match[1]) if match else None
    return major('Installed'), major('Candidate')


def extension_inventory(roots):
    """User metadata takes precedence over an extension with the same system ID."""
    inventory = {}
    for root in roots:
        try:
            children = sorted(root.iterdir())
        except OSError:
            continue
        for folder in children:
            if folder.name in inventory or '@' not in folder.name or not folder.is_dir():
                continue
            meta = _load(folder / 'metadata.json')
            versions = meta.get('shell-version')
            if meta.get('uuid') != folder.name or not isinstance(versions, list):
                inventory[folder.name] = None
            else:
                inventory[folder.name] = {str(v).split('.')[0] for v in versions}
    return inventory


def compatibility(target, inventory):
    missing = [name for name, versions in inventory.items() if not versions or str(target) not in versions]
    if not inventory:
        return 'No readable extension inventory.', True
    if not target:
        return 'Select a target desktop version to check installed extensions.', True
    risk = bool(missing) or target != 46
    note = f'Desktop {target}   ·   {len(inventory)} extensions inspected'
    if target != 46:
        note += '\nAutomatic desktop repair targets desktop version 46. Review the desktop adapter before upgrading.'
    if missing:
        note += '\n' + summary(missing, 'Missing or undeclared support', len(missing))
    else:
        note += '\nAll inspected extensions declare support. This does not guarantee runtime compatibility.'
    return note, risk


def shell_check():
    try:
        raw, _ = query('apt-cache', 'policy', 'gnome-shell', timeout=6)
        installed, candidate = shell_versions(raw)
    except ValueError:
        installed = candidate = None
    shell = HOME / '.local/share/gnome-shell'
    data = extension_inventory([shell / 'extensions', Path('/usr/share/gnome-shell/extensions')])
    staged = set(extension_inventory([shell / 'extension-updates']))
    try:
        known, _ = query('gnome-extensions', 'list', '--updates', timeout=4)
        staged.update(name for name in known.splitlines() if '@' in name)
    except ValueError:
        pass
    return installed, candidate, data, sorted(staged)


def guard_status():
    try:
        conf, _ = query('apt-config', 'dump', timeout=4)
        hooks = all(any(line.startswith('DPkg::' + name + '::') and
                        '/usr/local/libexec/axentra-desktop-update-guard ' + phase in line
                        for line in conf.splitlines())
                    for name, phase in [('Pre-Invoke', 'before'), ('Post-Invoke', 'after')])
        result = 'configured' if hooks and os.access('/usr/local/libexec/axentra-desktop-update-guard', os.X_OK) else 'incomplete'
    except ValueError:
        result = 'unavailable'
    try:
        unit, _ = query('systemctl', '--user', 'show', '-p', 'ActiveState', '--value',
                        'zorin11-update-repair.timer', timeout=4)
    except ValueError:
        unit = ''
    guard = _load(HOME / '.local/state/zorin11-update-guard/state.json')
    when = _stamp(guard.get('created'))[:16] or 'unknown'
    state = 'pending' if guard.get('pending') else _clean(guard.get('status', 'unknown'))
    try:
        same = filecmp.cmp(AGENT.with_name('system.py'), '/usr/local/libexec/axentra-update-agent', shallow=False)
    except OSError:
        same = False
    helper = 'matches local version' if same else 'verify in Axentra Update'
    return (f'APT backup hooks   ·   {result}      Repair timer   ·   {unit or "unknown"}\n'
            f'Last pre-update backup   ·   {when}   ·   {state}\nSchedule recovery helper   ·   {helper}')


def history():
    runs = _load(Path('/var/lib/axentra-update-agent/history.json'), list)
    log = _read_end(Path('/var/log/apt/history.log'), 1024 * 1024)
    rows = sorted(update_events(runs, log), reverse=True)
    return '\n'.join(f'{stamp[:16]}   ·   {source}   ·   {_clean(body)}'
                     for stamp, _, source, body, _ in rows[:5]) or 'No readable APT or scheduler events.'


def local():
    apt = _load(STATUS / 'update-status.json')
    ready = _stamp(apt.get('checked'))
    packages = 'No cached package count. Scan the APT cache to review.'
    if ready and isinstance(apt.get('count'), int):
        packages = f"{apt['count']} package updates reported   ·   Last scan {ready[:16]}"
    fw = _load(STATUS / 'firmware-status.json')
    fw_status = 'No saved firmware scan.'
    if _stamp(fw.get('checked')) and isinstance(fw.get('devices'), list):
        updates = sum(bool(d.get('update')) for d in fw['devices'] if isinstance(d, dict))
        fw_status = f"{updates} device updates reported   ·   Last scan {_stamp(fw['checked'])[:16]}"
    return {'apt': packages, 'firmware': fw_status, 'guard': guard_status(), 'history': history()}


def launch(route):
    # Default invocation preserves the installed manual review UI. --preferences
    # opens the scheduler on both the standard agent and customized variants.
    if route in ('apt', 'policy'):
        if AGENT.is_file():
            cmd = ['/usr/bin/env', 'GDK_BACKEND=x11', '/usr/bin/python3', str(AGENT)]
            if route == 'policy':
                cmd.append('--preferences')
        elif route == 'apt':
            cmd = ['update-manager']
        else:
            raise ValueError('Install Axentra Update before opening scheduler preferences.')
    elif route == 'extensions':
        cmd = next(([tool] for tool in ['extension-manager', 'gnome-extensions-app'] if shutil.which(tool)),
                   ['xdg-open', 'https://extensions.gnome.org/local/'])
    else:
        cmd = {'changes': ['xdg-open', CHANGES], 'software': ['gnome-software', '--mode=updates'],
               'installed': ['gnome-software', '--mode=updated']}[route]
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise ValueError('Could not open the native manager. Check whether it is installed.') from None
