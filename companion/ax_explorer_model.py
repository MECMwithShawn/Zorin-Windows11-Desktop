"""Local two-pane file operations, bounded inspection and private per-path preferences."""
from collections import defaultdict
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from urllib.parse import urlsplit

import file_transfer

COLORS = {'None': '', 'Red': '#dc5052', 'Orange': '#e58a26', 'Green': '#2e9c66',
          'Blue': '#4a96eb', 'Purple': '#a26ce3', 'Pink': '#e769aa'}
SORT = ('Name', 'Size', 'Modified', 'Type')
PREFS = Path.home() / '.local/state/zorin11-explorer/preferences.json'
SYNC = {b'local': 'Local', b'pinned': 'Pinned', b'online': 'Online',
        b'cloud': 'Online', b'syncing': 'Syncing', b'error': 'Error', b'paused': 'Paused'}


def network_uri(value):
    value = value.strip()
    parts = urlsplit(value)
    if (parts.scheme.lower() not in ('smb', 'sftp', 'davs') or not parts.hostname
            or parts.username is not None or parts.password is not None or '%' in parts.netloc
            or parts.query or parts.fragment or '\\' in value or len(value) > 1024
            or any(c.isspace() or not c.isprintable() for c in value)):
        raise ValueError('Use an smb://, sftp:// or davs:// address without credentials or query parameters.')
    if parts.port == 0:
        raise ValueError('Invalid port.')
    return value


def preferences(path=PREFS):
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise ValueError
        for key in ('views', 'tags'):
            if not isinstance(data.get(key, {}), dict):
                raise ValueError
        if not isinstance(data.get('network', []), list):
            raise ValueError
        return data
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        raise ValueError('Explorer preferences are unreadable. They have been left unchanged.') from None


def save(key, paths, value, path=PREFS):
    """Merge changes under a lock, even with multiple Explorer windows."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.resolve() != path:
        raise ValueError('Refusing a redirected preferences file.')
    with os.fdopen(os.open(path.with_suffix('.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = preferences(path)
        if key == 'network':
            saved = data.setdefault(key, [])
            uri = network_uri(value)
            if uri in saved:
                saved.remove(uri)
            else:
                saved.append(uri)
        elif key in ('views', 'tags'):
            bucket = data.setdefault(key, {})
            for target in paths:
                if value:
                    bucket[str(target)] = value
                else:
                    bucket.pop(str(target), None)
        else:
            raise ValueError('Unknown preference.')
        fd, staged = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(data, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(staged, path)
        finally:
            Path(staged).unlink(missing_ok=True)


def sync_badge(path):
    for key in ('user.axentra.onedrive.status', 'user.axentra.proton-drive.status'):
        try:
            return SYNC.get(os.getxattr(path, key, follow_symlinks=False), '')
        except OSError:
            continue
    return ''


def identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@dataclass(frozen=True)
class Entry:
    path: Path
    version: tuple
    color: str = ''
    tag: str = ''
    sync: str = ''

    @property
    def folder(self):
        return stat.S_ISDIR(self.version[2])

    @property
    def regular(self):
        return stat.S_ISREG(self.version[2])


def listing(folder, limit=5000, prefs=PREFS):
    root = Path(folder).expanduser().resolve(strict=True)
    settings = preferences(prefs)
    view = settings.get('views', {}).get(str(root), {})
    view = view if isinstance(view, dict) else {}
    tags = settings.get('tags', {})
    rows, skipped, truncated = [], 0, False
    with os.scandir(root) as entries:
        for item in entries:
            if item.name.startswith('.') and not view.get('hidden'):
                continue
            if len(rows) >= limit:
                truncated = True
                break
            try:
                item.name.encode('utf-8')
                info = item.stat(follow_symlinks=False)
            except (OSError, UnicodeError):
                skipped += 1
                continue
            path = Path(item.path)
            meta = tags.get(str(path), {})
            meta = meta if isinstance(meta, dict) else {}
            rows.append(Entry(path, identity(info), COLORS.get(str(meta.get('color')), ''),
                              str(meta.get('tag', ''))[:64], sync_badge(path)))
    sort = view.get('sort', 'Name')
    def key(item):
        name = item.path.name.casefold()
        return (not item.folder, {'Size': -item.version[3], 'Modified': -item.version[4],
                                 'Type': item.path.suffix.casefold()}.get(sort, name), name)
    return root, sorted(rows, key=key), view, skipped, truncated


def rename_plan(items, prefix='', find='', replace=''):
    changes = []
    for entry in items:
        name = entry.path.name
        new = prefix + (name.replace(find, replace) if find else name)
        if (not new.strip() or new in ('.', '..') or '/' in new or not new.isprintable()
                or len(os.fsencode(new)) > 255):
            raise ValueError('Enter a valid file name without slashes or control characters.')
        if new != name:
            changes.append((entry, entry.path.with_name(new)))
    if not changes:
        raise ValueError('No names would change.')
    if len({dst for _, dst in changes}) < len(changes):
        raise ValueError('Two items would get the same name.')
    return changes


def check_entry(entry):
    if not (entry.folder or entry.regular):
        raise ValueError('Select regular files or folders. Links and devices are excluded.')
    if entry.path.resolve(strict=True) != entry.path or identity(entry.path.lstat()) != entry.version:
        raise ValueError(f'Changed since the folder was opened. Refresh before continuing: {entry.path}')


def _check(entry, dst):
    check_entry(entry)
    if dst.parent.resolve(strict=True) != dst.parent or dst.name in ('', '.', '..'):
        raise ValueError('Destination folder has changed.')
    if entry.folder and entry.path in dst.parents:
        raise ValueError('A folder cannot be transferred into itself.')
    if os.path.lexists(dst):
        raise FileExistsError(f'An item already exists. Nothing will be overwritten: {dst}')


def tree_guard(entry):
    """Include descendants in undo checks. Never recurse across mounts or links."""
    check_entry(entry)
    if not entry.folder:
        return entry.version
    root = entry.path
    digest = hashlib.sha256()
    stack, count = [root], 0
    while stack:
        parent = stack.pop()
        if parent.resolve(strict=True) != parent:
            raise ValueError('A source folder became a link.')
        with os.scandir(parent) as entries:
            rows = []
            for item in entries:
                count += 1
                if count > 50000:
                    raise ValueError('This folder exceeds the 50,000-item safety limit. Use regular Explorer.')
                info = item.stat(follow_symlinks=False)
                if info.st_dev != entry.version[0] or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                    raise ValueError('Folder contains a mount, link or special file. Use regular Explorer.')
                rows.append((item.path, identity(info)))
        for name, version in sorted(rows):
            digest.update(repr((name, version)).encode())
            if stat.S_ISDIR(version[2]):
                stack.append(Path(name))
    check_entry(entry)
    return entry.version, digest.digest()


class _Copy(file_transfer.Transfer):
    def ask(self, problem):
        raise ValueError(problem.get('message') or 'Copy conflict. No files were replaced.')


@dataclass(frozen=True)
class Operation:
    action: str
    original: Entry
    result: Entry
    fingerprint: tuple
    source_fingerprint: tuple


def perform(action, entry, dst):
    """No-clobber publication. For copies, stage privately in the destination first."""
    _check(entry, dst)
    before = tree_guard(entry)
    if action == 'Copy':
        with tempfile.TemporaryDirectory(dir=dst.parent, prefix='.axentra-') as tmp:
            copy = _Copy([entry.path], tmp)
            copy.run()
            if copy.state != 'completed' or copy.warnings:
                raise ValueError((copy.problem or {}).get('message') or 'Could not preserve folder metadata.')
            if tree_guard(entry) != before:
                raise ValueError('Source changed during the copy.')
            _check(entry, dst)
            file_transfer.publish_new(Path(tmp) / entry.path.name, dst)
    elif action in ('Move', 'Rename'):
        _check(entry, dst)
        if entry.version[0] != dst.parent.stat().st_dev:
            raise ValueError('Use Copy between filesystems. Move only works on one filesystem.')
        file_transfer.publish_new(entry.path, dst)
    else:
        raise ValueError('Unknown action.')
    result = Entry(dst, identity(dst.lstat()))
    return Operation(action, entry, result, tree_guard(result), before)


def batch(action, changes):
    """Preflight first. Preserve undo data even after a partial batch."""
    completed = []
    try:
        for item, target in changes:
            _check(item, target)
        for item, target in changes:
            completed.append(perform(action, item, target))
    except (OSError, ValueError, RuntimeError) as exc:
        return completed, str(exc)
    return completed, ''


def undo(op):
    if tree_guard(op.result) != op.fingerprint:
        raise ValueError('Contents changed. The operation cannot be undone safely.')
    if op.action == 'Copy':
        if tree_guard(op.original) != op.source_fingerprint:
            raise ValueError('The source changed. Keep the copy and review manually.')
        from gi.repository import Gio
        if not Gio.File.new_for_path(str(op.result.path)).trash(None):
            raise ValueError('Trash is unavailable. The copy was left alone.')
    else:
        _check(op.result, op.original.path)
        file_transfer.publish_new(op.result.path, op.original.path)


def local_root(folder, mounts=Path('/proc/self/mountinfo')):
    """Do not hydrate cloud files or recursively traverse remote mounts."""
    best, filesystem = -1, ''
    for line in mounts.read_text(errors='replace').splitlines():
        fields, _, tail = line.partition(' - ')
        columns = fields.split()
        if len(columns) < 5 or not tail:
            continue
        point = Path(re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), columns[4]))
        if (point == folder or point in folder.parents) and len(point.parts) >= best:
            best, filesystem = len(point.parts), tail.split()[0]
    return filesystem in {'ext2', 'ext3', 'ext4', 'btrfs', 'xfs', 'zfs', 'tmpfs', 'overlay',
                          'exfat', 'vfat', 'ntfs3', 'f2fs', 'bcachefs'}


def file_hash(path, expected, deadline):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    digest = hashlib.sha256()
    with os.fdopen(fd, 'rb') as stream:
        if identity(os.fstat(fd)) != expected:
            raise ValueError('File changed during scan.')
        while chunk := stream.read(1024 * 1024):
            if time.monotonic() > deadline:
                raise TimeoutError
            digest.update(chunk)
        if identity(os.fstat(fd)) != expected:
            raise ValueError('File changed during scan.')
    return digest.digest()


def scan(folder, duplicates=False, limit=20000, byte_limit=1024**3, seconds=12):
    root = Path(folder).resolve(strict=True)
    if not local_root(root):
        raise ValueError('Choose a local folder. Cloud and network drives are excluded from automatic scans.')
    device = root.stat().st_dev
    deadline = time.monotonic() + seconds
    stack, seen, sizes, buckets = [root], set(), defaultdict(int), defaultdict(list)
    count, skipped, partial = 0, 0, False
    while stack:
        parent = stack.pop()
        try:
            if parent.resolve(strict=True) != parent:
                skipped += 1
                continue
            with os.scandir(parent) as entries:
                for item in entries:
                    if count >= limit or time.monotonic() > deadline:
                        partial = True
                        break
                    count += 1
                    if item.name.startswith('.'):
                        continue
                    try:
                        path = Path(item.path)
                        item.name.encode('utf-8')
                        info = item.stat(follow_symlinks=False)
                    except (OSError, UnicodeError):
                        skipped += 1
                        continue
                    if info.st_dev != device or info.st_ino in seen:
                        continue
                    seen.add(info.st_ino)
                    if stat.S_ISDIR(info.st_mode):
                        stack.append(path)
                    elif stat.S_ISREG(info.st_mode):
                        sizes[path.relative_to(root).parts[0]] += info.st_size
                        if duplicates and info.st_size:
                            buckets[info.st_size].append((path, identity(info)))
        except OSError:
            skipped += 1
        if partial:
            break
    matches = []
    for size, candidates in sorted(buckets.items()):
        if len(candidates) < 2:
            continue
        groups = defaultdict(list)
        for path, expected in candidates:
            if size > byte_limit or time.monotonic() > deadline:
                partial = True
                break
            byte_limit -= size
            try:
                if path.resolve(strict=True) != path:
                    raise ValueError()
                groups[file_hash(path, expected, deadline)].append(path)
            except (OSError, ValueError):
                skipped += 1
        matches.extend((size, items) for items in groups.values() if len(items) > 1)
    return sorted(sizes.items(), key=lambda p: -p[1]), matches, skipped, partial
