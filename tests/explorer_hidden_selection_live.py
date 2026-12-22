"""Explorer must not cut or rename a selected file that a search has hidden.

Loads companion/dist (or the folder given as the first argument) in a headless
Chromium with a fake WebKit bridge, selects old.txt, searches for new.txt,
Ctrl-clicks new.txt, then presses Ctrl+X and F2/Save. Only new.txt may be sent.
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
dist = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parent/'companion'/'dist'
chrome = os.environ.get('PLAYWRIGHT_EXECUTABLE') or next((str(p) for p in sorted(Path.home().glob(
    '.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell')))
    , None) or shutil.which('chromium') or sys.exit('No headless Chromium found')
with tempfile.TemporaryDirectory() as directory:
    page = Path(directory)/'dist'
    shutil.copytree(dist, page)
    shutil.copy(here/'explorer_hidden_selection_stub.js', page/'stub.js')
    html = (page/'index.html').read_text()
    (page/'index.html').write_text(html.replace('<script src="main.js">', '<script src="stub.js"></script><script src="main.js">'))
    dom = subprocess.run([chrome, '--virtual-time-budget=5000', '--dump-dom',
                          (page/'index.html').as_uri()], capture_output=True, text=True, timeout=60).stdout
match = re.search(r'<title>LOG:(.*?)</title>', dom)
assert match, 'test page did not finish'
sent = [json.loads(m) for m in json.loads(match.group(1).replace('&quot;', '"'))]
paths = {p for m in sent for p in m.get('paths', []) + [m.get('path')]}
assert [m['action'] for m in sent] == ['file-cut', 'file-rename'], sent
assert paths == {'/test/new.txt'}, sent
print('PASS: only the visible file was cut and renamed')
