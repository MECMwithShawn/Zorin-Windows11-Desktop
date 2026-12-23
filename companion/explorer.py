"""File Explorer operations backed by real local files and Gio applications."""
import datetime
from collections import deque
import fnmatch
import json
import locale
import tempfile
import threading
import os
from pathlib import Path
import shutil
import time
from urllib.parse import urlparse, unquote
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gio, GLib, Gtk

HOME = Path.home()
DRIVE_LETTERS = Path(os.environ.get('ZORIN11_CONFIG_DIR', str(HOME/'.config/zorin11-hub')))/'drive-letters.json'
DRIVE_NAMES = DRIVE_LETTERS.with_name('drive-names.json')
DRIVE_LOCK = threading.Lock()
PLACES = [('Desktop', 'desktop'), ('Downloads', 'download'), ('Documents', 'document'),
          ('Pictures', 'image'), ('Music', 'music'), ('Videos', 'video')]


def place_paths():
    values = [GLib.UserDirectory.DIRECTORY_DESKTOP, GLib.UserDirectory.DIRECTORY_DOWNLOAD,
              GLib.UserDirectory.DIRECTORY_DOCUMENTS, GLib.UserDirectory.DIRECTORY_PICTURES,
              GLib.UserDirectory.DIRECTORY_MUSIC, GLib.UserDirectory.DIRECTORY_VIDEOS]
    return [dict(name=name, path=GLib.get_user_special_dir(kind) or str(HOME/name), symbol=symbol)
            for (name, symbol), kind in zip(PLACES, values)]


def known_folders(*names):
    """These folders by their English names, wherever they are and whatever they are called."""
    found = {p['name']: Path(p['path']) for p in place_paths()}
    return [found[name] for name in names]


ONEDRIVE_BUS = ('io.github.mecmwithshawn.AxentraOneDrive', '/io/github/mecmwithshawn/AxentraOneDrive',
                'io.github.mecmwithshawn.AxentraOneDrive1')
CLOUD_CACHE = {'at': -60.0, 'value': []}


def _onedrive_folder():
    """Axentra OneDrive's folder, from its settings; None when it isn't set up."""
    config = Path(os.environ.get('XDG_CONFIG_HOME', str(HOME/'.config')))/'axentra/onedrive/config.toml'
    try:
        text = config.read_text()
    except OSError:
        return None
    folder = '~/OneDrive'
    for line in text.splitlines():
        key, _, value = line.partition('=')
        if key.strip() == 'mount_point':
            folder = value.strip().strip('"')
    return Path(os.path.expanduser(folder))


def _onedrive_name():
    """'OneDrive - Personal' or 'OneDrive - Work or school', as Windows labels it."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync(*ONEDRIVE_BUS, 'Account', None, GLib.VariantType('(s)'),
                              Gio.DBusCallFlags.NO_AUTO_START, 300, None)
        account = json.loads(reply.unpack()[0])
    except (GLib.Error, ValueError):
        return 'OneDrive'
    if not account.get('signed_in'):
        return 'OneDrive'
    return 'OneDrive - Work or school' if account.get('drive_type') == 'business' else 'OneDrive - Personal'


def cloud_places():
    """Cloud folders shown under Home in the navigation pane, like Windows' OneDrive entry."""
    now = GLib.get_monotonic_time() / 1e6
    if now - CLOUD_CACHE['at'] < 30:
        return CLOUD_CACHE['value']
    folder = _onedrive_folder()
    value = []
    if folder and folder.is_dir():
        value = [dict(name=_onedrive_name(), path=str(folder), icon='axentra-onedrive')]
    CLOUD_CACHE.update(at=now, value=value)
    return value


def clock_format():
    """12-hour in US English. Many languages have no AM and PM, so elsewhere the desktop's clock decides."""
    if not locale.setlocale(locale.LC_TIME).startswith(('en_US', 'C', 'POSIX')):
        clock = Gio.Settings.new('org.gnome.desktop.interface').get_string('clock-format')
        if clock == '24h' or not time.strftime('%p'):
            return '%H:%M'
    return '%I:%M %p'


def entry(path, clock=None):
    p = Path(path)
    folder = p.is_dir()
    try:
        stat = p.stat()
        size, modified = stat.st_size, stat.st_mtime
    except OSError:
        size, modified = 0, 0
    return {'path': str(p), 'name': p.name or str(p), 'folder': folder,
            'size': size if not folder else None, 'modified': modified,
            'date': datetime.datetime.fromtimestamp(modified).strftime('%m/%d/%Y '+(clock or clock_format())) if modified else '',
            'type': 'File folder' if folder else (p.suffix[1:].upper()+' file' if p.suffix else 'File'),
            'symbol': 'folder' if folder else 'image' if p.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.gif','.svg') else 'document'}


def read_drive_names(path):
    try:values=json.loads(path.read_text())
    except (OSError,ValueError):return {}
    return {key:value for key,value in values.items() if isinstance(value,str)} if isinstance(values,dict) else {}


def save_drive_names(values,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as stream:
        json.dump(values,stream);temp=Path(stream.name)
    try:temp.replace(path)
    finally:temp.unlink(missing_ok=True)


def rename_drive(path,name):
    if not isinstance(name,str) or not name.strip() or len(name.strip())>64 or any(ord(c)<32 for c in name) or any(c in name for c in '/\\'):
        raise ValueError('Enter a drive label of 1–64 characters without slashes or control characters.')
    drive=next((item for item in listing('::computer')['entries'] if item['path']==path),None)
    if not drive:raise ValueError('This drive is no longer mounted.')
    with DRIVE_LOCK:
        names=read_drive_names(DRIVE_NAMES);names[drive['driveId']]=name.strip()
        save_drive_names(names,DRIVE_NAMES)


def label_drives(entries, registry=None, names_path=None):
    """Windows-style aliases only; file operations still use the real paths."""
    registry = registry or DRIVE_LETTERS
    entries = sorted(entries, key=lambda item: (item['path'] != '/', item.get('removable', False),
                                                item['name'].casefold(), item['path']))
    with DRIVE_LOCK:
        names=read_drive_names(names_path or (registry.with_name('drive-names.json') if registry!=DRIVE_LETTERS else DRIVE_NAMES))
        try:
            saved = json.loads(registry.read_text())
        except (OSError, ValueError):
            saved = {}
        letters = {}
        for ident, letter in (saved.items() if isinstance(saved, dict) else []):
            if isinstance(letter, str) and len(letter) == 1 and 'D' <= letter <= 'Z' and letter not in letters.values():
                letters[ident] = letter
        for item in entries:
            item['driveId']=item.get('driveId') or 'path:'+item['path']
            if item['path'] == '/':
                item.update(name='Local Disk', driveLetter='C')
            else:
                ident = item.get('driveId') or 'path:'+item['path']
                if ident not in letters:
                    available = next((chr(n) for n in range(ord('D'), ord('Z')+1) if chr(n) not in letters.values()), None)
                    if available:
                        letters[ident] = available
                item['driveLetter'] = letters.get(ident, '')
            item['label']=names.get(item['driveId'],item['name'])
            item['name']=item['label']
            if item['driveLetter']:
                item['name'] += ' ('+item['driveLetter']+':)'
        if letters != saved:
            registry.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', dir=registry.parent, delete=False) as stream:
                json.dump(letters, stream)
                temp = Path(stream.name)
            try:
                temp.replace(registry)
            finally:
                temp.unlink(missing_ok=True)
    return sorted(entries, key=lambda item: (item['driveLetter'] or '~', item['name'].casefold()))


def listing(location, hidden=False):
    places = place_paths()
    clouds = cloud_places()
    if location == '::home':
        return {'path': location, 'title': 'Home', 'entries': [entry(p['path']) for p in places if Path(p['path']).exists()],
                'places': places, 'clouds': clouds}
    if location == '::computer':
        roots = [Path('/')]
        mounts={}
        if HOME.stat().st_dev != roots[0].stat().st_dev:
            roots.append(HOME)
        for mount in Gio.VolumeMonitor.get().get_mounts():
            p = mount.get_root().get_path()
            # Cloud folders have their own entry in the navigation pane, not a drive here.
            if p and any(Path(p) == Path(c['path']) for c in clouds):
                continue
            if p and Path(p) not in roots:
                roots.append(Path(p))
                mounts[Path(p)]=mount
        entries = []
        for root in roots:
            item = entry(root)
            mount=mounts.get(root)
            item['name'] = 'System' if str(root)=='/' else 'Home' if root==HOME else mount.get_name() if mount else root.name
            item['icon'] = 'drive-harddisk'
            if str(root)=='/':item['icon']='drive-harddisk-root'
            elif mount and 'usb' in mount.get_icon().to_string():item['icon']='drive-harddisk-usb'
            volume=mount.get_volume() if mount else None
            drive=mount.get_drive() if mount else None
            uuid=(volume.get_uuid() if volume else None) or (mount.get_uuid() if mount else None)
            item['driveId']='uuid:'+uuid if uuid else 'path:'+str(root)
            item['removable']=bool((drive and drive.is_removable()) or item['icon']=='drive-harddisk-usb')
            item['type']='Local disk' if item['icon']!='drive-harddisk-usb' else 'USB drive'
            try:
                usage = shutil.disk_usage(root)
                item.update(total=usage.total, free=usage.free)
                info=Gio.File.new_for_path(str(root)).query_filesystem_info('filesystem::type',None)
                item['filesystem']=info.get_attribute_string('filesystem::type') or ''
            except (OSError,GLib.Error):
                pass
            item['symbol'] = 'drive'
            entries.append(item)
        return {'path': location, 'title': 'This PC', 'entries': label_drives(entries), 'places': places, 'clouds': clouds}
    folder = Path(location).expanduser().absolute()
    if not folder.is_dir():
        raise ValueError('This folder is unavailable.')
    clock = clock_format()
    # Listing is executed on a worker. No UI-thread filesystem traversal.
    with os.scandir(folder) as iterator:
        entries = [entry(item.path, clock) for item in iterator if hidden or not item.name.startswith('.')]
    cloud = next((c for c in clouds if Path(c['path']) == folder), None)
    title = cloud['name'] if cloud else 'Home folder' if folder==HOME else folder.name or 'Local Disk (C:)'
    return {'path': str(folder), 'title': title,
            'entries': sorted(entries, key=lambda e: (not e['folder'], e['name'].casefold())), 'places': places,
            'clouds': clouds}


def name_matcher(query):
    """Matches names like the Windows search box: * and ? are wildcards, otherwise a substring."""
    query = query.strip().casefold()
    if '*' in query or '?' in query:
        # Brackets are literal in Windows names, so they never form a character class.
        pattern = query.replace('[', '[[]')
        return lambda name: fnmatch.fnmatchcase(name.casefold(), pattern)
    return lambda name: query in name.casefold()


def search(location, query, hidden=False, cancelled=lambda: False, *, max_entries=2000000, seconds=30.0, limit=2000):
    """Finds names matching query in location and its subfolders.

    Runs on a worker. Symlinked folders are not followed, so a link loop cannot
    trap the walk; the scan stops at the entry, time or result limit and says so.
    """
    folder = Path(location).expanduser().absolute()
    if not folder.is_dir():
        raise ValueError('This folder is unavailable.')
    query = query.strip()[:260]
    if not query:
        raise ValueError('Type something to search for.')
    matches, deadline, count, limited = name_matcher(query), time.monotonic() + seconds, 0, False
    clock = clock_format()
    found, queue = [], deque([folder])
    while queue and not limited:
        if cancelled():
            return None
        if time.monotonic() >= deadline:
            limited = True
            break
        directory = queue.popleft()
        try:
            with os.scandir(directory) as iterator:
                for item in iterator:
                    # A single flat directory can contain the entire scan budget.
                    if cancelled():
                        return None
                    count += 1
                    if count > max_entries or time.monotonic() > deadline or len(found) >= limit:
                        limited = True
                        break
                    if not hidden and item.name.startswith('.'):
                        continue
                    try:
                        is_folder = item.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    if matches(item.name):
                        result = entry(item.path, clock)
                        result['within'] = str(directory)
                        found.append(result)
                    if is_folder:
                        queue.append(Path(item.path))
        except OSError:
            continue  # Unreadable folders are skipped, as Windows does.
    title = 'Home folder' if folder == HOME else folder.name or 'Local Disk (C:)'
    return {'path': str(folder), 'title': 'Search results in ' + title, 'search': query, 'limited': limited,
            'entries': sorted(found, key=lambda e: (not e['folder'], e['name'].casefold())),
            'places': place_paths(), 'clouds': cloud_places()}


def child_path(parent, name):
    if not isinstance(name,str) or not name.strip() or name in ('.','..') or '/' in name or '\x00' in name:
        raise ValueError('Enter a filename without a slash.')
    directory = Path(parent)
    if not directory.is_dir():
        raise ValueError('Choose a folder first.')
    return directory/name


def create_folder(parent, name):
    destination = child_path(parent, name)
    destination.mkdir()  # Never overwrite an existing item.
    return str(destination)


def rename(path, name):
    source = Path(path)
    destination = child_path(source.parent, name)
    if os.path.lexists(destination):
        raise FileExistsError('An item with that name already exists.')
    # Gio.move with NONE refuses an existing destination, even if it appears
    # after the existence check; Path.rename would silently overwrite it.
    Gio.File.new_for_path(str(source)).move(Gio.File.new_for_path(str(destination)), Gio.FileCopyFlags.NONE, None, None, None)
    return str(destination)


def paste(sources, destination, cut=False):
    root = Path(destination)
    if not root.is_dir():
        raise ValueError('Choose a destination folder first.')
    results = []
    for value in sources:
        source = Path(value)
        target = root/source.name
        if root.resolve() == source.resolve() or source.resolve() in root.resolve().parents:
            raise ValueError('A folder cannot be pasted inside itself.')
        if os.path.lexists(target):
            if cut and source.absolute()==target.absolute():
                continue
            stem, suffix = (source.name, '') if source.is_dir() else (source.stem, source.suffix)
            index = 1
            while os.path.lexists(target):
                tail = ' - Copy' if index==1 else f' - Copy ({index})'
                target = root/(stem+tail+suffix)
                index += 1
        if cut:
            Gio.File.new_for_path(str(source)).move(Gio.File.new_for_path(str(target)), Gio.FileCopyFlags.NONE, None, None, None)
        elif source.is_dir() and not source.is_symlink():
            shutil.copytree(source, target, symlinks=True)
        else:
            Gio.File.new_for_path(str(source)).copy(Gio.File.new_for_path(str(target)), Gio.FileCopyFlags.NOFOLLOW_SYMLINKS, None, None, None)
        results.append(str(target))
    return results


def trash(paths):
    for path in paths:
        Gio.File.new_for_path(path).trash(None)


def clipboard_read(clipboard):
    atom = __import__('gi.repository', fromlist=['Gdk']).Gdk.Atom.intern('x-special/gnome-copied-files', False)
    data = clipboard.wait_for_contents(atom)
    if data and data.get_data():
        lines = bytes(data.get_data()).decode().splitlines()
        cut = lines.pop(0)=='cut'
    else:
        lines = clipboard.wait_for_uris() or []
        cut = False
    paths = [unquote(urlparse(uri).path) for uri in lines if uri.startswith('file://') and urlparse(uri).netloc in ('','localhost')]
    return paths, cut
