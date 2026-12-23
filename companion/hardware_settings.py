"""Read-only Settings queries and explicit hardware actions, off the GTK thread."""
from contextlib import closing
import csv
from datetime import datetime, date
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import tempfile
import time

import hardware_health as hw
from hardware_admin import HELPER, PROFILES

DB = hw.STATE/'health.sqlite'
SUPPORT = hw.STATE/'support.json'


def support(path=SUPPORT):
    try:
        if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077 or path.is_symlink():
            return {}
        data = json.loads(path.read_text())
        start, end = (date.fromisoformat(data[k]) for k in ('start','end'))
        fields = ('tag','code','plan','start','end','ship','country','service')
        out = {k:data[k][:180] for k in fields if isinstance(data.get(k), str)}
        out['status'] = 'Active' if start <= date.today() <= end else (
            'Expired' if date.today() > end else 'Upcoming')
        return out
    except (ValueError, KeyError, TypeError, OSError):
        return {}


def power():
    return dict(hw.profile(), installed=HELPER.is_file() and hw.SAVED.exists())


def select(name):
    if not isinstance(name, str) or name not in PROFILES or not power()['installed']:
        raise ValueError('The CPU profile helper is unavailable or the selection is invalid.')
    result = subprocess.run(['/usr/bin/pkexec', str(HELPER), name], timeout=120, capture_output=True)
    state = power()
    if result.returncode or state['mode'] != name or state['saved'] != name:
        raise RuntimeError('The CPU profile could not be verified. Check authorization and Intel P-state.')
    return state


def connect(path):
    return sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=3)


def incidents(since, limit, path=DB):
    if not path.exists():
        return []
    with closing(connect(path)) as db:
        return db.execute('SELECT t,category,detail FROM incidents WHERE t>=? ORDER BY t DESC LIMIT ?',
                          (since,limit)).fetchall()


def snapshot(path=DB):
    info = dict(power=power(), running=False)
    if not path.exists():
        return info
    now = int(time.time())
    with closing(connect(path)) as db:
        last = db.execute('SELECT t,data FROM samples ORDER BY t DESC LIMIT 1').fetchone()
        if not last:
            return info
        stamp, blob = last
        info.update(running=0 <= now-stamp < 20, stamp=stamp, latest=hw.decode(blob),
                    journal=dict(db.execute('SELECT * FROM status')).get('journal','unavailable'),
                    ras=Path('/run/systemd/system').exists() and ras_active())
        info['trend'] = db.execute('SELECT max(t),max(temp),max(core0) FROM samples WHERE t>=? '
                                   'GROUP BY t/15 ORDER BY t', (now-1800,)).fetchall()
        info['profiles'] = db.execute('SELECT profile,count(*),round(avg(temp),1),max(temp),max(core0) '
                                      'FROM samples WHERE t>=? GROUP BY profile', (now-hw.DAY,)).fetchall()
        info['events'] = incidents(now-7*hw.DAY, 8, path)
    return info


def ras_active():
    try:
        return subprocess.run(['/usr/bin/systemctl','is-active','--quiet','rasdaemon.service'],
                              timeout=2,capture_output=True).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def local(stamp):
    return datetime.fromtimestamp(stamp).astimezone().isoformat(timespec='seconds')


def csv_text(value):
    return "'"+value if value.lstrip().startswith(('=', '+', '-', '@')) else value


def export(path=DB, destination=None):
    """Export locally, without the private coverage file or device serial numbers."""
    if destination is None:
        from gi.repository import GLib
        # Named in the person's language, or moved elsewhere.
        destination = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS)
                           or Path.home()/'Documents')
    now = int(time.time())
    info = snapshot(path)
    if not info.get('latest'):
        raise ValueError('No hardware samples have been recorded yet.')
    destination.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=datetime.now().strftime('Hardware-%Y%m%d-%H%M%S-'),dir=destination))
    events = incidents(now-90*hw.DAY, -1, path)
    with (folder/'incidents.csv').open('x',newline='') as stream:
        out = csv.writer(stream)
        out.writerow(['time','source','message'])
        for t,kind,msg in events:
            out.writerow([local(t),kind,csv_text(msg)])
    with closing(connect(path)) as db, (folder/'samples.csv').open('x',newline='') as stream:
        out = csv.writer(stream)
        out.writerow(['time','profile','package_C','core0_C','cpu_busy_pct','cpu_W','package_throttle_ms_since_boot',
                      'core0_throttle_ms_since_boot','gpu_C','gpu_busy_pct','gpu_W','battery_health_pct',
                      'battery_cycles','fans_rpm','nvme_C','nvme_smart','cores_C','cores_throttle_ms_since_boot',
                      'threads_core_busy_pct_MHz','boot_id'])
        for t,blob in db.execute('SELECT t,data FROM samples WHERE t>=? ORDER BY t',(now-hw.DAY,)):
            row = hw.decode(blob)
            out.writerow([local(t),row['profile'],row['temp'],row['cores'].get('0'),row['busy'],row['watts'],
                          row['package_ms'],row['throttle'].get('0'),row['gpu'].get('temp'),row['gpu'].get('busy'),
                          row['gpu'].get('watts'),row['battery'].get('health'),row['battery'].get('cycles'),
                          *(json.dumps(row[k]) for k in ('fans','disks','smart','cores','throttle','threads')),row['boot']])
    pdf(folder/'Hardware.pdf',now,info,events)
    return folder


def pdf(path, now, info, events):
    import cairo
    latest = info['latest']
    dmi = Path('/sys/class/dmi/id')
    cpu = next((v.split(':',1)[1].strip() for v in hw.read(Path('/proc/cpuinfo')).splitlines()
                if v.startswith('model name') and ':' in v),platform.machine())
    surface = cairo.PDFSurface(str(path),612,792)
    cr = cairo.Context(surface)

    def line(y, text, size=11, bold=False):
        cr.set_source_rgb(*((.04,.29,.48) if bold else (.11,.17,.23)))
        cr.select_font_face('DejaVu Sans',cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(size)
        text = ' '.join(text.split())
        while text and cr.text_extents(text).width > 523:
            text = text[:-2]+'…'
        cr.move_to(42,y)
        cr.show_text(text)

    line(58,'Hardware health',24,True)
    line(84,f"{hw.read(dmi/'product_name')}   ·   {local(now)}")
    line(106,f"{cpu}   ·   BIOS {hw.read(dmi/'bios_version')}   ·   {platform.release()}")
    line(149,'CPU temperatures   /   Last 24 hours',14,True)
    line(175,'Each row shows the sample count, package average and peak, and Core 0 peak.',10)
    for n,(name,count,avg,peak,zero) in enumerate(info['profiles']):
        line(196+n*19,f"{name.title()}    ·    {count} samples    ·    Package {avg or '—'} / {peak or '—'} °C    ·    Core 0 {zero or '—'} °C")
    line(306,'Last recorded sample',14,True)
    line(330,local(info['stamp'])+'   ·   '+latest['profile'].title())
    line(350,f"Throttle time since boot (ms)     Package {latest['package_ms']}     Core 0 {latest['throttle'].get('0','—')}")
    line(370,f"Battery capacity   {latest['battery'].get('health','—')}% of design   ·   Cycles {latest['battery'].get('cycles','—')}")
    line(390,'NVMe   '+'   ·   '.join(f"{k}   {v.get('percentage_used','—')}% used life, {v.get('media_errors','—')} media errors"
                                       for k,v in latest['smart'].items()) if latest['smart'] else 'NVMe SMART unavailable')
    line(434,f'Hardware and stability events   /   90 days   /   {len(events)} records',14,True)
    for i,(t,category,message) in enumerate(events[:6]):
        line(462+i*38,local(t)+'    '+category,10,True)
        line(478+i*38,message,10)
    if not events:
        line(465,'No matching incidents recorded. Coverage depends on the available sensors and logs.')
    status = 'active' if info['ras'] else 'unavailable'
    logger = info['journal'] if info['running'] else 'offline'
    line(698,f'Machine-check recorder {status}   ·   Journal {logger}',10,True)
    line(718,'See samples.csv for 24 hours of readings and incidents.csv for event messages.',10)
    line(737,'Sensor readings and kernel reports alone cannot confirm a component failure.',10)
    surface.finish()
