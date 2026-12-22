import assert from 'node:assert/strict';
import {isGlassApp, enabledIn, wantsGlass} from '../gnome-glass-extension/model.js';
for (const id of ['com.anthropic.Claude', 'Chatgpt', 'ChatGPT', 'Codex']) assert(isGlassApp([null, id]), id);
for (const id of [null, '', 'firefox', 'claude-notes', 'org.gnome.Nautilus']) assert(!isGlassApp([id]), String(id));
assert(enabledIn('') && enabledIn('broken') && enabledIn('null') && enabledIn('{"enabled":true}') && !enabledIn('{"enabled":false}'));
const normal = {enabled: true, contrast: false, type: 0, skipTaskbar: false, fullscreen: false};
assert(wantsGlass(normal));
for (const change of [{enabled: false}, {contrast: true}, {type: 3}, {skipTaskbar: true}, {fullscreen: true}])
    assert(!wantsGlass({...normal, ...change}), JSON.stringify(change));
console.log('PASSED app glass rules');
