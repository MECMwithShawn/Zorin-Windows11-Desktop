// Pure rules, kept free of Shell imports so tests can load them.
// Codex runs inside the ChatGPT desktop app, so its windows use that name.
const APPS = /^(com\.anthropic\.claude|chatgpt|codex)$/i;

export const OPACITY = 230;
export const BLUR = 36;

export function isGlassApp(ids) {
    return ids.some(id => APPS.test(id || ''));
}

// Saved by Settings. On unless it was switched off.
export function enabledIn(text) {
    try {
        return JSON.parse(text)?.enabled !== false;
    } catch {
        return true;
    }
}

// Window type 0 is Meta.WindowType.NORMAL; menus and dialogs stay solid.
export function wantsGlass({enabled, contrast, type, skipTaskbar, fullscreen}) {
    return enabled && !contrast && type === 0 && !skipTaskbar && !fullscreen;
}
