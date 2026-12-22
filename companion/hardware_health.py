"""Five-second hardware records. Runs as the desktop owner, never as root."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import zlib

STATE = Path.home()/'.local/state/zorin11-hardware'
CPU = Path('/sys/devices/system/cpu')
HWMON = Path('/sys/class/hwmon')
SAVED = Path('/etc/zorin11-cpu-profile')
DAY = 86400
INTERVAL = 5
FAULTS = {
    'CPU machine check': r'\bmachine check (?:exception|errors? logged)|\bmce:.*(?:bank [0-9]|error|hardware)|\bmce_record:\s|\bmcgstatus=|\bbank=[0-9a-f]+.*status=|\bMCE event\b|\bCPU \d+: Machine Check',
    'Memory': r'\bEDAC\b.*(?:\b[CU]E\b|corrected|uncorrected)|(?:corrected|uncorrected) (?:memory )?errors? on |memory failure:|memory error:|\bextlog_mem_event:',
    'GPU': r'NVRM: Xid|GPU has fallen off|GPU HANG|GPU reset (?:failed|begin)',
    'NVMe': r'nvme\d+.*(?:I/O .*timeout|reset controller|media error|critical warning)',
    'Kernel stability': r'kernel panic|watchdog:.*(?:lockup|locked up)|BUG: soft lockup|blocked for more than \d+ seconds|\bOops:|uncleanly shut down|unclean shutdown|unexpected shutdown',
    'Hardware': r'\[Hardware Error\]|AER:.*(?:corrected|uncorrected|fatal).*error|aer_event:|\bmc_event:|non_standard_event:',
}


def read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ''


def number(p):
    try:
        return int(read(p))
    except ValueError:
        return None


def profile():
    p = CPU/'intel_pstate'
    off, cap = number(p/'no_turbo'), number(p/'max_perf_pct')
    mode = 'unavailable' if None in (off, cap) else 'custom'
    if off == 1:
        mode = 'cool'
    elif off == 0:
        mode = {70:'balanced', 100:'performance'}.get(cap, 'custom')
    return dict(mode=mode, cap=cap, off=off, saved=read(SAVED))


def smart():
    try:
        data = json.loads(read(Path('/run/zorin11-nvme.json')))
        if 0 <= time.time()-data['time'] < 7200:
            return data['drives']
    except (KeyError, ValueError, TypeError):
        pass
    return {}


def battery():
    for bat in Path('/sys/class/power_supply').glob('BAT*'):
        for key in ('energy', 'charge'):
            full = number(bat/(key+'_full'))
            design = number(bat/(key+'_full_design'))
            if full and design:
                return dict(health=round(100*full/design, 1), cycles=number(bat/'cycle_count'),
                            full=full, design=design, unit='µWh' if key=='energy' else 'µAh',
                            level=number(bat/'capacity'))
    return {}


def gpu():
    for card in Path('/sys/class/drm').glob('card[0-9]*'):
        dev = card/'device'
        if '-' in card.name or read(dev/'power/runtime_status') != 'active':
            continue
        if read(dev/'vendor') == '0x10de':
            try:
                proc = subprocess.run(['/usr/bin/nvidia-smi',
                    '--query-gpu=temperature.gpu,utilization.gpu,power.draw',
                    '--format=csv,noheader,nounits'], text=True, capture_output=True, timeout=2)
                vals = proc.stdout.splitlines()[0].split(',')
                if proc.returncode == 0:
                    return {k:float(v) for k,v in zip(('temp','busy','watts'), vals)
                            if re.fullmatch(r'\s*\d+(?:\.\d+)?\s*', v)}
            except (OSError, IndexError, subprocess.TimeoutExpired):
                pass
        elif (busy := number(dev/'gpu_busy_percent')) is not None:
            return dict(busy=busy)
    return {}


def sensors():
    cores, disks, fans, package = {}, {}, {}, None
    for chip in HWMON.glob('hwmon*'):
        name = read(chip/'name')
        if read(chip/'device/power/runtime_status') == 'suspended':
            continue
        if name in ('coretemp','k10temp','nvme'):
            for path in chip.glob('temp*_input'):
                label = read(path.with_name(path.name.replace('input','label')))
                value = number(path)
                if value is None or not 0 < value < 150000:
                    continue
                t = round(value/1000, 1)
                if label.startswith('Core '):
                    cores[label[5:]] = t
                elif label.startswith('Package') or label in ('Tctl','Tdie'):
                    package = t
                elif name == 'nvme' and path.name == 'temp1_input':
                    disks[(chip/'device').resolve().name] = t
        group = {}
        for path in sorted(chip.glob('fan*_input')):
            rpm = number(path)
            if rpm is not None and 0 <= rpm < 60000:
                label = read(path.with_name(path.name.replace('input','label'))) or 'Fan'
                group[label+' '+path.name[3:-6]] = rpm
        # The same fans may be exposed by multiple Dell drivers.
        if group:
            fans[name] = group
    return package, cores, disks, fans.get('alienware_wmi') or max(fans.values(), key=len, default={})


def utilization(previous, current):
    if previous:
        elapsed = current[0]-previous[0]
        idle = current[1]-previous[1]
        if 0 <= idle <= elapsed and elapsed:
            return round(100*(elapsed-idle)/elapsed, 1)


class Sampler:
    def __init__(self):
        self.last = {}
        self.energy = None
        self.rapl = Path('/sys/class/powercap/intel-rapl:0')
        self.boot = read(Path('/proc/sys/kernel/random/boot_id'))

    def sample(self):
        temp, cores, disks, fans = sensors()
        threads, throttle = {}, {}
        busy = None
        for row in read(Path('/proc/stat')).splitlines():
            if not row.startswith('cpu'):
                break
            name, *ticks = row.split()
            counts = list(map(int,ticks[:8]))
            pair = (sum(counts), sum(counts[3:5]))
            usage = utilization(self.last.get(name), pair)
            self.last[name] = pair
            if name == 'cpu':
                busy = usage
                continue
            path = CPU/name
            cid = read(path/'topology/core_id') or name[3:]
            freq = number(path/'cpufreq/scaling_cur_freq')
            threads[name[3:]] = [cid, usage, round(freq/1000) if freq else None]
            if cid not in throttle:
                throttle[cid] = number(path/'thermal_throttle/core_throttle_total_time_ms')
        watts = None
        energy = number(self.rapl/'energy_uj')
        now = time.monotonic()
        if energy is not None:
            if self.energy:
                old, then = self.energy
                delta = energy-old
                if delta < 0:
                    delta += number(self.rapl/'max_energy_range_uj') or 0
                if delta >= 0 and 0 < now-then < 15:
                    watts = round(delta/(now-then)/1e6, 2)
            self.energy = (energy, now)
        return dict(boot=self.boot, profile=profile()['mode'], temp=temp, busy=busy, watts=watts,
                    cores=cores, threads=threads, throttle=throttle, fans=fans, disks=disks,
                    package_ms=number(CPU/'cpu0/thermal_throttle/package_throttle_total_time_ms'),
                    gpu=gpu(), battery=battery(), smart=smart())


def database(state=STATE):
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(state/'health.sqlite', timeout=10)
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=NORMAL;
        CREATE TABLE IF NOT EXISTS samples (
            t INTEGER PRIMARY KEY, profile TEXT, temp REAL, core0 REAL, busy REAL, data BLOB);
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY, t INTEGER, category TEXT, detail TEXT);
        CREATE INDEX IF NOT EXISTS incident_time ON incidents(t);
        CREATE TABLE IF NOT EXISTS status (key TEXT PRIMARY KEY, value TEXT);
    """)
    return db


def save(db, stamp, data):
    db.execute('INSERT OR REPLACE INTO samples VALUES(?,?,?,?,?,?)',
               (stamp,data['profile'],data['temp'],data['cores'].get('0'),data['busy'],
                zlib.compress(json.dumps(data,separators=(',',':')).encode(), 1)))


def prune(db, stamp):
    db.execute('DELETE FROM samples WHERE t < ?', (stamp-90*DAY,))


def decode(blob):
    return json.loads(zlib.decompress(blob))


def classify(message):
    return next((k for k,pattern in FAULTS.items() if re.search(pattern,message,re.I)), None)


def record(db, key, stamp, category, detail):
    with db:
        new = db.execute('INSERT OR IGNORE INTO incidents VALUES(?,?,?,?)',
                         (key, stamp, category, detail[:1500])).rowcount
        count, = db.execute('SELECT count(*) FROM incidents WHERE category=? AND t BETWEEN ? AND ?',
                            (category,stamp-600,stamp)).fetchone()
    if new and stamp >= time.time()-60 and count in (1,3) and shutil.which('notify-send'):
        try:
            subprocess.run(['notify-send','--app-name=Hardware Health','Hardware Health',
                            f'{category} · {count} event(s) in 10 minutes. See Settings → Diagnostics.'],
                           timeout=3, capture_output=True)
        except (OSError, subprocess.TimeoutExpired):
            pass


def watch():
    db = database()
    while True:
        last = db.execute('SELECT max(t) FROM samples').fetchone()[0]
        start = max(int(time.time())-DAY, (last or int(time.time()))-120)
        command = ['/usr/bin/journalctl','--follow','--no-tail','--quiet','-o','json',
                   '--output-fields=MESSAGE','--since=@'+str(start),
                   '--case-sensitive=no','--grep='+'|'.join(FAULTS.values()),
                   '_TRANSPORT=kernel','+','_SYSTEMD_UNIT=rasdaemon.service',
                   '+','SYSLOG_IDENTIFIER=systemd-journald']
        try:
            with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
                with db:
                    db.execute("INSERT OR REPLACE INTO status VALUES('journal','watching')")
                for row in proc.stdout:
                    try:
                        event = json.loads(row)
                        msg = event['MESSAGE']
                        tag = classify(msg)
                        if tag:
                            record(db,event['__CURSOR'],int(event['__REALTIME_TIMESTAMP'])//1000000,tag,msg)
                    except (ValueError,TypeError,KeyError):
                        continue
        except OSError:
            pass
        with db:
            db.execute("INSERT OR REPLACE INTO status VALUES('journal','unavailable')")
        time.sleep(30)


def main():
    if os.geteuid() == 0:
        raise SystemExit('Run the hardware logger as your desktop user.')
    os.umask(0o077)
    db = database()
    lock = (STATE/'monitor.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    sampler = Sampler()
    cleanup = hot = 0
    previous = {}
    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    while True:
        started = time.monotonic()
        data, stamp = sampler.sample(), int(time.time())
        with db:
            save(db, stamp, data)
            if stamp >= cleanup:
                prune(db, stamp)
                cleanup = stamp+3600
        # Count sustained heat separately from CPU-reported machine checks.
        hot = hot+1 if (data['temp'] or 0) >= 98 else 0
        if hot == 7:
            record(db,'heat-'+str(stamp),stamp,'Sustained heat','CPU package at or above 98 °C for seven samples.')
        for drive, info in data['smart'].items():
            state = (info.get('media_errors',0), info.get('critical_warning',0))
            if any(state) and previous.get(drive) != state:
                record(db,f'{drive}-{state}',stamp,'NVMe',
                       f'{drive} · media errors {state[0]} · critical warning {state[1]}')
            previous[drive] = state
        if not thread.is_alive():
            raise RuntimeError('Journal watcher stopped')
        time.sleep(max(.2,INTERVAL-(time.monotonic()-started)))


if __name__ == '__main__':
    main()
