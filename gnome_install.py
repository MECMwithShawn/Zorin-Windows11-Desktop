"""Install shared companion files and the per-user GNOME Shell extension."""
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import gnome_setup

ROOT=Path(__file__).resolve().parent
HOME=Path.home()
DEST=HOME/'.local/share/zorin11-hub'
UUID='zorin11@zorin-os-fixes'
EXTENSION=HOME/'.local/share/gnome-shell/extensions'/UUID
FILES=HOME/'.config/zorin11-gnome/files-backup.json'
AUTOSTART=HOME/'.config/autostart'
# Startup Applications keeps the tick in its list as these lines of the entry.
TICK=re.compile(rb'^(?:X-GNOME-Autostart-enabled|Hidden)=.*\n?',re.M)


# Settings of another program that people adjust themselves: an edited one is theirs from then on.
PERSONAL={HOME/'.config/wezterm/wezterm.lua'}
# Written by adding our part to whatever the file holds, so nothing in them is lost.
MERGED={HOME/'.config/gtk-3.0/gtk.css',HOME/'.config/zorin-mimeapps.list'}


def edited_since(path,record):
    """True when this installed file was changed by someone else since. A tick is a choice, not an edit."""
    text=lambda data:TICK.sub(b'',data) if path.parent==AUTOSTART else data
    return bool(record) and path.exists() and text(path.read_bytes())!=text(base64.b64decode(record['after']))


def keep_ticks(files):
    """Leave the boxes in Startup Applications as they are."""
    for path in files:
        if path.parent==AUTOSTART and path.exists():files[path]+=b''.join(TICK.findall(path.read_bytes()))


def write_files(files):
    previous=json.loads(FILES.read_text()) if FILES.exists() else []
    records={r['path']:r for r in previous}
    files=dict(files)
    changed=[path for path in files if edited_since(path,records.get(str(path))) and path.read_bytes()!=files[path]]
    for path in [p for p in changed if p in PERSONAL]:
        print('Keeping your own version of',path);del files[path]
    # Program files are copied by preview_runtime; this covers launchers, services and the like.
    others=[p for p in changed if p in files and p not in MERGED and DEST not in p.parents and EXTENSION not in p.parents]
    if others:
        parent=HOME/'.local/state/zorin11-gnome/upgrades';parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        folder=Path(tempfile.mkdtemp(prefix=time.strftime('%Y%m%d-%H%M%S-edited-'),dir=parent))
        for path in others:
            target=folder/path.relative_to(HOME);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
        print('Copies of',len(others),'files you changed:',folder)
    for path,data in files.items():
        record=records.setdefault(str(path),{'path':str(path),'before':base64.b64encode(path.read_bytes()).decode() if path.exists() else None})
        record['after']=base64.b64encode(data).decode()
    gnome_setup.save(list(records.values()),FILES)
    for path,data in files.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_name(path.name+'.zorin11-tmp');temp.write_bytes(data);temp.replace(path)


def desktop(name,args,icon,wmclass='Zorin11-hub',categories='Utility;'):
    launcher=f'/usr/bin/env GDK_BACKEND=x11 /usr/bin/python3 "{DEST / "app.py"}"'
    return f'[Desktop Entry]\nType=Application\nName={name}\nExec={launcher} {args}\nIcon={icon}\nTerminal=false\nCategories={categories}\nStartupWMClass={wmclass}\n'.encode()

def display_details_entry():
    return (f'[Desktop Entry]\nType=Application\nName=Advanced display\n'
            f'Comment=Display resolution, refresh rate, scaling and graphics details\n'
            f'Exec=/usr/bin/python3 "{DEST / "display_details.py"}"\n'
            'Icon=video-display\nTerminal=false\nCategories=Settings;HardwareSettings;\n'
            'Keywords=Monitor;Resolution;Refresh;Scale;DPI;GPU;Graphics;\n'
            'StartupWMClass=Zorin11-display-details\nOnlyShowIn=GNOME;\n').encode()


def brave_snap_entry():
    return ('[Desktop Entry]\nType=Application\nName=Brave with Snap Layouts\n'
            'Comment=Expose Brave’s maximize button for the Snap Layouts picker\n'
            f'Exec=/usr/bin/python3 "{DEST / "brave_snap.py"}" %U\n'
            'TryExec=brave-browser\nIcon=brave-browser\nTerminal=false\n'
            'Categories=Network;WebBrowser;\nStartupWMClass=brave-browser\nOnlyShowIn=GNOME;\n').encode()


def chrome_snap_entry():
    return ('[Desktop Entry]\nType=Application\nName=Chrome with Snap Layouts\n'
            'Comment=Expose Chrome’s maximize button for the Snap Layouts picker\n'
            f'Exec=/usr/bin/python3 "{DEST / "brave_snap.py"}" --chrome-flatpak %U\n'
            'TryExec=flatpak\nIcon=com.google.Chrome\nTerminal=false\n'
            'Categories=Network;WebBrowser;\nStartupWMClass=com.google.Chrome\nOnlyShowIn=GNOME;\n').encode()


def explorer_favorites(favorites):
    return list(dict.fromkeys(gnome_setup.PINS.get(item,item) for item in favorites))


def folder_defaults(content):
    _,GLib=gnome_setup.bindings()
    keyfile=GLib.KeyFile()
    if content:keyfile.load_from_data(content,len(content.encode()),GLib.KeyFileFlags.KEEP_COMMENTS)
    keyfile.set_string('Default Applications','inode/directory','zorin11-explorer.desktop;')
    return keyfile.to_data()[0].encode()

def personalization_entries(apps):
    entries={}
    for ident,name,page,icon in [
        ('gnome-background-panel','Personalize','background','preferences-desktop-wallpaper'),
        ('gnome-display-panel','Display settings','display','video-display'),
        ('org.gnome.Settings','Settings','home','preferences-system'),
    ]:
        categories='GNOME;GTK;Settings;HardwareSettings;X-GNOME-Settings-Panel;X-GNOME-DevicesSettings;' if ident.endswith('-panel') else 'Settings;'
        entries[apps/(ident+'.desktop')]=desktop(name,'--settings '+page,icon,'Zorin11-settings',categories)+b'NoDisplay=true\nOnlyShowIn=GNOME;Unity;\nKeywords=Settings;Display;Background;\n'
    return entries


def device_manager_entry():
    return (f'[Desktop Entry]\nType=Application\nName=Device Manager\n'
            f'Comment=Hardware devices, drivers and properties\n'
            f'Exec=/usr/bin/python3 "{DEST / "device_manager.py"}"\n'
            'Icon=computer\nTerminal=false\nCategories=Settings;HardwareSettings;\n'
            'Keywords=Hardware;Devices;Drivers;GPU;USB;PCI;\n'
            'StartupWMClass=Zorin11-device-manager\nOnlyShowIn=GNOME;\n').encode()


def event_viewer_entry():
    return (f'[Desktop Entry]\nType=Application\nName=Event Viewer\n'
            f'Comment=Application, system and kernel event logs\n'
            f'Exec=/usr/bin/python3 "{DEST / "event_viewer.py"}"\n'
            'Icon=utilities-system-monitor\nTerminal=false\nCategories=System;Monitor;\n'
            'Keywords=Logs;Events;Journal;Errors;Warnings;\n'
            'StartupWMClass=Zorin11-event-viewer\nOnlyShowIn=GNOME;\n').encode()


def runtime_sources():
    """Use the same file list for upgrade preview and deployment."""
    runtime = {}
    base = ROOT/'companion'
    ignore = shutil.ignore_patterns('node_modules', '__pycache__', 'test_*', '.pnpm*', 'src', 'pnpm-lock.yaml',
                                    'event_logs.py', 'event_viewer.py')
    for folder, dirs, files in os.walk(base):
        excluded = ignore(folder, dirs + files)
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in files:
            if name not in excluded:
                source = Path(folder)/name
                runtime[DEST/source.relative_to(base)] = source
    for name in ('gnome_setup.py','gnome_install.py','snipping_install.py','desktop_menu_install.py',
                 'desktop_backup.py','lockscreen_install.py','motion_install.py','update_agent_install.py',
                 'heif_install.py','heif-requirements.txt','update_guard.py','update_guard_root.py','install_update_guard.py'):
        runtime[DEST/name] = ROOT/name
    # Extras with their own setup are replaced only where they are in use; a link is the user's own.
    extras = {HOME/'.local/bin/zorin11-startup-sync': ROOT/'startup-toggle/zorin11-startup-sync',
              **{DEST/'yubikey'/p.name: p for p in (ROOT/'yubikey').glob('*.py')}}
    runtime.update({target: source for target, source in extras.items() if target.is_file() and not target.is_symlink()})
    extension = {EXTENSION/p.relative_to(ROOT/'gnome-extension'): p
                 for p in (ROOT/'gnome-extension').rglob('*') if p.is_file() and p.name != 'gschemas.compiled'}
    for icon in ('start.svg','search.svg','taskview.svg'):
        extension[EXTENSION/icon] = base/icon
    return runtime, extension


def preview_runtime(runtime, extension, backup=False):
    """Protect changed desktop code separately from the original install journal."""
    sources = {**runtime, **extension}
    for name in ('event_logs.py', 'event_viewer.py'):
        sources[DEST/name] = ROOT/'companion'/name
    for path in (ROOT/'update_agent').iterdir():
        if path.suffix in ('.py','.svg'):
            sources[DEST/'update_agent'/path.name] = path
    changed = []
    for target, source in sorted(sources.items()):
        if target.is_symlink():
            raise RuntimeError(f'Review the symbolic link before installing: {target}')
        if target.exists() and source.read_bytes() != target.read_bytes():
            changed.append(target)
            print('Would replace' if not backup else 'Backing up', target)
    print(f'{len(changed)} differing desktop runtime files.')
    if not backup or not changed:
        return None
    parent = HOME/'.local/state/zorin11-gnome/upgrades'
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=time.strftime('%Y%m%d-%H%M%S-'), dir=parent))
    for path in changed:
        target = folder/path.relative_to(HOME)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    print('Pre-upgrade recovery copy:', folder, flush=True)
    return folder


def desktop_revision():
    """Report the upstream project reference separately from any user edits."""
    if not (ROOT/'.git').exists():
        return b''
    try:
        sha = subprocess.check_output(['git', 'log', '-1', '--format=%H', '--', '.'],
                                      cwd=ROOT, timeout=5, stderr=subprocess.DEVNULL).strip()
        if len(sha) == 40 and all(c in b'0123456789abcdef' for c in sha):
            return sha + b'\n'
    except (OSError, subprocess.SubprocessError):
        pass
    return b''


def review_links(sources):
    for target in sorted(sources):
        if target.is_symlink():
            raise RuntimeError(f'Review the symbolic link before installing: {target}')


def prepare():
    """Do the slow and fallible work before anything on the desktop changes."""
    import snipping_install
    import heif_install
    runtime, extension = runtime_sources()
    review_links({**runtime, **extension})
    binary = snipping_install.build()
    heif_install.ensure(DEST/'heif-runtime')
    return binary


def install(snipping_binary=None, upgrading=None):
    if upgrading is None:
        upgrading = gnome_setup.completed()
    if snipping_binary is None:
        snipping_binary = prepare()
    import snipping_install
    import desktop_menu_install
    import motion_install
    import update_agent_install
    import lockscreen_install
    runtime, extension_files = runtime_sources()
    preview_runtime(runtime, extension_files, backup=True)
    for path, source in runtime.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, path)
    extension_files = {path: source.read_bytes() for path, source in extension_files.items()}
    files=dict(extension_files)
    files.update(desktop_menu_install.prepare())
    files.update(motion_install.files())
    files.update(update_agent_install.files())
    files.update(lockscreen_install.files())
    files.update(snipping_install.files(snipping_binary))
    audio_extension=HOME/'.local/share/gnome-shell/extensions/zorin11-audio@zorin-os-fixes'
    files.update({audio_extension/p.name:p.read_bytes() for p in (ROOT/'gnome-audio-extension').iterdir() if p.is_file()})
    glass_extension=HOME/'.local/share/gnome-shell/extensions/zorin11-glass@zorin-os-fixes'
    files.update({glass_extension/p.name:p.read_bytes() for p in (ROOT/'gnome-glass-extension').iterdir() if p.is_file()})
    # Journal these standalone helpers before writing, like their launcher.
    for helper in ('event_logs.py','event_viewer.py'):
        files[DEST/helper]=(ROOT/'companion'/helper).read_bytes()
    apps=HOME/'.local/share/applications'
    files[apps/'zorin11-display-details.desktop']=display_details_entry()
    files[apps/'zorin11-brave-snap.desktop']=brave_snap_entry()
    if shutil.which('flatpak') and subprocess.run(['flatpak', 'info', 'com.google.Chrome'], capture_output=True).returncode == 0:
        files[apps/'zorin11-chrome-snap.desktop']=chrome_snap_entry()
    for ident,name,args,icon,wm in [
        ('start','Start','--toggle-start',str(DEST/'start.svg'),'Zorin11-hub'),
        ('explorer','File Explorer','--explorer %U',str(DEST/'explorer.svg'),'Zorin11-explorer'),
        ('computer','This PC','--explorer ::computer','computer','Zorin11-explorer'),
        ('settings','Settings','--settings','preferences-system','Zorin11-settings'),
        ('taskview','Task View','--task-view',str(DEST/'taskview.svg'),'Zorin11-hub'),
        ('quick','Quick Settings','--quick-settings','preferences-system','Zorin11-hub'),
        ('notifications','Notifications and calendar','--notifications','preferences-system-notifications','Zorin11-hub'),
    ]:files[apps/f'zorin11-{ident}.desktop']=desktop(name,args,icon,wm)
    files[apps/'gnome-sound-panel.desktop']=desktop('Sound','--settings sound','multimedia-volume-control','Zorin11-settings','Settings;HardwareSettings;')+b'NoDisplay=true\nOnlyShowIn=GNOME;Unity;\nKeywords=Settings;Display;Background;\n'
    files[apps/'zorin11-device-manager.desktop']=device_manager_entry()
    files[apps/'gnome-bluetooth-panel.desktop']=desktop('Bluetooth','--settings devices','bluetooth','Zorin11-settings','Settings;HardwareSettings;')+b'NoDisplay=true\nOnlyShowIn=GNOME;Unity;\nKeywords=Settings;Display;Background;\n'
    files.update(personalization_entries(apps))
    files[HOME/'.local/share/nautilus-python/extensions/zorin11_copy_path.py']=(ROOT/'nautilus-extension/zorin11_copy_path.py').read_bytes()
    files[apps/'zorin11-explorer.desktop']+=b'MimeType=inode/directory;\nKeywords=Files;Folders;File Manager;Explorer;\n'
    files[apps/'zorin11-event-viewer.desktop']=event_viewer_entry()
    from companion.ax_catalog import launcher as center_launcher
    files[apps/'zorin11-center.desktop']=center_launcher(DEST)
    files[DEST/'ax_desktop_revision.txt'] = desktop_revision()
    launcher=f'/usr/bin/env GDK_BACKEND=x11 /usr/bin/python3 "{DEST / "app.py"}"'
    files[apps/'zorin11-explorer.desktop']+=(f'Actions=new-window;this-pc;\n\n'
        f'[Desktop Action new-window]\nName=New window\nExec={launcher} --explorer\n\n'
        f'[Desktop Action this-pc]\nName=This PC\nExec={launcher} --explorer ::computer\n').encode()
    # Zorin's desktop-specific defaults take precedence over generic defaults.
    mimeapps=HOME/'.config/zorin-mimeapps.list'
    files[mimeapps]=folder_defaults(mimeapps.read_text() if mimeapps.exists() else '')
    files[AUTOSTART/'zorin11-desktop.desktop']=desktop('Windows 11 Desktop','--background',str(DEST/'start.svg'))+b'X-GNOME-Autostart-Delay=5\n'
    files[AUTOSTART/'zorin11-guard.desktop']=(f'[Desktop Entry]\nType=Application\nName=Windows 11 Desktop check\nComment=Restore native shortcuts if the desktop extension did not load\n'
        f'Exec=/usr/bin/python3 "{DEST / "desktop_guard.py"}"\nIcon=preferences-system\nTerminal=false\nNoDisplay=true\nOnlyShowIn=GNOME;\n').encode()
    if (HOME/'.local/bin/wezterm').exists():
        for name,ident,extra,icon in [('Terminal','terminal','','utilities-terminal'),('PowerShell','powershell',f' "{HOME / ".local/bin/pwsh"}" -NoLogo','zorin11-powershell')]:
            files[apps/f'zorin11-{ident}.desktop']=(f'[Desktop Entry]\nType=Application\nName={name}\nExec=/usr/bin/python3 "{DEST / "terminal.py"}"{extra}\nIcon={icon}\nTerminal=false\nCategories=System;TerminalEmulator;\nStartupWMClass=org.wezfurlong.wezterm\n').encode()
        files[HOME/'.config/wezterm/wezterm.lua']=(ROOT/'companion/wezterm.lua').read_bytes()
    import sys
    sys.path.insert(0,str(ROOT/'companion'))
    import task_manager
    try:task_manager.configure()
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:
        # Window size and tabs in Mission Center are optional; keep installing.
        print('Mission Center kept its own layout:',error)
    files.update(task_manager.app_entries(apps))
    import window_style
    css=HOME/'.config/gtk-3.0/gtk.css'
    files[css]=window_style.css(css.read_text() if css.exists() else '',DEST,window_style.wanted()).encode()
    import audio_effects
    files[DEST/'audio-presets.json']=json.dumps(audio_effects.PRESETS).encode()
    files[HOME/'.config/systemd/user'/audio_effects.UNIT]=audio_effects.unit(DEST).encode()
    import session_cleanup
    files.update({HOME/'.config/systemd/user'/name:text.encode() for name,text in session_cleanup.units(DEST).items()})
    import thumbnail_cache
    files.update({HOME/'.config/systemd/user'/name:text.encode()
                  for name,text in thumbnail_cache.units(DEST).items()})
    import file_index
    files.update({HOME/'.config/systemd/user'/name:text.encode() for name,text in file_index.units(DEST).items()})
    units=['zorin11-update-agent.service','zorin11-session-cleanup.service','zorin11-thumbnail-cache.timer',
           'zorin11-search-index.timer',lockscreen_install.UNIT+'.timer']
    # Services switched off by hand stay off after an update; ones that are new start.
    stopped={unit for unit in units if upgrading and (HOME/'.config/systemd/user'/unit).exists() and switched_off(unit)}
    if upgrading:keep_ticks(files)
    write_files(files)
    motion_install.compile_schema()
    # Extensions switched off by hand stay off after an update.
    off=set(gnome_setup.bindings()[0].Settings.new('org.gnome.shell').get_strv('disabled-extensions')) if upgrading else set()
    # With the main one the whole desktop is off, so the others aren't switched on either.
    if UUID in off:off|={*gnome_setup.EXTENSIONS,gnome_setup.JELLY}
    motion_install.configure(enable=motion_install.UUID not in off)
    lockscreen_install.compile_schema()
    lockscreen_install.configure(enable=lockscreen_install.UUID not in off)
    snipping_install.BINARY.chmod(0o755)
    snipping_install.shortcut()
    snipping_install.record_shortcut()
    subprocess.run(['systemctl','--user','daemon-reload'],check=True)
    for unit in units:
        if unit in stopped:print('Left off, as you had it:',unit)
        else:subprocess.run(['systemctl','--user','enable','--now',unit],check=True)
    # A running Python daemon keeps its old preset catalog after files are upgraded.
    subprocess.run(['systemctl','--user','try-restart','zorin11-audio-effects.service'],check=True)
    subprocess.run(['glib-compile-schemas',str(EXTENSION/'schemas')],check=True)
    subprocess.run(['glib-compile-schemas',str(HOME/'.local/share/gnome-shell/extensions'/desktop_menu_install.UUID/'schemas')],check=True)
    subprocess.run(['update-desktop-database',str(apps)],check=True)
    Gio,GLib=gnome_setup.bindings()
    shell=Gio.Settings.new('org.gnome.shell')
    wanted=[u for u in ('zorin11-glass@zorin-os-fixes','zorin11-audio@zorin-os-fixes',gnome_setup.JELLY,UUID) if u not in off]
    favorites=shell.get_strv('favorite-apps')
    changes={'org.gnome.shell':{'enabled-extensions':list(dict.fromkeys(shell.get_strv('enabled-extensions')+wanted)),
                             'favorite-apps':favorites if upgrading else explorer_favorites(favorites),
                             'disabled-extensions':[x for x in shell.get_strv('disabled-extensions') if x not in wanted]},
             'org.gnome.mutter':{'dynamic-workspaces':False},
             # Mutter handles this directly for native Wayland and XWayland windows.
             'org.gnome.desktop.wm.keybindings':{'always-on-top':['<Super><Control>t']}}
    always={'enabled-extensions','disabled-extensions'} if wanted else set()
    records=gnome_setup.plan(changes)
    kept=gnome_setup.keep_choices(records)
    gnome_setup.install([r for r in records if r['key'] in always or r in kept])
    if desktop_menu_install.UUID in off:
        pass
    elif not desktop_menu_install.activate():
        print('Desktop menu installed; it will activate at the next sign-in.')
    # Journal shortcut recovery now, but let the extension take ownership only
    # when it loads. Existing shortcuts keep working before the first logout.
    bindings={'org.gnome.shell.keybindings':{'toggle-application-view':[], 'focus-active-notification':[], 'toggle-quick-settings':[]},
              'org.gnome.desktop.wm.keybindings':{'switch-applications':[], 'switch-applications-backward':[],
                                                 'switch-windows':[], 'switch-windows-backward':[]}}
    spec=Gio.SettingsSchemaSource.get_default().lookup(gnome_setup.TASKBAR,True)
    if spec and spec.has_key('intellihide-key-toggle'):bindings[gnome_setup.TASKBAR]={'intellihide-key-toggle':[]}
    previous=json.loads(gnome_setup.BACKUP.read_text())
    gnome_setup.save(gnome_setup.merge_original(gnome_setup.plan(bindings),previous))
    old_schedule_notice()
    if UUID in off:
        print('Left off, as you had it: the Windows 11 desktop. Turn it on in Extensions to use it again.')
        return False
    # GNOME 46 discovers new extension directories at login. Never restart a
    # Wayland session or use unsafe eval to force-load code into the live shell.
    try:
        from gnome_bridge import call
        call('snap-suggestions-ready')
    except Exception:
        print('Installed. Sign out and sign back in to load the new GNOME extension.')
        return False
    subprocess.Popen(['/usr/bin/python3',str(DEST/'app.py'),'--background'],env=dict(os.environ,GDK_BACKEND='x11'),start_new_session=True)
    return True


def switched_off(unit):
    state=subprocess.run(['systemctl','--user','is-enabled',unit],capture_output=True,text=True).stdout.strip()
    return state in ('disabled','masked','masked-runtime')


def old_schedule_notice():
    """The scheduled-update helper runs as root, so only the user can replace it."""
    from update_agent.system import HELPER
    try:
        if HELPER.read_bytes()==(ROOT/'update_agent/system.py').read_bytes():return False
    except OSError:return False
    print('Scheduled updates still use the previous version of their helper. '
          'Open Settings > Software Update and save your schedule again to update it.')
    return True


def wait_until_off(limit=30):
    """Let GNOME finish switching our extensions off.

    It does that one by one, in the background, and starts the others again after each. Ours would
    then blank Alt+Tab and change other settings again that undo has just put back."""
    Gio,GLib=gnome_setup.bindings()
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    call=lambda *args:bus.call_sync(*args,None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
    end=time.monotonic()+limit
    while time.monotonic()<end:
        try:
            if not call('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','NameHasOwner',GLib.Variant('(s)',('org.gnome.Shell',))):return
            states=[call('org.gnome.Shell','/org/gnome/Shell','org.gnome.Shell.Extensions','GetExtensionInfo',GLib.Variant('(s)',(uuid,))).get('state')
                    for uuid in gnome_setup.EXTENSIONS]
            if not {1,7,8}.intersection(states):return  # On, being switched off, being switched on.
        except GLib.Error:pass  # Too busy to answer.
        time.sleep(.2)


def let_shell_clean_up(seconds=12):
    """Wait until GNOME Shell has thrown away what our extensions left behind.

    It does that about 10 seconds after they stop. A setting changed in that very moment can lock
    the Shell up for good: its main thread and dconf's thread then wait for each other."""
    Gio,GLib=gnome_setup.bindings()
    try:
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        running=bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','NameHasOwner',GLib.Variant('(s)',('org.gnome.Shell',)),None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
    except GLib.Error:return
    if running:
        print('Giving GNOME a few seconds to clean up...',flush=True)
        time.sleep(seconds)


def restore():
    if os.geteuid()==0:raise RuntimeError("Run as your desktop user, without sudo.")
    import snipping_install
    import desktop_menu_install
    import motion_install
    import lockscreen_install
    snipping_install.restore_shortcut()
    snipping_install.restore_record_shortcut()
    subprocess.run(['systemctl','--user','disable','--now','zorin11-audio-effects.service'],capture_output=True)
    subprocess.run(['systemctl','--user','disable','--now','zorin11-update-agent.service'],capture_output=True)
    subprocess.run(['systemctl','--user','disable','--now','zorin11-session-cleanup.service'],capture_output=True)
    subprocess.run(['systemctl','--user','disable','--now','zorin11-thumbnail-cache.timer'],capture_output=True)
    subprocess.run(['systemctl','--user','stop','zorin11-thumbnail-cache.service'],capture_output=True)
    subprocess.run(['systemctl','--user','disable','--now','zorin11-search-index.timer'],capture_output=True)
    subprocess.run(['systemctl','--user','stop','zorin11-search-index.service','zorin11-search-cloud.service'],capture_output=True)
    for leftover in (Path(os.environ.get('XDG_CACHE_HOME',str(HOME/'.cache')))/'zorin11-hub').glob('search-index-v1*'):leftover.unlink()
    # Prepared pictures of the user's photos and documents; only this theme uses them.
    shutil.rmtree(Path(os.environ.get('XDG_CACHE_HOME',str(HOME/'.cache')))/'zorin11-hub/thumbnails-v1',ignore_errors=True)
    subprocess.run(['systemctl','--user','disable','--now',lockscreen_install.UNIT+'.timer'],capture_output=True)
    subprocess.run(['systemctl','--user','stop',lockscreen_install.UNIT+'.service'],capture_output=True)
    subprocess.run(['gnome-extensions','disable',lockscreen_install.UUID],capture_output=True)
    subprocess.run(['gnome-extensions','disable','zorin11-motion@zorin-os-fixes'],capture_output=True)
    subprocess.run(['gnome-extensions','disable','zorin11-audio@zorin-os-fixes'],capture_output=True)
    subprocess.run(['gnome-extensions','disable','zorin11-glass@zorin-os-fixes'],capture_output=True)
    subprocess.run(['gnome-extensions','disable',desktop_menu_install.UUID],capture_output=True)
    subprocess.run(['gnome-extensions','disable',UUID],capture_output=True)
    wait_until_off()
    let_shell_clean_up()
    if DEST.joinpath('app.py').exists():
        # Ask only an existing instance to quit, without starting a new UI.
        Gio,GLib=gnome_setup.bindings()
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        owner=bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','NameHasOwner',GLib.Variant('(s)',('local.zorin11.DesktopHub',)),None,Gio.DBusCallFlags.NONE,2000,None).unpack()[0]
        if owner:subprocess.run(['/usr/bin/python3',str(DEST/'app.py'),'--quit'],env=dict(os.environ,GDK_BACKEND='x11'),timeout=10)
    import sys
    sys.path.insert(0,str(ROOT/'companion'))
    import wallpaper
    wallpaper.restore()
    import files_style
    files_style.sync(False)
    import window_style
    css=HOME/'.config/gtk-3.0/gtk.css'
    recorded={r['path']:r['after'] for r in json.loads(FILES.read_text())}.get(str(css)) if FILES.exists() else None
    # Edited since the install: remove only our block and keep the rest.
    if recorded and css.exists() and css.read_bytes()!=base64.b64decode(recorded):window_style.sync(False,css)
    import taskbar_size
    taskbar_size.restore()
    import task_manager
    try:task_manager.restore()
    except (OSError,subprocess.SubprocessError) as error:print('Mission Center settings were not restored:',error)
    if FILES.exists():
        remaining=[]
        for record in json.loads(FILES.read_text()):
            path=Path(record['path'])
            try:
                if not path.exists() or edited_since(path,record):
                    print('Preserving later file change:',path);continue
                if record['before'] is None:path.unlink()
                else:path.write_bytes(base64.b64decode(record['before']))
            except OSError:
                remaining.append(record)
        if remaining:gnome_setup.save(remaining,FILES)
        else:FILES.unlink()
    desktop_menu_install.cleanup()
    motion_install.cleanup()
    lockscreen_install.cleanup()
    subprocess.run(['systemctl','--user','daemon-reload'],capture_output=True)
    gnome_setup.restore()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Restore the previous GNOME desktop.')
    parser.add_argument('action',choices=['restore'])
    parser.parse_args()
    restore()
