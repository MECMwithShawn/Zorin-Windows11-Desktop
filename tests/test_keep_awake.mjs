// Run with gjs -m tests/test_keep_awake.mjs
import {KeepAwake} from '../gnome-lockscreen-extension/keep-awake.js';

let idle = 0;
const keep = new KeepAwake(() => idle);
for (const [elapsed, recent] of [[0, true], [4999, true], [5000, false], [60000, false], [1, true]]) {
    idle = elapsed;
    if (keep.recentInput() !== recent)
        throw new Error('Wrong initial fade policy at ' + elapsed + ' ms');
}
console.log('PASS manual and idle lock fade policy');
