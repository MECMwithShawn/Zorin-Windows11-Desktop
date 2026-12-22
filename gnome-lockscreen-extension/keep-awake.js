// Only the initial fade is customized. GNOME owns blanking and lock notifications.
const RECENT_INPUT = 5000;

export class KeepAwake {
    constructor(idleTime) {
        this._idleTime = idleTime;
    }

    recentInput() {
        return this._idleTime() < RECENT_INPUT;
    }
}
