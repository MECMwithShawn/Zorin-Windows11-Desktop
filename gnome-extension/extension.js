import Atk from 'gi://Atk';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import GdkPixbuf from 'gi://GdkPixbuf';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import {Extension, InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {TaskbarProgress} from './taskbar-progress.js';
import {TaskbarCentering} from './taskbar-centering.js';
import {MaximizeHover} from './maximize-hover.js';
import {SnapSuggestions} from './snap-suggestions.js';
import {DragSnapGroups} from './drag-snap-groups.js';
import {TaskbarSnapGroups} from './taskbar-snap-groups.js';
import {AppearanceOverlay} from './axAppearance.js';
import {KeyringYubiKey} from './keyring-yubikey.js';
import {TrayDrawer} from './tray-drawer.js';

const XML = `<node><interface name="local.zorin11.Gnome">
<method name="Call"><arg direction="in" type="s"/><arg direction="out" type="s"/></method>
<method name="Capture"><arg direction="in" type="t"/><arg direction="out" type="s"/></method>
</interface></node>`;
const ACTIONS = {'start':'--toggle-start','search':'--search','explorer':'--explorer','settings':'--settings',
'quick':'--quick-settings','notifications':'--notifications','snap':'--snap-layouts','tasks':'--task-view',
'new-desktop':'--desktop new','previous-desktop':'--desktop left','next-desktop':'--desktop right',
'close-desktop':'--desktop close','groups':'--peek','terminal':'--terminal','switch-next':'--switch-next','switch-previous':'--switch-previous'};

// Only cycling actions repeat while held; everything else starts one process per press.
const REPEATS = new Set(['switch-next','switch-previous','previous-desktop','next-desktop']);

// Zorin Taskbar's own module instance, so its live menu class is the one changed.
const TASKBAR_MENU = 'file:///usr/share/gnome-shell/extensions/zorin-taskbar@zorinos.com/appIcons.js';

export default class Zorin11 extends Extension {
    enable() {
        try {
            this._start();
        } catch (error) {
            // Hand every shortcut and menu back before GNOME reports the error.
            this.disable();
            throw error;
        }
    }
    _part(name, create) {
        // One broken feature must not take the Start menu and shortcuts with it.
        try {
            return create();
        } catch (error) {
            console.error(`Windows 11 desktop: ${name} is off:`, error);
            return null;
        }
    }
    _start() {
        this._signals=[]; this._buttons=[]; this._hidden=new Map();
        this._mappedWindows=new WeakSet(this._windows());
        this._settings=this.getSettings();
        this._bindingChanges=[];
        let recovery=[];
        try {const [ok,data]=GLib.file_get_contents(GLib.build_filenamev([GLib.get_home_dir(),'.config/zorin11-gnome/integration-backup.json']));if(ok)recovery=JSON.parse(new TextDecoder().decode(data));}catch(e){}
        for(const [schema,keys] of Object.entries({
            'org.gnome.shell.keybindings':['toggle-application-view','focus-active-notification'],
            'org.gnome.desktop.wm.keybindings':['switch-applications','switch-applications-backward','switch-windows','switch-windows-backward']})) {
            const settings=new Gio.Settings({schema_id:schema});
            for(const key of keys) {
                let before=settings.get_value(key);
                const record=recovery.find(r=>r.schema===schema&&r.key===key);
                if(record&&before.print(true)===record.new)before=GLib.Variant.parse(null,record.old,null,null);
                this._bindingChanges.push({settings,key,before});settings.set_strv(key,[]);
            }
        }
        this._tracker=Shell.WindowTracker.get_default();
        this._notifyIds=new WeakMap();this._nextNotify=1;this._read=new Set();
        this._bridge=Gio.DBusExportedObject.wrapJSObject(XML,this);
        this._bridge.export(Gio.DBus.session,'/local/zorin11/Gnome');
        this._owner=Gio.bus_own_name_on_connection(Gio.DBus.session,'local.zorin11.Gnome',Gio.BusNameOwnerFlags.NONE,null,null);
        this._nativeKeys=false;this._nativeNotice=false;
        for (const key of Object.keys(ACTIONS)) this._bindKey(key);
        this._injections=new InjectionManager();
        this._menu=null;this._dateMenus=new WeakSet();this._nativeDateMenus=new WeakMap();this._dateMenu=null;this._sizedPanels=new Set();
        this._connect(Main.extensionManager,'extension-state-changed',(_,extension)=>{
            if(extension.uuid==='zorin-menu@zorinos.com')this._syncMenu();
            if(extension.uuid==='zorin-taskbar@zorinos.com')this._watchTaskbar();
        });
        this._syncMenu();
        this._connect(global.window_manager, 'map', (_, actor) => {
            const win = actor.meta_window;
            if (!win || this._mappedWindows.has(win)) return;
            this._mappedWindows.add(win);
            this._placeCompanion(win);
        });
        this._connect(this._settings,'changed::start-button',()=>this._panels());
        this._connect(this._settings,'changed::task-view-button',()=>this._panels());
        this._connect(Main.layoutManager,'monitors-changed',()=>{this._startMonitor=null;this._panels();});
        this._watchTaskbar();
        this._panels();
        this._axAppearance = this._part('appearance', () => new AppearanceOverlay(St.ThemeContext.get_for_stage(global.stage)));
        this._taskbarProgress = this._part('taskbar progress', () => new TaskbarProgress());
        this._taskbarCentering = this._part('taskbar centering', () => new TaskbarCentering(this._settings));
        this._maximizeHover = this._part('maximize hover', () => new MaximizeHover(this._settings));
        this._snapSuggestions = this._part('snap suggestions', () => new SnapSuggestions());
        this._dragSnapGroups = this._part('snap groups', () => new DragSnapGroups(() => this._taskbarSnapGroups?.refresh()));
        this._taskbarSnapGroups = this._dragSnapGroups && this._part('taskbar snap groups', () => new TaskbarSnapGroups(this._dragSnapGroups));
        this._keyringYubiKey = this._part('keyring prompt', () => new KeyringYubiKey());
        this._trayDrawer = this._part('tray drawer', () => new TrayDrawer(this._settings));
    }
    _watchTaskbar() {
        // The taskbar can finish loading after this extension, or replace its
        // event emitter when re-enabled. Listen once per live instance.
        this._redirectTaskbarMenu();
        const taskbar = global.zorinTaskbar;
        if (this._taskbar === taskbar) return;
        if (this._taskbar) this._taskbar.disconnect(this._panelsCreated);
        this._taskbar = taskbar;
        if (taskbar) {
            this._panelsCreated = taskbar.connect('panels-created', () => this._panels());
            if (taskbar.panels?.length) this._panels();
        }
    }
    _syncMenu() {
        const menu=Main.extensionManager.lookup('zorin-menu@zorinos.com')?.stateObj;
        if(menu&&menu!==this._menu) {
            this._menu=menu;
            this._injections.overrideMethod(menu,'_toggleMenu',()=>()=>this._launch('start'));
            // Zorin can enable after us and rebuild its buttons with the taskbar.
            this._injections.overrideMethod(menu,'_enableButton',original=>button=>{
                original.call(menu,button);this._hideMenu(button);
            });
        }
        this._panels();
    }
    _bindKey(key) {
        Main.wm.addKeybinding(key,this._settings,REPEATS.has(key)?Meta.KeyBindingFlags.NONE:Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,Shell.ActionMode.NORMAL,()=>this._launch(key));
    }
    _connect(object,signal,callback) {const id=object.connect(signal,callback);this._signals.push([object,id]);}
    _launch(action, button = null) {
        const runtime=GLib.getenv('ZORIN11_RUNTIME_DIR') || GLib.build_filenamev([GLib.get_home_dir(),'.local/share/zorin11-hub']);
        const path=GLib.build_filenamev([runtime,'app.py']);
        // GTK uses XWayland for desktop/group positioning; native Wayland clients
        // are enumerated and controlled by Mutter through this extension.
        const launcher=new Gio.SubprocessLauncher({flags:Gio.SubprocessFlags.NONE});
        launcher.setenv('GDK_BACKEND','x11',true);
        const args = ACTIONS[action].split(' ');
        if (action === 'start' || action === 'search') {
            const panel = button && Main.layoutManager.findMonitorForActor(button);
            const connector = panel ? '' : this._settings.get_string('start-connector');
            const fixed = connector ? global.backend.get_monitor_manager().get_monitor_for_connector(connector) : -1;
            const fallback = this._settings.get_boolean('start-at-pointer')
                ? global.display.get_current_monitor() : Main.layoutManager.primaryIndex;
            const index = panel?.index ?? (fixed >= 0 && Main.layoutManager.monitors[fixed] ? fixed : fallback);
            this._startMonitor = {index, until: GLib.get_monotonic_time() + 3000000};
            const area = global.workspace_manager.get_active_workspace().get_work_area_for_monitor(index);
            args.push('--start-area', ...[area.x, area.y, area.width, area.height].map(String));
        }
        const argv = action === 'terminal' ? [GLib.build_filenamev([runtime,'terminal.py'])] : [path, ...args];
        const started = GLib.get_monotonic_time();
        const process = launcher.spawnv(['/usr/bin/python3', ...argv]);
        process.wait_async(null, (_process, result) => {
            try { process.wait_finish(result); } catch (e) { return; }
            if (!this._injections) return;
            // A running companion answers at once. An early error means nothing opened.
            if (process.get_successful()) this._useNativeKeys(false);
            else if (GLib.get_monotonic_time() - started < 10000000) this._openNative(action);
        });
    }
    _useNativeKeys(native) {
        if (this._nativeKeys === native) return;
        this._nativeKeys = native;
        const ours = ['switch-next', 'switch-previous'];
        if (native) for (const key of ours) Main.wm.removeKeybinding(key);
        for (const {settings, key, before} of this._bindingChanges) {
            if (settings.schema_id !== 'org.gnome.desktop.wm.keybindings') continue;
            if (native) settings.set_value(key, before);
            else settings.set_strv(key, []);
        }
        if (!native) for (const key of ours) this._bindKey(key);
    }
    _openNative(action) {
        // The companion did not start. Use what Zorin already provides instead of doing nothing.
        console.warn(`Windows 11 desktop: the companion failed; using the native ${action} action`);
        this._useNativeKeys(true);
        if (!this._nativeNotice) {
            this._nativeNotice = true;
            Main.notify('Windows 11 desktop', "Part of the desktop could not start, so Zorin's own menus are being used.");
        }
        const time = global.get_current_time(), workspaces = global.workspace_manager;
        const current = workspaces.get_active_workspace();
        const spawn = (...argv) => Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
        try {
            switch (action) {
            case 'start': Main.overview.visible ? Main.overview.hide() : Main.overview.showApps(); break;
            case 'search': Main.overview.show(); Main.overview.focusSearch(); break;
            case 'tasks': Main.overview.toggle(); break;
            case 'explorer': spawn('nautilus', '--new-window'); break;
            case 'settings': spawn('gnome-control-center'); break;
            case 'terminal': spawn('gnome-terminal'); break;
            case 'quick': Main.panel.statusArea.quickSettings?.menu.toggle(); break;
            case 'notifications': {
                const menu = this._dateMenu ?? Main.panel.statusArea.dateMenu?.menu;
                this._dateMenu = null;
                if (menu) (this._nativeDateMenus.get(menu) ?? menu.open).call(menu);
                break;
            }
            case 'switch-next': case 'switch-previous': {
                const windows = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, current);
                windows.at(action === 'switch-next' ? 1 : -1)?.activate(time);
                break;
            }
            case 'previous-desktop': current.get_neighbor(Meta.MotionDirection.LEFT).activate(time); break;
            case 'next-desktop': current.get_neighbor(Meta.MotionDirection.RIGHT).activate(time); break;
            case 'new-desktop': workspaces.append_new_workspace(true, time); break;
            case 'close-desktop': if (workspaces.n_workspaces > 1) workspaces.remove_workspace(current, time); break;
            }
        } catch (error) {
            console.error(`Windows 11 desktop: native ${action}:`, error);
        }
    }
    _hideMenu(button) {
        if(this._hidden.has(button))return;
        const visible=button.visible;
        const id=button.connect('notify::visible',()=>{if(button.visible)button.hide();});
        const destroyed=button.connect('destroy',()=>this._hidden.delete(button));
        this._hidden.set(button,{id,destroyed,visible});button.hide();
    }
    _taskbarButton(action, label, icon, contrastIconName = null) {
        const button = new PanelMenu.Button(0.5, label, true);
        button.accessible_role = Atk.Role.PUSH_BUTTON;
        button.add_style_class_name('zorin11-taskbar-button');
        button.add_child(icon);
        const settings = St.Settings.get();
        const originalIcon = icon.gicon;
        const contrastIcon = contrastIconName ? Gio.ThemedIcon.new(contrastIconName) : null;
        const updateContrast = () => {
            if (settings.high_contrast)
                button.add_style_class_name('zorin11-taskbar-high-contrast');
            else
                button.remove_style_class_name('zorin11-taskbar-high-contrast');
            if (contrastIcon)
                icon.gicon = settings.high_contrast ? contrastIcon : originalIcon;
        };
        settings.connectObject('notify::high-contrast', updateContrast, button);
        updateContrast();
        button.connect('button-press-event', () => {
            this._launch(action, button);
            return Clutter.EVENT_STOP;
        });
        button.connect('key-press-event', (_actor, event) => {
            const key = event.get_key_symbol();
            if (key === Clutter.KEY_Escape) {
                global.stage.set_key_focus(null);
                global.display.focus_default_window(event.get_time());
                return Clutter.EVENT_STOP;
            }
            if (key !== Clutter.KEY_Return && key !== Clutter.KEY_KP_Enter && key !== Clutter.KEY_space)
                return Clutter.EVENT_PROPAGATE;
            if (!(event.get_flags() & Clutter.EventFlags.FLAG_REPEATED))
                this._launch(action, button);
            return Clutter.EVENT_STOP;
        });
        this._buttons.push(button);
        return button;
    }
    _panels() {
        for(const b of this._buttons)b.destroy();this._buttons=[];
        const panels=global.zorinTaskbar?.panels?.map(p=>p.panel) || [Main.panel];
        for(const panel of panels) {
            const old=panel.statusArea['zorin-menu'];
            if(old)this._hideMenu(old);
            // The last number evens out the empty margin in each drawing.
            for (const [i, [action, label, name, contrastIconName, fill]] of [
                ['start', 'Start', 'start.svg', 'view-app-grid-symbolic', .92],
                ['search', 'Search', 'search.svg', 'system-search-symbolic', 1],
                ['tasks', 'Task View', 'taskview.svg', 'focus-windows-symbolic', 1.14],
            ].entries()) {
                if (action === 'tasks' && !this._settings.get_boolean('task-view-button')) continue;
                // Start can use the image chosen in Search & Start settings when it still exists.
                const custom=action==='start'?this._settings.get_string('start-button'):'';
                const file=custom&&GLib.file_test(custom,GLib.FileTest.IS_REGULAR)?custom:`${this.path}/${name}`;
                const icon = new St.Icon({gicon:Gio.icon_new_for_string(file),icon_size:24});
                const button = this._taskbarButton(action, label, icon, contrastIconName);
                this._followIconSize(panel, button, icon, fill);
                panel.addToStatusArea(`zorin11-${action}`, button, i, 'left');
            }
            this._followTraySize(panel);
            // The taskbar clock opens notifications and calendar (see _redirectDateMenus).
            for (const [i, [action, label, iconName]] of [
                ['quick', 'Quick Settings', 'preferences-system-symbolic'],
            ].entries()) {
                const icon = new St.Icon({icon_name:iconName, icon_size:18});
                const button = this._taskbarButton(action, label, icon);
                panel.addToStatusArea(`zorin11-${action}`, button, i, 'right');
                this._followIconSize(panel, button, icon, .56);
            }
        }
        this._redirectDateMenus(panels);
    }
    _followTraySize(panel) {
        // Status icons and the clock grow with the bar (see stylesheet.css).
        const update = () => {
            const bar = global.zorinTaskbar?.panels?.find(p => p.panel === panel)?.geom?.iconSize;
            const size = bar ? bar / St.ThemeContext.get_for_stage(global.stage).scale_factor : 0;
            for (const [name, on] of [['zorin11-bar-large', size >= 56 && size < 64], ['zorin11-bar-xlarge', size >= 64]])
                on ? panel.add_style_class_name(name) : panel.remove_style_class_name(name);
        };
        panel.disconnectObject(this);
        panel.connectObject('notify::height', update, this);
        update();
        if (!this._sizedPanels.has(panel)) {
            this._sizedPanels.add(panel);
            panel.connect('destroy', () => this._sizedPanels?.delete(panel));
        }
    }
    _followIconSize(panel, button, icon, fill) {
        // Zorin draws app icons 16px smaller than the bar. Follow it when resized.
        const update = () => {
            const bar = global.zorinTaskbar?.panels?.find(p => p.panel === panel)?.geom?.iconSize;
            const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
            if (bar) icon.icon_size = Math.round(Math.max(16, bar / scale - 16) * fill);
        };
        panel.connectObject('notify::height', update, button);
        update();
    }
    _openSettings(page) {
        const runtime=GLib.getenv('ZORIN11_RUNTIME_DIR') || GLib.build_filenamev([GLib.get_home_dir(),'.local/share/zorin11-hub']);
        return ['/usr/bin/env','GDK_BACKEND=x11','/usr/bin/python3',GLib.build_filenamev([runtime,'app.py']),'--settings',page];
    }
    _redirectTaskbarMenu() {
        // Settings entries in the taskbar's right-click menu open the companion.
        const taskbar = Main.extensionManager.lookup('zorin-taskbar@zorinos.com')?.stateObj;
        if (taskbar && taskbar !== this._taskbarExtension) {
            this._taskbarExtension = taskbar;
            this._injections.overrideMethod(taskbar, 'openPreferences', () => () =>
                Gio.Subprocess.new(this._openSettings('taskbar'), Gio.SubprocessFlags.NONE));
        }
        if (this._menuModule) return;
        this._menuModule = import(TASKBAR_MENU).then(({MyShowAppsIconMenu}) => {
            if (!this._injections) return;
            const pages = {'gnome-control-center': 'home', 'zorin-appearance': 'personalization'};
            const command = page => this._openSettings(page);
            this._injections.overrideMethod(MyShowAppsIconMenu.prototype, '_appendItem', original => function (info) {
                const page = info.cmd.length === 1 ? pages[info.cmd[0]] : null;
                return original.call(this, page ? {
                    title: page === 'home' ? info.title : 'Personalize', cmd: command(page),
                } : info);
            });
        }).catch(error => console.error('Taskbar menu:', error));
    }
    _redirectDateMenus(panels) {
        // The taskbar clock is GNOME's date menu. Its own calendar popup would be a
        // second calendar, so clicks, keys and Super+V open the companion's
        // notifications-and-calendar panel instead.
        for(const panel of new Set([Main.panel,...panels])) {
            const menu=panel.statusArea?.dateMenu?.menu;
            if(!menu||this._dateMenus.has(menu))continue;
            this._dateMenus.add(menu);
            if(menu.isOpen)menu.close();
            this._injections.overrideMethod(menu,'open',original=>{
                this._nativeDateMenus.set(menu,original);
                return ()=>{this._dateMenu=menu;this._launch('notifications');};
            });
        }
    }
    _placeCompanion(win) {
        const title=win.get_title() || '';
        if(!['Zorin 11 Start','Zorin 11 Search','Quick settings','Notifications and calendar'].includes(title))return;
        if(!(win.get_wm_class() || '').toLowerCase().startsWith('zorin11'))return;
        let index = global.display.get_current_monitor();
        const centered = title === 'Zorin 11 Start' || title === 'Zorin 11 Search';
        if (centered) {
            const target = this._startMonitor;
            this._startMonitor = null;
            index = target && target.until >= GLib.get_monotonic_time()
                ? target.index : Main.layoutManager.primaryIndex;
        }
        const area = global.workspace_manager.get_active_workspace().get_work_area_for_monitor(index);
        const r=win.get_frame_rect();
        const x=centered?area.x+(area.width-r.width)/2:area.x+area.width-r.width-12;
        win.move_frame(true,Math.round(x),Math.max(area.y+12,area.y+area.height-r.height-12));
        win.make_above();win.activate(global.get_current_time());
    }
    _windows(){return global.get_window_actors().map(a=>a.meta_window).filter(w=>w&&!w.is_override_redirect());}
    _window(id){const w=this._windows().find(w=>w.get_stable_sequence()===id);if(!w)throw Error('That window has closed.');return w;}
    _rows() {
        const focus=global.display.focus_window;
        return this._windows().map(w=>{
            const r=w.get_frame_rect(),app=this._tracker.get_window_app(w);
            return {id:w.get_stable_sequence(),title:w.get_title()||'',app:app?.get_id()||'',
                cls:w.get_wm_class()||app?.get_id()||'',pid:w.get_pid(),
                rect:[r.x,r.y,r.width,r.height],workspace:w.get_workspace()?.index()??0,
                minimized:w.minimized,maximized:w.get_maximized()!==0,fullscreen:w.is_fullscreen(),
                skip:w.skip_taskbar,type:w.get_window_type(),sticky:w.is_on_all_workspaces(),
                resizable:w.allows_resize(),focused:w===focus};
        });
    }
    _notifications() {
        const rows=[];
        for(const source of Main.messageTray.getSources())for(const n of source.notifications) {
            if(!this._notifyIds.has(n))this._notifyIds.set(n,String(this._nextNotify++));
            const id=this._notifyIds.get(n);
            rows.push({n,id,time:(n.datetime?.to_unix()||Date.now()/1000)*1000,app:source.title||'Notification',
                appId:source.app?.get_id()||'',title:n.title||'',body:n.body||'',read:n.acknowledged||this._read.has(id)});
        }
        return rows;
    }
    async CaptureAsync([id],invocation) {
        try {
            const w=this._window(id),actor=w.get_compositor_private();
            if(w.minimized||!actor||actor.width*actor.height>18000000){invocation.return_value(new GLib.Variant('(s)',['']));return;}
            const texture=actor.paint_to_content(null).get_texture();
            const stream=Gio.MemoryOutputStream.new_resizable();
            const pix=await Shell.Screenshot.composite_to_stream(texture,0,0,texture.get_width(),texture.get_height(),1,null,0,0,1,stream);
            stream.close(null);
            const ratio=Math.min(480/pix.width,280/pix.height,1);
            const scaled=pix.scale_simple(Math.max(1,Math.round(pix.width*ratio)),Math.max(1,Math.round(pix.height*ratio)),GdkPixbuf.InterpType.BILINEAR);
            const [ok,bytes]=scaled.save_to_bufferv('png',[],[]);
            invocation.return_value(new GLib.Variant('(s)',[ok?GLib.base64_encode(bytes):'']));
        }catch(e){invocation.return_value(new GLib.Variant('(s)',['']));}
    }
    Call(text) {
        if(text.length>65536)throw Error('Request too large');
        const p=JSON.parse(text), wm=global.workspace_manager;
        let result=true;
        switch(p.op) {
        case 'taskbar-status': result=this._taskbarProgress?.snapshot() || [];break;
        case 'snap-suggestions-ready': result=this._snapSuggestions?.ready === true;break;
        case 'panels': result=(global.zorinTaskbar?.panels?.map(panel=>panel.panel)||[Main.panel]).map(panel=>({
            zorinStartVisible:panel.statusArea['zorin-menu']?.visible||false,
            windowsStartVisible:panel.statusArea['zorin11-start']?.visible||false}));break;
        case 'snapshot': result={windows:this._rows(),current:wm.get_active_workspace_index(),count:wm.n_workspaces,
            names:new Gio.Settings({schema_id:'org.gnome.desktop.wm.preferences'}).get_strv('workspace-names'),
            workareas:Main.layoutManager.monitors.map(monitor => {
                const area = wm.get_active_workspace().get_work_area_for_monitor(monitor.index);
                return [area.x, area.y, area.width, area.height];
            }),
            width:global.stage.width,height:global.stage.height};break;
        case 'window': {
            const w=this._window(p.id),stamp=global.get_current_time();
            switch(p.action){
            case 'activate': w.get_workspace().activate(stamp);w.unminimize();w.activate(stamp);break;
            case 'close':w.delete(stamp);break;
            case 'minimize':w.minimize();break;
            case 'unminimize':w.unminimize();break;
            case 'maximize':w.maximize(Meta.MaximizeFlags.BOTH);break;
            case 'unmaximize':w.unmaximize(Meta.MaximizeFlags.BOTH);break;
            case 'fullscreen':p.value?w.make_fullscreen():w.unmake_fullscreen();break;
            case 'move': {
                if(!Array.isArray(p.rect)||p.rect.length!==4||!p.rect.every(Number.isFinite)||p.rect[2]<1||p.rect[3]<1||p.rect.some(v=>Math.abs(v)>100000))throw Error('Invalid rectangle');
                if(!w.allows_resize())throw Error('Window cannot be resized');
                w.unmaximize(Meta.MaximizeFlags.BOTH);w.unmake_fullscreen();w.move_resize_frame(true,...p.rect.map(Math.round));break;
            }
            case 'workspace':if(!Number.isInteger(p.index)||p.index<0||p.index>=wm.n_workspaces)throw Error('Unknown desktop');w.change_workspace_by_index(p.index,false);break;
            default:throw Error('Unknown window action');
            }break;
        }
        case 'workspace': {
            if(!Number.isInteger(p.index)||p.index<0||p.index>=wm.n_workspaces)throw Error('Unknown desktop');
            wm.get_workspace_by_index(p.index).activate(global.get_current_time());break;
        }
        case 'count': {
            if(!Number.isInteger(p.count)||p.count<1||p.count>32)throw Error('Choose 1–32 desktops');
            while(wm.n_workspaces<p.count)wm.append_new_workspace(false,global.get_current_time());
            while(wm.n_workspaces>p.count)wm.remove_workspace(wm.get_workspace_by_index(wm.n_workspaces-1),global.get_current_time());
            new Gio.Settings({schema_id:'org.gnome.desktop.wm.preferences'}).set_int('num-workspaces',p.count);break;
        }
        case 'rename': {
            if(!Number.isInteger(p.index)||p.index<0||p.index>=wm.n_workspaces||typeof p.name!=='string')throw Error('Unknown desktop');
            const s=new Gio.Settings({schema_id:'org.gnome.desktop.wm.preferences'}),names=s.get_strv('workspace-names');
            while(names.length<wm.n_workspaces)names.push(`Desktop ${names.length+1}`);
            names[p.index]=p.name.slice(0,40);s.set_strv('workspace-names',names);break;
        }
        case 'notifications': result=this._notifications().slice(-200).reverse().map(({n,...row})=>row);break;
        case 'notification': {
            if(!['clear','dismiss','read'].includes(p.action))throw Error('Unknown notification action');
            for(const row of this._notifications())if(p.action==='clear'||p.ids?.includes(row.id)) {
                if(p.action==='read'){this._read.add(row.id);row.n.acknowledged=true;}
                else row.n.destroy();
            }break;
        }
        case 'modifiers':result=global.get_pointer()[2];break;
        case 'pointer':result=global.get_pointer().slice(0,2);break;
        case 'overview':Main.overview.toggle();break;
        case 'yubikey-prompt':result=!!this._keyringYubiKey?.ready;break;
        default:throw Error('Unknown operation');
        }
        return JSON.stringify(result);
    }
    disable() {
        // Shortcuts first: they are saved settings, so nothing below may keep them blank.
        for(const {settings,key,before} of this._bindingChanges || [])if(settings.get_strv(key).length===0)settings.set_value(key,before);
        this._bindingChanges=[];
        if (this._taskbar) this._taskbar.disconnect(this._panelsCreated);
        this._taskbar = null;
        this._startMonitor = null;
        this._taskbarSnapGroups?.destroy();
        this._taskbarSnapGroups = null;
        this._dragSnapGroups?.destroy();
        this._dragSnapGroups = null;
        this._snapSuggestions?.destroy();
        this._snapSuggestions = null;
        this._maximizeHover?.destroy();this._maximizeHover=null;
        this._axAppearance?.destroy();
        this._axAppearance = null;
        this._taskbarProgress?.destroy();this._taskbarProgress=null;
        this._taskbarCentering?.destroy();this._taskbarCentering=null;
        this._keyringYubiKey?.destroy();this._keyringYubiKey=null;
        this._injections?.clear();this._injections=null;this._dateMenus=null;this._nativeDateMenus=null;this._dateMenu=null;
        this._taskbarExtension=null;this._menuModule=null;
        for (const panel of this._sizedPanels ?? []) {
            panel.disconnectObject(this);
            panel.remove_style_class_name('zorin11-bar-large');
            panel.remove_style_class_name('zorin11-bar-xlarge');
        }
        this._sizedPanels=null;
        this._trayDrawer?.destroy();this._trayDrawer=null;
        for(const key of Object.keys(ACTIONS))Main.wm.removeKeybinding(key);
        for(const [obj,id] of this._signals){try{obj.disconnect(id);}catch(e){}}
        for(const b of this._buttons)b.destroy();
        for(const [actor,{id,destroyed,visible}] of this._hidden){try{actor.disconnect(id);actor.disconnect(destroyed);if(visible)actor.show();}catch(e){}}
        this._bridge?.unexport();this._bridge=null;if(this._owner)Gio.bus_unown_name(this._owner);this._owner=0;
        this._signals=[];this._buttons=[];this._hidden=new Map();
    }
}
