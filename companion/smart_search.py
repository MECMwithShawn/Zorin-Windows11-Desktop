"""Understand a typed search and rank matching files from the local index.

Everything here is ordinary code working on the user's own index: no network,
no language model and no background process of its own.
"""
from datetime import datetime, timedelta
import math
import os
from pathlib import Path
import re
import sqlite3
import time
import unicodedata

from file_index import KIND_NAMES, KIND_OF, KINDS, connect, indexed_text, normalized
from start_preferences import excluded
from thumbnail_cache import beneath, unsafe_mounts

CANDIDATES = 1500
LIMIT = 200
CATEGORIES = {
    'document': 'document documents doc docs', 'image': 'image images photo photos picture pictures pic pics',
    'video': 'video videos movie movies clip clips', 'music': 'music song songs audio', 'archive': 'archive archives',
    'code': 'code', 'folder': 'folder folders directory',
}
CATEGORY_OF = {word: name for name, words in CATEGORIES.items() for word in words.split()}
GROUPS = {  # One word for several file types.
    'word': 'doc docx docm odt', 'excel': 'xls xlsx xlsm ods csv', 'spreadsheet': 'xls xlsx xlsm ods csv',
    'spreadsheets': 'xls xlsx xlsm ods csv', 'powerpoint': 'ppt pptx odp', 'slides': 'ppt pptx odp key',
    'pdfs': 'pdf', 'jpg': 'jpg jpeg', 'jpeg': 'jpg jpeg', 'tif': 'tif tiff', 'htm': 'htm html', 'html': 'htm html',
}
SAME = [  # Words people use for the same document.
    ('resume', 'cv', 'curriculum vitae'), ('invoice', 'receipt', 'bill'), ('tax', 'taxes', '1040', 'w2'),
    ('screenshot', 'screen shot', 'snip'), ('photo', 'picture', 'img'), ('license', 'licence'),
    ('contract', 'agreement'), ('letter', 'ltr'), ('presentation', 'slides', 'deck'), ('budget', 'expenses'),
]
FILLER = set('a an the my of in for with and from to find show me search file files all that i on by named called'.split())
DAYS = {'any': None, 'today': 1, 'week': 7, 'month': 31, 'year': 365}
LETTERS = 'abcdefghijklmnopqrstuvwxyz'
# Writing without spaces between words, by the start of its letters' Unicode names.
UNSPACED = ('CJK', 'HIRAGANA', 'KATAKANA', 'HANGUL', 'THAI', 'LAO', 'KHMER', 'MYANMAR')
# Every three letters in a row that the index holds, with the files they are in.
PIECES = 'CREATE VIRTUAL TABLE temp.pieces USING fts5vocab(main, names, instance)'


def types_for(word):
    """File types meant by a word such as pdf, .docx or excel."""
    word = word.casefold().removeprefix('*').removeprefix('.')
    if word in GROUPS:
        return GROUPS[word].split()
    # Short everyday words (key, one, ai, c, go) are names, not types, unless typed as .key
    return [word] if word in KIND_OF and word not in ('key', 'one', 'ai', 'go', 'c', 'h', 'image', 'pages', 'numbers', 'raw') else []


def period(words, now=None):
    """'last week' and similar: (words used, start, end, label)."""
    today = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    if words[0] == 'today':
        return 1, today, None, 'Today'
    if words[0] == 'yesterday':
        return 1, today - timedelta(1), today, 'Yesterday'
    if len(words) > 1 and words[0] in ('this', 'last', 'past') and words[1] in ('week', 'month', 'year'):
        monday, first, january = today - timedelta(today.weekday()), today.replace(day=1), today.replace(month=1, day=1)
        start = {'week': monday, 'month': first, 'year': january}[words[1]]
        label = f'{words[0]} {words[1]}'.capitalize()
        if words[0] == 'this':
            return 2, start, None, label
        if words[0] == 'past':
            return 2, today - timedelta({'week': 7, 'month': 31, 'year': 365}[words[1]]), None, label
        earlier = {'week': start - timedelta(7), 'month': (start - timedelta(1)).replace(day=1),
                   'year': start.replace(year=start.year - 1)}[words[1]]
        return 2, earlier, start, label
    return None


def parse(query, now=None):
    """Split a query into words to find and what the words say about type or date."""
    result = dict(terms=[], exts=[], category=None, since=None, until=None, labels=[])
    query = re.sub(r'(?<=\w)\+(?=\w)', ' + ', query[:160])
    words = [w for w in re.split(r'[\s,;]+', query.strip()) if w and w not in ('+', '&', '|')]
    plain = [w.casefold() for w in words]
    keep, index = [], 0
    while index < len(words):
        word = plain[index].removeprefix('+')
        when = period(plain[index:], now)
        key, colon, value = word.partition(':')
        if when and len(words) > when[0]:
            used, start, end, label = when
            result.update(since=start.timestamp(), until=end and end.timestamp())
            result['labels'].append(label)
            index += used
            continue
        index += 1
        if colon and key in ('type', 'kind', 'ext', 'filetype') and value:
            word = value
        explicit = word is value or word.startswith(('.', '*.'))
        types = types_for(word)
        if explicit and not types and re.fullmatch(r'(\*?\.)?[a-z0-9]{1,8}', word) and word not in CATEGORY_OF:
            types = [word.removeprefix('*').removeprefix('.')]
        if types and (explicit or len(words) > 1):
            result['exts'] = list(dict.fromkeys(result['exts'] + types))
            continue
        if word in CATEGORY_OF and (explicit or len(words) > 1) and not result['category']:
            result['category'] = CATEGORY_OF[word]
            continue
        keep.append(word)
    terms = [t for word in keep for t in normalized(word).split()]
    result['exact'] = [w for w in keep if re.fullmatch(r'\w{1,3}(\+\+|#)', w)]
    result['terms'] = [t for t in terms if t not in FILLER] or (terms if not (result['exts'] or result['category'] or result['since']) else [])
    if result['exts']:
        result['labels'].insert(0, ', '.join(e.upper() for e in result['exts'][:3]))
    elif result['category']:
        result['labels'].insert(0, {'image': 'Photos', 'music': 'Music', 'code': 'Code'}.get(result['category'], result['category'].capitalize() + 's'))
    return result


def literal(query):
    return dict(terms=normalized(query[:160]).split(), exts=[], category=None, since=None, until=None, labels=[])


def alternatives(term):
    return [term, *(other for group in SAME if term in group for other in group if other != term)]


def unspaced(term):
    return any(unicodedata.name(c, '').startswith(UNSPACED) for c in term)


def short(term):
    """Too short for grams(): one letter, or two that may be found in the middle of a name."""
    return len(term) == 1 or len(term) == 2 and unspaced(term)


def narrow(wanted):
    """Conditions for short words, and for names such as C++ and C#."""
    conditions, values = [], []
    for term in filter(short, wanted['terms']):
        # All pieces that begin with the word; a space first means the start of a word.
        first = term if unspaced(term) else ' ' + term
        conditions.append('f.id IN (SELECT doc FROM pieces WHERE term>=? AND term<?)')
        values += [first, first + '\U0010ffff']
    for exact in wanted.get('exact', ()):
        conditions.append("f.name LIKE ? ESCAPE '\\'")
        values.append('%' + re.sub(r'([%_\\])', r'\\\1', exact) + '%')
    return ''.join(' AND ' + c for c in conditions), values


def grams(text):
    """Every three-letter piece of a word; short words match where a word starts."""
    if len(text) < 3:
        return [' ' + text] if len(text) == 2 else []
    return list(dict.fromkeys(text[i:i+3] for i in range(len(text) - 2)))


def expression(term, others=True):
    choices = []
    for option in alternatives(term) if others else [term]:
        # A synonym must be a whole word: 'cv' should not find 'mcvean'.
        pieces = grams(option if option == term else f' {option} ')
        if pieces:
            choices.append(' AND '.join(f'"{p}"' for p in pieces))
    return '(' + ' OR '.join(f'({c})' for c in choices) + ')' if choices else ''


def found(text, term):
    """2 when a word starts with the term, 1 inside a word, 0.5 for a synonym."""
    if ' ' + term in text:
        return 2
    if (len(term) > 2 or not term.isascii()) and term in text:
        return 1
    return .5 if any(f' {other} ' in text for other in alternatives(term)[1:]) else 0


def filters(wanted, category, ext, since):
    conditions, values = [], []
    exts = [ext] if ext else wanted['exts']
    if exts:
        conditions.append(f"f.ext IN ({','.join('?' * len(exts))})")
        values += exts
    category = category or wanted['category']
    if category == 'file':
        conditions.append('f.kind!=1')
    elif category:
        conditions.append('f.kind=?')
        values.append(KIND_NAMES.index(category))
    if since or wanted['since']:
        conditions.append('f.mtime>=?')
        values.append(max(since or 0, wanted['since'] or 0))
    if wanted['until']:
        conditions.append('f.mtime<?')
        values.append(wanted['until'])
    return ''.join(' AND ' + c for c in conditions), values


COLUMNS = 'f.id,f.name,d.path,f.ext,f.kind,f.size,f.mtime,f.project'


def score(name, directory, terms, kind, modified, project, inside, now):
    text = indexed_text(name, directory)
    own, _, folder = text.partition('|')
    hits = []
    for term in terms:
        value = found(own, term)
        place = found(folder, term) if not value else 0
        if not value and not place and term not in inside:
            return None
        hits.append((value, place))
    phrase = ' '.join(terms)
    stem = own.strip() if kind == 1 else normalized(name.rpartition('.')[0] or name).strip()
    if not terms:
        value = 0
    elif stem == phrase:
        value = 100
    elif len(terms) == 1 and name.casefold().endswith('.' + phrase) and kind != 1:
        value = 104  # 'png' alone means PNG files
    elif stem.startswith(phrase + ' '):
        value = 78
    elif f' {phrase} ' in own:
        value = 74
    elif all(h[0] == 2 for h in hits):
        value = 64
    elif all(h[0] for h in hits):
        value = 50 if all(h[0] >= 1 for h in hits) else 46
    elif any(h[0] for h in hits):
        value = 38
    elif any(h[1] for h in hits):
        value = 30
    else:
        value = 32
    value += 12 * math.exp(-max(0, now - modified) / (120 * 86400))
    value += {'document': 10, 'folder': 5, 'image': 4, 'video': 4, 'music': 3, 'archive': 1}.get(KIND_NAMES[kind], -4)
    value -= min(8, .8 * max(0, directory.count('/') - 4))
    return value - (22 if project else 0)


def corrections(db, term, where, values):
    """Words one keystroke away that occur in the index, most frequent first."""
    if len(term) < 4 or not term.isascii() or not term.isalpha():
        return []
    options = {term[:i] + term[i+1:] for i in range(len(term))}
    options |= {term[:i] + term[i+1] + term[i] + term[i+2:] for i in range(len(term) - 1)}
    options |= {term[:i] + c + term[i+k:] for i in range(len(term) + 1) for c in LETTERS for k in (0, 1)}
    ranked = []
    for option in options - {term}:
        pieces = ' AND '.join(f'"{p}"' for p in grams(f' {option} '))
        count = sum(option in normalized(name) for (name,) in db.execute(
            f'SELECT f.name FROM names JOIN files f ON f.id=names.rowid WHERE names MATCH ? AND f.project=0{where} LIMIT 40', (pieces, *values)))
        # Swapped letters are the likeliest slip.
        if count:
            ranked.append((count + 15 * (sorted(option) == sorted(term)), option))
    return [option for _, option in sorted(ranked, reverse=True)[:3]]


def rows_for(db, wanted, where, values, sort):
    order = {'newest': 'f.mtime DESC', 'largest': 'f.size DESC'}.get(sort)
    if not wanted['terms']:
        if wanted.get('recent'):
            where += ' AND f.kind IN (2,3,4,5)'  # Documents, photos, videos and music.
        return db.execute(f"SELECT {COLUMNS} FROM files f JOIN dirs d ON d.id=f.dir WHERE f.project=0{where} "
                          f"ORDER BY {order or 'f.mtime DESC'} LIMIT {CANDIDATES}", values).fetchall()
    match = ' AND '.join(filter(None, (expression(t) for t in wanted['terms'] if not short(t))))
    extra, more = narrow(wanted)
    if not match and not extra:
        return []
    first = wanted['terms'][0]
    return db.execute(
        f'''SELECT {COLUMNS} FROM {'names JOIN files f ON f.id=names.rowid' if match else 'files f'} JOIN dirs d ON d.id=f.dir
            WHERE {'names MATCH ?' if match else '1'}{where}{extra}
            ORDER BY {order or 'lower(substr(f.name,1,?))=? DESC,f.project,f.kind IN (0,7),f.mtime DESC'} LIMIT {CANDIDATES}''',
        (*([match] if match else []), *values, *more, *(() if order else (len(first), first)))).fetchall()


def document_rows(db, wanted, where, values):
    """Files whose words, together with their name, contain every term."""
    matches = {}
    for term in wanted['terms']:
        if len(term) < 2:
            return [], {}
        options = ' OR '.join(f'"{o}"' + ('*' if o == term and len(o) > 3 else '') for o in alternatives(term))
        for (ident,) in db.execute('SELECT rowid FROM words WHERE words MATCH ? ORDER BY rank LIMIT 3000', (options,)):
            matches.setdefault(ident, set()).add(term)
    # Most matching words first; the rest must come from the name.
    idents = sorted(matches, key=lambda i: -len(matches[i]))[:CANDIDATES]
    rows = []
    for start in range(0, len(idents), 500):
        part = idents[start:start+500]
        rows += db.execute(f"SELECT {COLUMNS} FROM files f JOIN dirs d ON d.id=f.dir WHERE f.id IN ({','.join('?' * len(part))}){where}",
                           (*part, *values)).fetchall()
    return rows, matches


def collect(db, wanted, category, ext, since, sort, now):
    where, values = filters(wanted, category, ext, since)
    rows = rows_for(db, wanted, where, values, sort)
    limited = len(rows) == CANDIDATES
    inside = {}
    if wanted['terms'] and category != 'folder' and not wanted.get('exact') and db.execute('SELECT 1 FROM contents LIMIT 1').fetchone():
        more, inside = document_rows(db, wanted, where, values)
        known = {row[0] for row in rows}
        rows += [row for row in more if row[0] not in known]
    ranked = []
    for ident, name, directory, extension, kind, size, modified, project in rows:
        value = score(name, directory, wanted['terms'], kind, modified, project, inside.get(ident, ()), now)
        if value is not None:
            text = indexed_text(name, directory)
            within = bool(wanted['terms']) and not all(found(text, t) for t in wanted['terms'])
            ranked.append((value, dict(kind='folder' if kind == 1 else 'file', key='path:' + os.path.join(directory, name),
                path=os.path.join(directory, name), name=name, description=directory, folder=kind == 1, size=size,
                modified=modified, ext=extension, category=KIND_NAMES[kind], inside=within, score=round(value, 1))))
    key = {'newest': lambda r: -r[1]['modified'], 'largest': lambda r: -r[1]['size']}.get(sort, lambda r: (-r[0], r[1]['name'].casefold()))
    ranked.sort(key=key)
    return [item for _, item in ranked], limited


def fresh(items, blocked, limit, exclusions=()):
    """Drop files removed since the last update and use their current size and time."""
    result = []
    for item in items:
        if len(result) == limit:
            break
        if excluded(Path(item['path']), exclusions):
            continue  # Excluded a moment ago and not yet dropped from the index.
        if beneath(Path(item['path']), blocked):
            item['online'] = True  # Never wait for, or download from, a cloud folder while typing.
        else:
            try:
                info = os.lstat(item['path'])
            except OSError:
                continue
            item.update(modified=info.st_mtime, size=0 if item['folder'] else info.st_size)
        result.append(item)
    return result


def search(query, cancelled, *, category=None, ext=None, modified='any', sort='best', exact=False, limit=LIMIT, index=None, now=None,
           exclusions=(), recent=False):
    """Matching files and folders. Raises sqlite3.Error or OSError when there is no usable index."""
    started, now = time.perf_counter(), now or time.time()
    if category not in (None, 'file', *CATEGORIES) or modified not in DAYS or sort not in ('best', 'newest', 'largest'):
        raise ValueError('Unknown search filter.')
    if ext is not None and not re.fullmatch(r'[a-z0-9]{1,12}', str(ext)):
        raise ValueError('Unknown file type.')
    since = None
    if modified == 'today':
        since = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    elif DAYS[modified]:
        since = now - DAYS[modified] * 86400
    db = connect(index, readonly=True)
    try:
        db.set_progress_handler(cancelled.is_set, 50000)
        db.execute(PIECES)
        ready = db.execute("SELECT value FROM meta WHERE key='ready'").fetchone() is not None
        wanted = literal(query) if exact else parse(query, datetime.fromtimestamp(now))
        if category:
            wanted['category'] = None
        wanted['recent'] = recent
        items, limited = collect(db, wanted, category, ext, since, sort, now)
        corrected, partial = None, False
        if not items and wanted['labels']:
            # Nothing of that type or date: the words may simply be part of a name.
            plain = literal(query)
            items, limited = collect(db, plain, category, ext, since, sort, now)
            wanted = plain if items else wanted
        if not items and wanted['terms'] and not exact:
            where, values = filters(wanted, category, ext, since)
            for position, term in enumerate(wanted['terms']):
                match = expression(term)
                if items or match and db.execute('SELECT 1 FROM names WHERE names MATCH ? LIMIT 1', (match,)).fetchone():
                    continue
                for option in corrections(db, term, where, values):
                    again = dict(wanted, terms=[*wanted['terms'][:position], option, *wanted['terms'][position+1:]])
                    items, limited = collect(db, again, category, ext, since, sort, now)
                    if items:
                        wanted, corrected = again, ' '.join(again['terms'])
                        break
            if not items and 1 < len(wanted['terms']) <= 6:
                # No file has every word: offer the ones missing just one.
                partial, seen = True, set()
                for position in range(len(wanted['terms'])):
                    again = dict(wanted, terms=wanted['terms'][:position] + wanted['terms'][position+1:])
                    more, _ = collect(db, again, category, ext, since, sort, now)
                    items += [item for item in more[:60] if item['key'] not in seen]
                    seen.update(item['key'] for item in items)
                items.sort(key=lambda item: -item['score'])
        types = []
        for item in items:
            if item['ext'] and item['ext'] not in types:
                types.append(item['ext'])
        documents = db.execute('SELECT count(*) FROM contents').fetchone()[0]
        items = fresh(items, unsafe_mounts(), limit, exclusions)
        return dict(results=items, limited=limited, types=types[:8], understood=wanted['labels'], corrected=corrected, partial=partial and bool(items),
                    ready=ready, documents=documents, milliseconds=round((time.perf_counter() - started) * 1000, 1))
    except sqlite3.OperationalError:
        if cancelled.is_set():
            return dict(results=[], limited=False, types=[], understood=[], corrected=None, partial=False, ready=True, documents=0, milliseconds=0)
        raise
    finally:
        db.close()
