import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {AppearanceOverlay, nightAt, matchingTheme, midnightCss, overlayCss} from '../gnome-extension/axAppearance.js';

function expect(condition, detail) {
    if (!condition)
        throw Error(detail);
}
const data = {enabled: true, accent: '#60cdff', height: 34, radius: 10, osd: 'compact',
    light: 405, dark: 1230};
expect(nightAt(data, 404) && !nightAt(data, 405), 'morning boundary');
expect(!nightAt(data, 1229) && nightAt(data, 1230), 'evening boundary');
expect(nightAt({...data, light: 800, dark: 420}, 720), 'daytime dark interval');
expect(nightAt({...data, dark: 405}, 720) === null, 'invalid interval');
expect(matchingTheme('ZorinBlue-Dark', false) === 'ZorinBlue-Light', 'Zorin theme conversion');
expect(!matchingTheme('MyCustom-Dark', true), 'custom theme protection');
expect(overlayCss(data).includes('.osd-window'), 'overlay rules');
expect(!overlayCss({...data, enabled: false}), 'opt in');
expect(!overlayCss({...data, radius: '-1;'}), 'invalid radius');
expect(!overlayCss({...data, accent: '#000000;}'}), 'invalid accent');
expect(midnightCss({}).includes('.zorintaskbarPanel'), 'desktop enabled without a config file');
expect(!midnightCss(null) && !midnightCss([]), 'high contrast and invalid config bypass');
expect(!midnightCss({midnight: false}), 'retain existing opt-out');
expect(!midnightCss({midnight_desktop: false}), 'desktop only opt-out');
expect(midnightCss({midnight: false, midnight_desktop: true}).includes('.notification-banner'),
    'independent desktop opt-in');
expect(!midnightCss({midnight_desktop: 'true'}), 'reject invalid switch');
expect(!midnightCss({...data, accent: 'injection'}).includes('injection'), 'static palette');
for (const config of [{}, {...data, material: 'solid'}]) {
    const css = midnightCss(config);
    expect(css.includes('.popup-menu .popup-menu-content'), 'keep ordinary menus styled');
    for (const surface of ['.popup-menu-content.snap-assistant', '.popup-window-preview-container', '.zorin11-snap-group-card'])
        expect(css.includes(surface), 'match Settings on ' + surface);
}
const instance = Object.create(AppearanceOverlay.prototype);
let path;
const theme = {
    load_stylesheet(file) {
        path = file.get_path();
        const [ok, bytes] = file.load_contents(null);
        expect(ok && new TextDecoder().decode(bytes) === overlayCss(data), 'stylesheet payload');
    },
    unload_stylesheet(file) {
        expect(file.get_path() === path, 'clean up same file');
    },
};
instance._context = {get_theme: () => theme};
instance._render(overlayCss(data));
expect(GLib.file_test(path, GLib.FileTest.EXISTS), 'stylesheet remains available during use');
instance._render('');
expect(!Gio.File.new_for_path(path).query_exists(null), 'temporary file removed');
// GNOME copies the sheet into a new theme object; the deleted file must leave that one too.
const unloaded = [];
const themed = name => ({load_stylesheet() {}, unload_stylesheet() { unloaded.push(name); }});
let live = themed('old');
instance._context = {get_theme: () => live};
instance._render(overlayCss(data));
live = themed('new');
instance._render('');
expect(unloaded.join() === 'old,new', 'remove the file from the copied theme');
const calls = [];
instance._desktop = {
    get_string: () => 'KeepMyCustomTheme',
    set_string: (key, value) => calls.push([key, value]),
};
instance._alive = true;
instance._applyNight(false);
instance._applyNight(false);
instance._applyNight(true);
expect(JSON.stringify(calls) === JSON.stringify([
    ['color-scheme','prefer-light'],['color-scheme','prefer-dark']]), 'apply once at each transition');
print('PASS overlay, stylesheet lifecycle, schedule and custom theme retention');
