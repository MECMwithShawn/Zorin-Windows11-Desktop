#!/usr/bin/python3 -I
"""Opt-in Intel P-state policy and read-only SMART collector. Run with python3 -I."""
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import tempfile
import time

PSTATE = Path('/sys/devices/system/cpu/intel_pstate')
PROFILES = {'cool': (1, 100), 'balanced': (0, 70), 'performance': (0, 100)}
SAVED = Path('/etc/zorin11-cpu-profile')
HELPER = Path('/usr/local/libexec/zorin11-hardware')
SMART = Path('/run/zorin11-nvme.json')
UNITS = Path('/etc/systemd/system')


def atomic(path, data, mode=0o644):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def limits(root):
    return tuple(int((root / name).read_text()) for name in ('no_turbo', 'max_perf_pct'))


def apply(profile, root=PSTATE, saved=SAVED):
    if profile not in PROFILES or (root/'status').read_text().strip() != 'active':
        raise ValueError('An active Intel P-state driver and a known CPU profile are required.')
    old = limits(root)
    target = PROFILES[profile]

    def set_limits(off, cap):
        # Limit before enabling turbo. Disable turbo before lifting a previous cap.
        items = [('no_turbo', off), ('max_perf_pct', cap)]
        for name, value in (items if off else reversed(items)):
            path = root/name
            if int(path.read_text()) != value:
                path.write_text(str(value)+'\n')
        if limits(root) != (off, cap):
            raise RuntimeError('The CPU driver could not apply the requested limits.')

    try:
        set_limits(*target)
        if not saved.exists() or saved.read_text().strip() != profile:
            atomic(saved, profile+'\n')
    except Exception:
        set_limits(*old)
        raise


def smart():
    drives = {}
    for dev in Path('/dev').glob('nvme*'):
        if not re.fullmatch('nvme[0-9]+', dev.name) or not dev.is_char_device():
            continue
        try:
            res = subprocess.run(['/usr/sbin/smartctl', '-j', '-H', '-A', str(dev)],
                                 capture_output=True, timeout=12)
            log = json.loads(res.stdout)['nvme_smart_health_information_log']
            keys = ('percentage_used', 'media_errors', 'critical_warning', 'unsafe_shutdowns')
            drives[dev.name] = {k: log[k] for k in keys if type(log.get(k)) is int}
        except (OSError, subprocess.TimeoutExpired, KeyError, TypeError, ValueError):
            continue
    atomic(SMART, json.dumps(dict(time=int(time.time()), drives=drives))+'\n')


def units(user):
    return {
        'zorin11-cpu.service': f"""[Unit]
Description=Restore the selected Intel CPU profile
After=systemd-tmpfiles-setup.service power-profiles-daemon.service
ConditionPathExists={PSTATE}/no_turbo
[Service]
Type=oneshot
ExecStart={HELPER} --boot
RemainAfterExit=yes
[Install]
WantedBy=multi-user.target
""",
        'zorin11-nvme.service': f"""[Unit]
Description=Read NVMe health counters without serial numbers
[Service]
Type=oneshot
ExecStart={HELPER} --smart
NoNewPrivileges=yes
ProtectHome=yes
ProtectSystem=full
PrivateTmp=yes
""",
        'zorin11-nvme.timer': """[Unit]
Description=Check NVMe health hourly
[Timer]
OnBootSec=90
OnUnitActiveSec=1h
[Install]
WantedBy=timers.target
""",
        'zorin11-hardware.service': f"""[Unit]
Description=Record hardware health for the desktop
After=zorin11-cpu.service rasdaemon.service local-fs.target
RequiresMountsFor={user.pw_dir}
[Service]
User={user.pw_name}
ExecStart=/usr/bin/python3 -I -B {user.pw_dir}/.local/share/zorin11-hub/hardware_health.py
Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{user.pw_uid}/bus
Restart=on-failure
RestartSec=20
UMask=0077
NoNewPrivileges=yes
ProtectSystem=full
ProtectKernelTunables=yes
PrivateTmp=yes
Nice=10
[Install]
WantedBy=multi-user.target
"""}


def install():
    user = pwd.getpwuid(int(os.environ.get('SUDO_UID') or os.environ.get('PKEXEC_UID') or '0'))
    if (user.pw_uid < 1000 or not re.fullmatch('[a-z_][a-z0-9_-]*', user.pw_name)
            or user.pw_dir != '/home/'+user.pw_name):
        raise SystemExit('Install from a regular desktop account with sudo.')
    if not (Path(user.pw_dir)/'.local/share/zorin11-hub/hardware_health.py').is_file():
        raise SystemExit('Install the desktop hardware module first.')
    choice = SAVED.read_text().strip() if SAVED.exists() else 'cool'
    if choice not in PROFILES or not (PSTATE/'no_turbo').exists():
        raise SystemExit('Unsupported CPU or invalid saved profile.')
    HELPER.parent.mkdir(exist_ok=True)
    atomic(HELPER, Path(__file__).read_text(), 0o755)
    for name, data in units(user).items():
        atomic(UNITS/name, data)
    apply(choice)
    def systemctl(*args):
        subprocess.run(['/usr/bin/systemctl', *args], check=True)
    systemctl('daemon-reload')
    systemctl('enable', '--now', 'zorin11-cpu.service', 'zorin11-nvme.timer', 'zorin11-hardware.service')
    systemctl('start', 'zorin11-nvme.service')
    if not Path('/usr/sbin/rasdaemon').exists():
        subprocess.run(['/usr/bin/apt-get', 'install', '--no-remove', '-y', 'rasdaemon'], check=True)
    systemctl('enable', '--now', 'rasdaemon.service')


def main(args):
    if os.geteuid() or not sys.flags.isolated or len(args) != 1:
        raise SystemExit('Use sudo /usr/bin/python3 -I hardware_admin.py --install')
    with open('/run/zorin11-cpu.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        op = args[0]
        if op == '--install':
            # Release the lock before systemd invokes this helper again.
            fcntl.flock(lock, fcntl.LOCK_UN)
            install()
        elif op == '--smart':
            smart()
        else:
            apply(SAVED.read_text().strip() if op == '--boot' else op)


if __name__ == '__main__':
    main(sys.argv[1:])
