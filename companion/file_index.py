"""Private, per-user index of file names (and document words) for instant search.

The index stays in the user's cache folder, readable only by them. It can be
deleted at any time; the next update rebuilds it. Hidden items, links, build
folders and excluded folders are never recorded.
"""
import argparse
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import threading
import time
import unicodedata
import zipfile

from start_preferences import EXCLUDED_NAMES, excluded
from thumbnail_cache import beneath, unsafe_mounts

VERSION = 2  # 2: every index is built again once, without words left behind by an earlier version.
FULL_SECONDS = 24 * 3600
BATCH = 4000
# Finding one of these marks a programming project. Its thousands of source and
# asset files stay searchable, but rank below the user's own documents.
PROJECT = {'.git', '.hg', '.svn', 'package.json', 'Cargo.toml', 'pyproject.toml', 'setup.py', 'CMakeLists.txt',
           'go.mod', 'pom.xml', 'build.gradle', 'build.gradle.kts', 'Makefile', 'configure', 'meson.build'}
KINDS = {
    'document': 'pdf doc docx docm odt rtf txt md pages tex epub mobi xls xlsx xlsm ods csv tsv numbers ppt pptx odp key '
                'one xps djvu ics vcf eml msg',
    'image': 'jpg jpeg png gif webp bmp tif tiff heic heif svg avif ico raw cr2 cr3 nef arw dng psd xcf ai',
    'video': 'mp4 mkv mov avi webm m4v wmv flv mpg mpeg 3gp ts mts vob ogv',
    'music': 'mp3 flac wav m4a aac ogg oga opus wma aiff mid midi',
    'archive': 'zip 7z rar tar gz bz2 xz zst tgz iso img deb rpm appimage dmg exe msi apk jar',
    'code': 'py js jsx mjs cjs tsx rs c h cc cpp hpp cs java kt go rb php swift sh bash ps1 bat cmd lua sql html htm css scss '
            'json yaml yml toml xml ini cfg conf',
}
KIND_OF = {ext: kind for kind, names in KINDS.items() for ext in names.split()}
KIND_NAMES = ('other', 'folder', *KINDS)
TEXT = {'txt', 'md', 'csv', 'tsv', 'rtf', 'tex', 'eml'}
OFFICE = {'docx': r'word/document\.xml', 'docm': r'word/document\.xml', 'pptx': r'ppt/slides/slide\d+\.xml',
          'xlsx': r'xl/sharedStrings\.xml', 'xlsm': r'xl/sharedStrings\.xml', 'odt': r'content\.xml',
          'ods': r'content\.xml', 'odp': r'content\.xml'}
READABLE = TEXT | set(OFFICE) | {'pdf'}
WORDS = 300_000
DOCUMENT_BYTES = 40 * 1024 * 1024

SCHEMA = '''
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE dirs(id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, mtime INTEGER NOT NULL, project INTEGER NOT NULL);
CREATE TABLE files(id INTEGER PRIMARY KEY, dir INTEGER NOT NULL, name TEXT NOT NULL, ext TEXT NOT NULL, kind INTEGER NOT NULL,
                   size INTEGER NOT NULL, mtime REAL NOT NULL, project INTEGER NOT NULL, UNIQUE(dir, name));
CREATE INDEX files_kind ON files(kind, project, mtime);
CREATE INDEX files_ext ON files(ext, project, mtime);
CREATE TABLE contents(id INTEGER PRIMARY KEY, mtime REAL NOT NULL, size INTEGER NOT NULL);
CREATE VIRTUAL TABLE names USING fts5(text, content='', contentless_delete=1, detail=none, tokenize='trigram');
'''
WORDS_TABLE = '''CREATE VIRTUAL TABLE words USING fts5(text, content='', contentless_delete=1,
                                                      tokenize='porter unicode61 remove_diacritics 2', prefix='3')'''
SCHEMA += WORDS_TABLE + ';'


def location():
    return Path(os.environ.get('XDG_CACHE_HOME', str(Path.home()/'.cache')))/'zorin11-hub/search-index-v1.db'


def normalized(value):
    """Lower-case words without accents, each surrounded by single spaces."""
    value = ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))
    return ' ' + ' '.join(re.findall(r'\w+', value.replace('_', ' '))) + ' '


def indexed_text(name, directory):
    """A file is also found by the names of the two folders that hold it."""
    return normalized(name) + '|' + normalized(' '.join(Path(directory).parts[-2:]))


def extension(name):
    stem, dot, ext = name.rpartition('.')
    return ext.casefold() if dot and stem and len(ext) <= 12 else ''


def damage_note(path=None):
    return Path(path or location()).with_suffix('.damaged')


def damaged(error):
    """True when the index itself is broken, rather than busy, locked or out of space."""
    return isinstance(error, sqlite3.DatabaseError) and (not isinstance(error, sqlite3.OperationalError)
        or getattr(error, 'sqlite_errorcode', 0) & 0xff in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB))


def report(error, path=None):
    """Have the next update build the index again if this error means it is damaged."""
    if damaged(error):
        try:
            damage_note(path).touch()
        except OSError:
            pass


def discard(path):
    for suffix in ('', '-wal', '-shm'):
        Path(str(path) + suffix).unlink(missing_ok=True)
    damage_note(path).unlink(missing_ok=True)


def connect(path=None, readonly=False):
    path = Path(path or location())
    if readonly:
        connection = sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=2, check_same_thread=False)
        row = connection.execute("SELECT value FROM meta WHERE key='version'").fetchone()
        if not row or row[0] != str(VERSION):
            connection.close()
            raise sqlite3.DatabaseError('The search index needs to be rebuilt.')
        connection.execute('PRAGMA mmap_size=536870912')
        return connection
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise RuntimeError('The search index cannot be a link.')
    os.close(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600))
    path.chmod(0o600)
    connection = sqlite3.connect(path, timeout=60)
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('PRAGMA synchronous=NORMAL')
    connection.execute('PRAGMA cache_size=-65536')
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='meta'").fetchone():
        connection.executescript('BEGIN;' + SCHEMA + f"INSERT INTO meta VALUES('version','{VERSION}');COMMIT;")
    return connection


def writer(path=None):
    """Open for updating; a damaged or older index is disposable."""
    path = Path(path or location())
    try:
        connection = connect(path)
        if connection.execute("SELECT value FROM meta WHERE key='version'").fetchone() == (str(VERSION),):
            return connection
        connection.close()
    except sqlite3.OperationalError:
        raise  # Busy or a full disk: keep what is there.
    except sqlite3.DatabaseError:
        pass
    discard(path)
    return connect(path)


class Indexer:
    def __init__(self, connection, roots, exclusions=(), stopped=None, blocked=(), full=False, personal=(), scope=None):
        self.db, self.full = connection, full
        self.personal = {str(p) for p in personal}
        # A cloud pass owns only its own folder and never holds the database while waiting for it.
        self.scope, self.batch = scope and Path(scope), 1 if scope else BATCH
        self.roots = [Path(p) for p in roots]
        self.exclusions = {str(p) for p in exclusions}
        self.blocked = {str(p) for p in blocked}
        self.stopped = stopped or threading.Event()
        self.changes = self.pending = 0

    def commit(self, force=False):
        if self.pending >= self.batch or force:
            self.db.commit()
            self.pending = 0

    def allowed(self, path):
        return path not in self.exclusions and path not in self.blocked

    def forget_files(self, ids):
        for start in range(0, len(ids), 500):
            part = ids[start:start+500]
            marks = ','.join('?' * len(part))
            for table, column in (('names', 'rowid'), ('words', 'rowid'), ('contents', 'id'), ('files', 'id')):
                self.db.execute(f'DELETE FROM {table} WHERE {column} IN ({marks})', part)
            self.pending += len(part)
            self.changes += len(part)
            self.commit()

    def forget(self, path):
        """Drop a folder and everything recorded below it."""
        rows = self.db.execute('SELECT id FROM dirs WHERE path=? OR (path>? AND path<?)', (path, path+'/', path+'0')).fetchall()
        for (ident,) in rows:
            self.forget_files([r[0] for r in self.db.execute('SELECT id FROM files WHERE dir=?', (ident,))])
            self.db.execute('DELETE FROM dirs WHERE id=?', (ident,))

    def scan(self, path, project, known):
        """Record one folder's direct contents; returns its subfolders to visit."""
        # Read the time first: a change during the listing is seen again next time.
        mtime = os.stat(path, follow_symlinks=False).st_mtime_ns
        found, folders = {}, []
        with os.scandir(path) as entries:
            for entry in entries:
                name = entry.name
                if name in PROJECT and path not in self.personal:
                    project = 1
                if name.startswith('.') or name in EXCLUDED_NAMES:
                    continue
                try:
                    name.encode()  # Undecodable names cannot be shown or stored.
                    if entry.is_symlink() or not self.allowed(entry.path):
                        continue
                    folder = entry.is_dir(follow_symlinks=False)
                    if not folder and not entry.is_file(follow_symlinks=False):
                        continue
                    info = entry.stat(follow_symlinks=False)
                except (OSError, UnicodeEncodeError):
                    continue
                if folder:
                    folders.append(entry.path)
                ext = '' if folder else extension(name)
                kind = KIND_NAMES.index('folder' if folder else KIND_OF.get(ext, 'other'))
                found[name] = (ext, kind, 0 if folder else info.st_size, info.st_mtime)
        if known:
            ident = known[0]
            self.db.execute('UPDATE dirs SET mtime=?,project=? WHERE id=?', (mtime, project, ident))
        else:
            ident = self.db.execute('INSERT INTO dirs(path,mtime,project) VALUES(?,?,?)', (path, mtime, project)).lastrowid
        old = {row[1]: row for row in self.db.execute('SELECT id,name,kind,size,mtime,project FROM files WHERE dir=?', (ident,))} \
            if known else {}
        gone = [row for name, row in old.items() if name not in found or (row[2] == 1) != (found[name][1] == 1)]
        for row in gone:
            if row[2] == 1:
                self.forget(os.path.join(path, row[1]))
        self.forget_files([row[0] for row in gone])
        lost = {row[1] for row in gone}
        for name, (ext, kind, size, changed) in found.items():
            row = old.get(name) if name not in lost else None
            if row is None:
                new = self.db.execute('INSERT INTO files(dir,name,ext,kind,size,mtime,project) VALUES(?,?,?,?,?,?,?)',
                                      (ident, name, ext, kind, size, changed, project)).lastrowid
                self.db.execute('INSERT INTO names(rowid,text) VALUES(?,?)', (new, indexed_text(name, path)))
            elif row[3:] != (size, changed, project):
                self.db.execute('UPDATE files SET size=?,mtime=?,project=? WHERE id=?', (size, changed, project, row[0]))
            else:
                continue
            self.pending += 1
            self.changes += 1
        self.commit()
        return folders, project

    def edited(self):
        """Saving over a file leaves its folder unchanged, so look at the user's documents themselves."""
        blocked = [Path(p) for p in self.blocked]
        rows = self.db.execute('''SELECT f.id,d.path,f.name,f.size,f.mtime FROM files f JOIN dirs d ON d.id=f.dir
                                  WHERE f.kind=? AND f.project=0''', (KIND_NAMES.index('document'),)).fetchall()
        outside = {path: beneath(Path(path), blocked) for path in {row[1] for row in rows}}
        for ident, directory, name, size, mtime in rows:
            if self.stopped.is_set():
                break
            if outside[directory]:
                continue
            try:
                info = os.lstat(os.path.join(directory, name))
            except OSError:
                continue
            if (info.st_size, info.st_mtime) != (size, mtime):
                self.db.execute('UPDATE files SET size=?,mtime=? WHERE id=?', (info.st_size, info.st_mtime, ident))
                self.pending += 1
                self.changes += 1
                self.commit()

    def run(self):
        """Visit new and changed folders. Unchanged ones cost a single stat."""
        known = {path: (ident, mtime, project) for ident, path, mtime, project in
                 self.db.execute('SELECT id,path,mtime,project FROM dirs')}
        # Taken from the listings, so an interrupted first run resumes where it stopped.
        children = {}
        for path, name in self.db.execute('SELECT d.path,f.name FROM files f JOIN dirs d ON d.id=f.dir WHERE f.kind=1'):
            children.setdefault(path, []).append(os.path.join(path, name))
        seen, missing = set(), set()
        # Breadth-first, so the user's own folders are ready before deep trees.
        queue = [(str(root), 0) for root in self.roots if self.allowed(str(root))]
        while queue:
            if self.stopped.is_set():
                self.commit(True)
                return False
            level, queue = queue, []
            for path, project in level:
                if self.stopped.is_set():
                    break
                if path in seen:
                    continue
                seen.add(path)
                row = known.get(path)
                try:
                    if row and not self.full and os.stat(path, follow_symlinks=False).st_mtime_ns == row[1]:
                        project = row[2]
                        folders = [p for p in children.get(path, ()) if self.allowed(p)]
                    else:
                        folders, project = self.scan(path, project, row)
                except FileNotFoundError:
                    missing.add(path)
                    continue
                except OSError:
                    folders = children.get(path, ())  # Temporarily unreadable: keep what is known.
                queue.extend((folder, project) for folder in folders)
        if not self.stopped.is_set():
            # Folders outside the chosen locations, or newly excluded, leave the index.
            blocked = [Path(p) for p in self.blocked]
            for path in known:
                if self.scope and not beneath(Path(path), [self.scope]):
                    continue
                if path in missing or (path not in seen and not beneath(Path(path), blocked)):
                    self.forget(path)
            if not self.full and not self.scope:
                self.edited()
        self.commit(True)
        return not self.stopped.is_set()


def document_text(path, ext):
    """Read words from a local document with firm limits; never runs its contents."""
    if ext == 'pdf':
        result = subprocess.run(['pdftotext', '-q', '-l', '40', '-enc', 'UTF-8', '--', path, '-'], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
        return result.stdout[:WORDS * 4].decode('utf-8', 'ignore')[:WORDS]
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        if ext in TEXT:
            text = stream.read(WORDS)
            text = text.decode('utf-16' if text[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', 'ignore')
            return re.sub(r'\\[a-z]+-?\d* ?|[{}]', ' ', text) if ext == 'rtf' else text
        parts, left = [], WORDS * 8
        with zipfile.ZipFile(stream) as archive:
            for item in archive.infolist():
                if left > 0 and re.fullmatch(OFFICE[ext], item.filename):
                    with archive.open(item) as member:
                        data = member.read(left)
                    left -= len(data)
                    parts.append(html.unescape(re.sub(r'<[^<>]*>', ' ', data.decode('utf-8', 'ignore').replace('</w:t></w:r><w:r>', ''))))
        return ' '.join(parts)[:WORDS]


def read_documents(connection, stopped, available, seconds=None, within=None, blocked=(), choices=None):
    """Record the words in the user's documents, newest first.

    `choices` returns the current search settings, so a folder excluded meanwhile is not read."""
    readable = READABLE if shutil.which('pdftotext') else READABLE - {'pdf'}
    marks = ','.join('?' * len(readable))
    rows = connection.execute(
        f'''SELECT f.id,d.path||'/'||f.name,f.ext,f.mtime,f.size FROM files f JOIN dirs d ON d.id=f.dir
            LEFT JOIN contents c ON c.id=f.id WHERE f.ext IN ({marks}) AND f.project=0 AND f.size BETWEEN 1 AND ?
            AND (c.id IS NULL OR c.mtime!=f.mtime OR c.size!=f.size) ORDER BY f.mtime DESC''',
        (*readable, DOCUMENT_BYTES)).fetchall()
    deadline = time.monotonic() + seconds if seconds else None
    for count, (ident, path, ext, mtime, size) in enumerate(rows, 1):
        if stopped.is_set() or (deadline and time.monotonic() > deadline):
            break
        state = choices() if choices else None
        if state and not state['documentContents']:
            break
        if state and excluded(Path(path), state['exclusions']):
            continue
        try:
            if within and not beneath(Path(path), [within]) or not within and beneath(Path(path), blocked) \
                    or not available(path):
                continue
            text = document_text(path, ext)
        except Exception:
            text = ''  # Damaged files fail in many ways; one must never hold up the rest.
        connection.execute('BEGIN IMMEDIATE')
        row = connection.execute("SELECT d.path||'/'||f.name FROM files f JOIN dirs d ON d.id=f.dir WHERE f.id=?", (ident,)).fetchone()
        state = choices() if choices else None
        if row != (path,) or state and (not state['documentContents'] or excluded(Path(path), state['exclusions'])):
            connection.rollback()  # Removed, moved or excluded while it was being read.
            continue
        connection.execute('DELETE FROM words WHERE rowid=?', (ident,))
        if text.strip():
            connection.execute('INSERT INTO words(rowid,text) VALUES(?,?)', (ident, text))
        connection.execute('INSERT OR REPLACE INTO contents VALUES(?,?,?)', (ident, mtime, size))
        connection.commit()  # Never keep the index locked while the next file is read.


def forget_documents(connection):
    """Erase every recorded word, also from the unused parts of the file."""
    if not connection.execute('SELECT 1 FROM contents LIMIT 1').fetchone():
        return
    connection.execute('PRAGMA secure_delete=ON')
    connection.execute('BEGIN IMMEDIATE')
    connection.execute('DROP TABLE words')
    connection.execute(WORDS_TABLE)
    connection.execute('DELETE FROM contents')
    connection.commit()
    connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')


def scrub(connection):
    """Removed entries are only marked as removed; merging the lists drops them for good."""
    connection.execute('PRAGMA secure_delete=ON')
    for table in ('names', 'words'):
        connection.execute(f"INSERT INTO {table}({table}) VALUES('optimize')")
        connection.commit()
    connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')


def configuration(config=None):
    """The folders chosen in Settings > Search & Start."""
    from explorer import place_paths
    from start_preferences import Preferences
    config = Path(config or Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config')))/'zorin11-hub')
    return Preferences(config/'search-start.json', [p['path'] for p in place_paths()])


def settings_file():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config')))/'zorin11-hub/search-start.json'


class Choices:
    """The search settings as they are now; read again only after the file changes."""
    def __init__(self, load=configuration, file=None):
        self.load, self.file = load, Path(file or settings_file())
        self.mark, self.preferences = self.stamp(), load()

    def stamp(self):
        try:
            info = os.stat(self.file)
            return info.st_mtime_ns, info.st_ino, info.st_size
        except OSError:
            return None

    def __call__(self):
        mark = self.stamp()
        if mark != self.mark:
            self.mark, self.preferences = mark, self.load()
        return self.preferences.state


def update(preferences, path=None, stopped=None, full=False, blocked=None, cloud=None):
    """Bring the index up to date. Returns the number of changed entries."""
    stopped = stopped or threading.Event()
    path = Path(path or location())
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_suffix('.cloud.lock' if cloud else '.lock'), 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None  # Another update is already running.
        work = lambda: _update(preferences, path, stopped, full, blocked, cloud)
        if cloud:
            try:
                return work()
            except sqlite3.DatabaseError as error:
                report(error, path)  # The main update owns the file and builds it again.
                raise
        if damage_note(path).exists():
            discard(path)
        try:
            return work()
        except sqlite3.DatabaseError as error:
            if not damaged(error):
                raise
            discard(path)
            return work()


def _update(preferences, path, stopped, full, blocked, cloud):
    db = writer(path)
    try:
        state = preferences.snapshot()
        meta = dict(db.execute('SELECT key,value FROM meta'))
        stamp = 'cloud-full' if cloud else 'full'
        full = full or time.time() - float(meta.get(stamp, 0)) > FULL_SECONDS
        roots = preferences.search_roots()
        blocked = unsafe_mounts() if blocked is None else blocked
        if cloud:
            roots = [cloud] if any(beneath(Path(cloud), [Path(r)]) for r in roots) else []
            blocked = [p for p in blocked if p != Path(cloud)]
        # List the folders around a new or removed exclusion again, whether or not they changed.
        # Only the surrounding folders are kept here, so an excluded name isn't recorded either.
        around = sorted({str(Path(p).parent) for p in state['exclusions']})
        mark = hashlib.sha256(json.dumps(sorted(state['exclusions'])).encode()).hexdigest()
        rearranged = not cloud and meta.get('exclusions') != mark
        if rearranged:
            for folder in {*around, *json.loads(meta.get('around', '[]'))}:
                db.execute('UPDATE dirs SET mtime=0 WHERE path=?', (folder,))
        indexer = Indexer(db, roots, state['exclusions'], stopped, blocked=blocked, full=full,
                          personal=[Path.home(), *preferences.defaults, *roots], scope=cloud)
        finished = indexer.run()
        if finished:
            now = str(time.time())
            db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)', ('cloud-ready' if cloud else 'ready', now))
            if full:
                db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)', (stamp, now))
            if rearranged:
                db.executemany('INSERT OR REPLACE INTO meta VALUES(?,?)', (('exclusions', mark), ('around', json.dumps(around))))
            db.commit()
            if rearranged and 'exclusions' in meta and indexer.changes:
                scrub(db)
            if indexer.changes > 50000:
                db.execute('PRAGMA optimize')
        return indexer.changes
    finally:
        db.close()


def units(destination):
    script = str(Path(destination)/'file_index.py').replace('%', '%%').replace('\\', '\\\\').replace('"', '\\"')
    limits = '''Nice=15
IOSchedulingClass=idle
CPUWeight=20
MemoryMax=1G
TimeoutStartSec=2h
TimeoutStopSec=20
UMask=0077
'''
    return {
        'zorin11-search-index.service': f'''[Unit]
Description=Keep the Windows 11 file search index up to date
After=graphical-session.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 "{script}"
ExecStartPost=-/usr/bin/systemctl --user start --no-block zorin11-search-cloud.service
{limits}''',
        # Separate, because an unreachable cloud folder can make its reader wait forever.
        'zorin11-search-cloud.service': f'''[Unit]
Description=Add OneDrive names to the Windows 11 file search index

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 "{script}" --cloud
{limits}''',
        'zorin11-search-index.timer': '''[Unit]
Description=Refresh the Windows 11 file search index

[Timer]
OnStartupSec=45
OnUnitInactiveSec=10min
RandomizedDelaySec=20
Unit=zorin11-search-index.service

[Install]
WantedBy=timers.target
'''}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='List every folder again instead of only the changed ones')
    parser.add_argument('--cloud', action='store_true', help='Only visit the OneDrive folder')
    parser.add_argument('--names-only', action='store_true', help='Skip reading document contents')
    args = parser.parse_args()
    stopped = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stopped.set())
    choices = Choices()
    cloud = None
    if args.cloud:
        from explorer import _onedrive_folder
        cloud = _onedrive_folder()
        if not cloud or cloud not in unsafe_mounts():
            return  # Not set up, or an ordinary folder the normal pass covers.
    # Settings changed while this was running get their own pass, instead of waiting for the next one.
    for _ in range(5):
        before = choices.stamp()
        started = time.monotonic()
        choices()
        changed = update(choices.preferences, stopped=stopped, full=args.full, cloud=cloud)
        print(json.dumps(dict(changed=changed, seconds=round(time.monotonic()-started, 2))), flush=True)
        if stopped.is_set():
            return
        if not args.names_only:
            documents(choices, stopped, cloud)
        if stopped.is_set() or choices.stamp() == before:
            return


def documents(choices, stopped, cloud):
    from file_thumbnails import locally_available
    with open(location().with_suffix('.cloud-documents.lock' if cloud else '.documents.lock'), 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        connection = writer()
        try:
            if choices()['documentContents']:
                read_documents(connection, stopped, locally_available, within=cloud, blocked=unsafe_mounts(), choices=choices)
            if not choices()['documentContents']:
                forget_documents(connection)
        except sqlite3.DatabaseError as error:
            report(error)
            raise
        finally:
            connection.close()


if __name__ == '__main__':
    main()
