"""Build and install Resource Monitor. The root-only sensor reader is a separate step.

  python3 resource_monitor_install.py                 build, then install for this account
  sudo python3 -I resource_monitor_install.py --sensors          add CPU voltage, watts and drive health
  python3 resource_monitor_install.py --remove        take the app out again
  sudo python3 -I resource_monitor_install.py --remove-sensors   take the reader out again
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'resource-monitor'
HOME=Path.home()
APP='zorin11-resource-monitor'
READER='zorin11-resource-sensors'
BINARY=HOME/'.local/bin'/APP
NEEDED=(1,95)
HELPER=Path('/usr/local/libexec')/READER
UNITS=Path('/etc/systemd/system')


def version(text):
    """(1, 97) from "cargo 1.97.1 (...)"."""
    found=re.search(r'\b(\d+)\.(\d+)\.\d+',text)
    return (int(found[1]),int(found[2])) if found else (0,0)


def toolchain():
    """The first Rust that is new enough: rustup's, the default one, or a versioned Ubuntu package."""
    pairs=[(HOME/'.cargo/bin/cargo',HOME/'.cargo/bin/rustc')]
    pairs+=[(Path(cargo),Path(cargo).with_name('rustc')) for cargo in [shutil.which('cargo')] if cargo]
    versioned=sorted(Path('/usr/bin').glob('cargo-1.*'),key=lambda p:int(p.name.rpartition('.')[2]) if p.name.rpartition('.')[2].isdigit() else 0,reverse=True)
    pairs+=[(cargo,cargo.with_name(cargo.name.replace('cargo','rustc'))) for cargo in versioned]
    for cargo,rustc in pairs:
        if not (cargo.is_file() and rustc.is_file()):continue
        try:said=subprocess.run([rustc,'--version'],capture_output=True,text=True,timeout=30).stdout
        except (OSError,subprocess.SubprocessError):continue
        if version(said)>=NEEDED:return cargo,rustc
    raise RuntimeError('Resource Monitor needs Rust 1.95 or newer. On Zorin OS 18: sudo apt-get install cargo-1.97 rustc-1.97')


def build():
    cargo,rustc=toolchain()
    target=SOURCE/'target'
    subprocess.run([cargo,'build','--release','--locked','--manifest-path',SOURCE/'Cargo.toml','--target-dir',target],
                   env=dict(os.environ,RUSTC=str(rustc)),check=True)
    return target/'release'/APP


def launcher(binary=BINARY):
    text=('[Desktop Entry]\nType=Application\nName=Resource Monitor\nGenericName=System Monitor\n'
          'Comment=System resources, temperatures, voltages, fans and every other sensor\n'
          f'Exec="{binary}"\nIcon={APP}\nTerminal=false\nCategories=System;Monitor;\nStartupWMClass={APP}\n'
          'Keywords=Sensors;Temperature;Voltage;Fan;CPU;GPU;Memory;Performance;Battery;Watts;resmon;HWiNFO;\n'
          'Actions=cpu;gpu;power;sensors;programs;\n')
    for page,name in (('cpu','Processor'),('gpu','Graphics'),('power','Power and battery'),('sensors','All sensors'),('programs','Programs')):
        text+=f'\n[Desktop Action {page}]\nName={name}\nExec="{binary}" {page}\n'
    return text


def files(binary):
    return {BINARY:Path(binary).read_bytes(),
            HOME/f'.local/share/icons/hicolor/scalable/apps/{APP}.svg':(SOURCE/'icon.svg').read_bytes(),
            HOME/f'.local/share/applications/{APP}.desktop':launcher().encode()}


def write(path,data,mode=0o644):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(f'.{path.name}.new')
    temporary.write_bytes(data);temporary.chmod(mode);temporary.replace(path)


def refresh():
    subprocess.run(['update-desktop-database',HOME/'.local/share/applications'],check=False)
    icons=HOME/'.local/share/icons/hicolor'
    # GNOME notices new icons when the folder's own date changes.
    if icons.is_dir():os.utime(icons)


def install():
    for path,data in files(build()).items():
        write(path,data,0o755 if path==BINARY else 0o644)
    refresh()
    print('Resource Monitor is installed. Open it from Start.')
    print('For CPU voltage, watts, memory module details and drive health, also run:')
    print(f'  sudo /usr/bin/python3 -I "{ROOT/"resource_monitor_install.py"}" --sensors')


def remove():
    for path in (BINARY,HOME/f'.local/share/icons/hicolor/scalable/apps/{APP}.svg',HOME/f'.local/share/applications/{APP}.desktop'):
        path.unlink(missing_ok=True)
    refresh()
    print('Resource Monitor is removed. Its few settings stay in ~/.config/'+APP+'.')


def sensors():
    built=SOURCE/'target/release'/READER
    if not built.is_file():raise SystemExit('Build it first, without sudo: python3 resource_monitor_install.py')
    write(HELPER,built.read_bytes(),0o755)
    for name in (f'{READER}.socket',f'{READER}@.service'):
        write(UNITS/name,(SOURCE/'packaging'/name).read_bytes())
    for command in (['daemon-reload'],['enable',f'{READER}.socket'],['restart',f'{READER}.socket']):
        subprocess.run(['/usr/bin/systemctl',*command],check=True)
    if not Path('/usr/sbin/smartctl').exists():print('For drive health, also install smartmontools.')
    print('The sensor reader is ready. An open Resource Monitor picks it up within a few seconds.')


def remove_sensors():
    subprocess.run(['/usr/bin/systemctl','disable','--now',f'{READER}.socket'],check=False)
    subprocess.run(['/usr/bin/systemctl','stop',f'{READER}@*.service'],check=False)
    for path in (HELPER,UNITS/f'{READER}.socket',UNITS/f'{READER}@.service'):path.unlink(missing_ok=True)
    subprocess.run(['/usr/bin/systemctl','daemon-reload'],check=True)
    print('The sensor reader is removed.')


def main(args):
    action={():install,('--remove',):remove,('--sensors',):sensors,('--remove-sensors',):remove_sensors}.get(tuple(args))
    if action is None:raise SystemExit(__doc__)
    root=action in (sensors,remove_sensors)
    if root and os.geteuid():raise SystemExit('This step needs sudo. The commands are at the top of this file.')
    if not root and os.geteuid()==0:raise SystemExit('Run as your desktop user, without sudo.')
    try:action()
    except (RuntimeError,subprocess.CalledProcessError) as error:raise SystemExit(str(error))


if __name__=='__main__':main(sys.argv[1:])
