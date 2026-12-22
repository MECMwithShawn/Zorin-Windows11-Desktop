// The Settings finish for our own GTK 4 windows. Applies to this process only.
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';

const CSS = `
@define-color window_bg_color #203448;
@define-color window_fg_color #f4f7fb;
@define-color view_bg_color #1b2d40;
@define-color view_fg_color #f4f7fb;
@define-color headerbar_bg_color #1a2f43;
@define-color headerbar_fg_color #f4f7fb;
@define-color card_bg_color rgba(255,255,255,0.05);
@define-color card_fg_color #f4f7fb;
@define-color popover_bg_color #22384e;
@define-color popover_fg_color #f4f7fb;
@define-color dialog_bg_color #203448;
@define-color dialog_fg_color #f4f7fb;
@define-color accent_color #60cdff;
@define-color accent_bg_color #60cdff;
@define-color accent_fg_color #06202e;
window.background { background: linear-gradient(125deg, #233c53, #203448 48%, #192a3b); color: #f4f7fb; }
window.background preferencespage, window.background scrolledwindow, window.background viewport,
window.background toolbarview, window.background stack { background: none; color: inherit; }
window.background headerbar { background: linear-gradient(110deg, #2b445c, #1a2f43); color: #f4f7fb; box-shadow: none; }
window.background label.title, window.background .heading, window.background .motion-title { color: #f4f7fb; }
window.background .subtitle, window.background .dim-label { color: #c1cdd9; opacity: 1; }
window.background list.boxed-list, window.background .motion-control {
    background: rgba(255,255,255,0.05); color: #f4f7fb; box-shadow: inset 0 0 0 1px rgba(255,255,255,0.08); }
window.background list.boxed-list > row { background: none; color: inherit; }
window.background list.boxed-list > row.activatable:hover { background: rgba(255,255,255,0.05); }
window.background viewswitcher button { color: #f4f7fb; background: none; }
window.background viewswitcher button:hover { background: rgba(255,255,255,0.06); }
window.background viewswitcher button:checked { background: rgba(255,255,255,0.12); }
window.background entry, window.background spinbutton, window.background dropdown > button {
    background: #1b1c1e; color: #f4f7fb; }
window.background .motion-card { background: rgba(255,255,255,0.05); color: #f4f7fb; border-color: rgba(255,255,255,0.10); }
window.background .motion-card:checked { background: rgba(96,205,255,0.16); border-color: #60cdff; }
window.background button.text-button:not(.suggested-action):not(.destructive-action):not(.motion-card) {
    background: rgba(255,255,255,0.08); color: #f4f7fb; }
window.background button.suggested-action { background: #60cdff; color: #06202e; }
window.background switch { background: rgba(255,255,255,0.14); }
window.background switch:checked { background: #60cdff; }
window.background scale highlight { background: #60cdff; }
window.background scale slider { background: #f4f7fb; }
popover > contents, popover > arrow { background: #22384e; color: #f4f7fb; }
`;

// Same switches as the companion: Midnight Acrylic on desktop, dark mode and contrast.
export function wanted(config, dark, contrast) {
    if (!dark || contrast) return false;
    return config?.midnight_desktop ?? config?.midnight ?? true;
}

export function followSettings() {
    const display = Gdk.Display.get_default();
    const provider = new Gtk.CssProvider();
    provider.load_from_data(CSS, -1);
    const look = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
    const access = new Gio.Settings({schema_id: 'org.gnome.desktop.a11y.interface'});
    const folder = GLib.getenv('ZORIN11_CONFIG_DIR') || GLib.build_filenamev([GLib.get_user_config_dir(), 'zorin11-hub']);
    const file = Gio.File.new_for_path(GLib.build_filenamev([folder, 'ax-appearance.json']));
    let shown = false;
    const update = () => {
        let config = null;
        try {
            config = JSON.parse(new TextDecoder().decode(file.load_contents(null)[1]));
        } catch {
            // Never saved: use the defaults.
        }
        const next = wanted(config, look.get_string('color-scheme') === 'prefer-dark', access.get_boolean('high-contrast'));
        if (next === shown) return;
        shown = next;
        if (next) Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1);
        else Gtk.StyleContext.remove_provider_for_display(display, provider);
    };
    look.connect('changed::color-scheme', update);
    access.connect('changed::high-contrast', update);
    let monitor = null;
    try {
        monitor = file.monitor(Gio.FileMonitorFlags.WATCH_MOVES, null);
        monitor.connect('changed', update);
    } catch {
        // The next opening picks up a change.
    }
    update();
    return {look, access, monitor}; // keep the listeners alive with the application
}
