## Phase 1 stability and recovery - 2026-12-20

The accessibility changes reduce the number of applications queried. An accessibility bridge crash recurred after the initial workaround, and a later Wayland crash had a different primary stack in the Shell library. Neither trigger was reproduced. Keep internal issue #96 open for follow-up. Reliability Monitor now checks for Shell crashes separately so busy journals cannot crowd all of them out.

- **Snap Layouts (#97).** In private GNOME Wayland sessions, the caption helper sent no accessibility requests to Shell during the monitored lookups. The GTK4 fixture passed at 100%, 125% and 150%. Files, Calculator, Settings, Brave and Chrome Flatpak passed at 100%. Each test also checked dismissal, restore hover and snapping only the intended window. The Xfce panel route has simulated owner and action tests. A physical Xfce session remains unverified.
- **Resume and updates (#98).** An unconfirmed resume prevents the scheduled package command from starting. The next calendar tick can retry. Tests cover timeout, failed bus replies, graphics version changes and preserved schedules. A network-isolated systemd VM passed 18 rollback cases and six installer checks across repository and customized builds. The VM used a harmless service in place of package installation.
- **Desktop and lock (#74, #99).** A private Shell verified one desktop launch per unlock, three manual locks with immediate notifications, idle blanking and recovery from a slow extension during lock. Layout restoration and cleanup used temporary state and disposable processes. No production sign-out, suspend or password entry was required.
- **Explorer (#88, #99).** The drive monitor is created on the main loop. Explorer cut and rename targeted only visible files in both builds. The existing document exclusions and visible-selection logic were retained. A physical drive hotplug remains unverified.
- **Regression coverage.** 216 desktop and 266 companion Python tests passed across isolated X11 and GNOME runs, including the six environment-specific tests. Both builds passed private two-monitor Wayland sessions at 125%/100% and 125%/150%. This does not validate physical display wake, every GPU or long-term crash freedom.

From this directory, run the following in a disposable test environment with GNOME, XWayland and the desktop dependencies installed.

```bash
python3 -m unittest discover -s tests
(cd companion && python3 -m unittest test_atspi_target test_platform_ui test_session_actions test_session_cleanup test_layout_startup)
for scale in 100 125 150; do
    ZORIN11_TEST_HOVER_APP=gtk4 ZORIN11_TEST_HOVER_SCALE=$scale python3 tests/maximize_hover_live.py
done
python3 tests/lock_keep_on_live.py
python3 tests/gnome_desktop_menu_live.py
python3 tests/explorer_hidden_selection_live.py
```

## One notifications-and-calendar panel from the taskbar clock - 2026-11-18

- Before: clicking the taskbar clock opened GNOME's own date menu (a second calendar with its own notification list), while the bell and Win+N opened the companion's notifications-and-calendar panel. The extension now replaces the date menu's `open` on every taskbar panel, so clock clicks, keyboard activation and Super+V/Super+M (`Main.panel.toggleCalendar`) open the companion panel and GNOME's popup never appears. Disabling the extension restores the stock date menu. The separate "Notifications and calendar" taskbar button was removed because the clock now does the same thing; Win+N still opens the panel.
- New `tests/clock_calendar_live.py`: a private headless GNOME Shell 46 with the real extension and Zorin taskbar. A virtual-pointer click on the clock, a second click and `toggleCalendar` each launch the companion with `--notifications`, and the date menu stays closed. After disable, a click opens GNOME's menu again. After re-enable, the redirect returns. The test also checks that no separate notifications button is added. No JS errors. `tests/taskbar_live.py` (keyboard navigation now covers Start, Search, Task View and Quick Settings) also passed. The same test fails at the first click against `origin/master`.
- The installed extension (which also carries unmerged modules) was patched with the same hunks after backing up its `extension.js` to OneDrive, and the test passed against that installed copy. GNOME 46 Wayland loads extension code at the next sign-in, so the live session was not signed out and the click has not been observed on the signed-in desktop yet.

Run `/usr/bin/python3 tests/clock_calendar_live.py`.

## Drag-created Snap Groups in the taskbar - 2026-11-16

- Private GNOME Wayland tests used real GTK titlebar drags, Zorin's suggestion cards, and pointer hover and click on the real Zorin taskbar. At 100%, 125%, and 150%, the card restored three minimized group members to their exact snapped frames and focused the member whose icon opened the preview. Individual previews stayed available, and an unrelated app showed no group.
- Independent drags into complementary top-strip zones formed a group, and closing a member of a two-window group removed the card. At 100%, direct left and right drags formed a group and its card restored both windows. The registry checks the settled frame to recognize Mutter's ungapped halves as well as Zorin's gapped zones.
- Both Shell modules and the preview stylesheet were installed without restarting the session. The installed Shell loads the new code at the next normal sign-in. Explorer could browse OneDrive and its sync process stayed active.

Run `ZORIN11_TEST_DRAG_GROUPS=1 /usr/bin/python3 tests/top_edge_snap_live.py` at 100%, and add `ZORIN11_TEST_FRACTIONAL=1` for stacked 125% and 150% displays.

## Open-window suggestions after a Wayland drag snap - 2026-11-16

- Private GNOME Wayland tests dragged a GTK4 window into the first column and used two native suggestion-card clicks to fill the adjacent columns. The tests checked exact window rectangles and the destination display at 100%, 125%, and 150%, as well as suppression when suggestions were off. The Shell enables suggestions once its dismissal fix is active if the native preference is unset, and honors an explicit opt-out.
- The stock popup could hide unselected window actors if dismissed during its opening fade. The regression test sends Escape before that fade completes and checks that the first window stays snapped and the other windows retain their original frames, visibility, opacity and scale. The fix cancels only the fade transitions started by the suggestion popup.
- The Multitasking control passed private WebKit tests with both the repository and installed bundles. The settings and Shell files are installed, and the Shell code will load on the next normal sign-in. The installed Explorer read the mounted OneDrive folder after the companion reload.

Run `/usr/bin/python3 tests/top_edge_snap_live.py` for 100%, with `ZORIN11_TEST_FRACTIONAL=1` for the two fractional displays. Run `/usr/bin/python3 tests/top_edge_snap_settings_live.py` for the Settings controls.

## Top-edge Snap Layouts on Wayland - 2026-11-16

- A real GTK4 titlebar drag in private GNOME Shell revealed the six native layouts at 100% and on stacked 125% and 150% virtual displays. The fixture checked the strip and tile colors, a zone's placement preview, the exact window rectangle after release, retreat after hovering, Escape before selecting, and the position of an untouched window. Disabling the Settings option suppressed the strip and ordinary window dragging continued.
- The Multitasking switch passed real WebKit tests against both the repository and installed bundles. The test toggled the real Zorin setting in memory and checked that the row hides when Advanced Window Tiling is disabled. On the running desktop, GNOME reloaded the stylesheet and the companion reloaded Settings. Zorin's active layout definitions and edge-tiling preferences were preserved.
- Explorer listed the mounted OneDrive folder using its installed backend. The OneDrive process stayed active during deployment. No sign-out or sleep test was run.

Run `/usr/bin/python3 tests/top_edge_snap_live.py` for 100%, with `ZORIN11_TEST_FRACTIONAL=1` for the two fractional displays. Run `/usr/bin/python3 tests/top_edge_snap_settings_live.py` for the Settings check.

## Maximize-hover expansion on Wayland - 2026-11-15

- Real native Files (Nautilus) at 100% and 125%, Calculator at 100% and 150%, and GNOME Settings on Displays at 100% passed private maximize and restore hover tests. Each test used compositor pointer input and a real layout click. A separate GTK4 fixture verified that a content button named Maximize does not open the picker. GTK4 caption bounds are relative to the frame, so the resolver uses the frame origin rather than the shadow buffer.
- Real Chrome Flatpak passed the full hover, dismissal and zone-click flow at 100%, 125% and 150%. The resolver verifies that the browser and its accessibility proxy share the exact application scope and Flatpak instance before checking the native caption. Negative Minimize and brief-hover checks passed. Brave’s existing behavior also passed.
- The private GTK preference test verified that the Customize checkbox writes the shared hover setting on Save. The companion resolver tests passed against the installed runtime, and the isolated companion and installer suites passed. The updated Shell module will load at the next normal sign-in. Chrome needs a fresh process from **Chrome with Snap Layouts**. OneDrive stayed mounted through the companion reload.

Run `ZORIN11_TEST_HOVER_APP=nautilus /usr/bin/python3 tests/maximize_hover_live.py` and substitute `calculator`, `settings`, `brave`, or `chrome` for each test. The Chrome fixture requires a system Flatpak installation. Set `ZORIN11_TEST_HOVER_SCALE=125` or `150` where applicable.

## Maximize-hover Snap Layouts in Brave on Wayland - 2026-11-15

- Private GNOME Wayland sessions used real Brave with disposable profiles at 100%, 125%, and 150%. The test moved the real compositor pointer over Maximize and Restore, verified dismissal after leaving and pressing Escape, and clicked a layout zone. Only Brave moved. Hovering Minimize and leaving Maximize before the delay kept the picker closed. The mixed-scale fixtures allow Brave’s bounds to settle after maximizing before moving the pointer.
- The detector uses Chromium’s native caption accessibility IDs and verifies the focused window, its buffer size and the exact control rectangle before opening. It skips web content and rejects stale or ambiguous windows. The resolver tests passed against the installed helper. The usual private GNOME and isolated companion suites also passed.
- The installed **Brave with Snap Layouts** launcher enables accessibility for Brave only. It uses the normal profile and requires a fresh Brave process. Shell files load at the next normal sign-in. The user’s running browser was kept open. Other third-party apps use Win+Z. OneDrive stayed mounted through the companion reload.

Run `/usr/bin/python3 tests/maximize_hover_live.py` for the private test. Set `ZORIN11_TEST_HOVER_SCALE=125` or `150` to exercise a fractional display. [Chromium’s native caption IDs](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/browser/ui/view_ids.h)

## Physical fractional scaling on the laptop panel - 2026-11-15

- Ran identical GTK3/WebKit text and fine-line samples on the physical eDP panel at its native 2560 × 1600 @ 165 Hz. Mutter used 1.25 and the mode’s supported 1.50235 scale (shown as 150%). For both scales, the native GTK Wayland sample reported a backing scale and WebKit device pixel ratio of 2. The same sample over XWayland reported 1. In comparable compositor window captures, the XWayland text and black rules had visibly softer edges at both scales. These captures use the preview service, which normalizes resolution, and are useful for visual comparison alongside the original render scales. They do not measure the physical panel’s optical sharpness.
- Used a temporary display configuration with a timed restore fallback. Confirmed the physical display returned to 125% with the same mode and that the saved monitor configuration was byte-identical. Only the laptop panel was connected.
- The companion’s X11 setting was being inherited by apps opened from desktop entries and tools. Child launches now allow the app to select its normal Wayland or X11 backend. Explicit backend choices and the companion’s own XWayland placement behavior are preserved. True X11 apps can still look softer at fractional scale on the installed Mutter 46. The [GNOME 47 release notes](https://release.gnome.org/47/#other-changes) describe the experimental scaling support added for legacy X11 apps.

- The private mixed-scale GNOME fixture and the installed runtime both launched disposable GTK apps through a desktop entry, desktop action and Settings tool. Automatic launches used native Wayland, explicit X11 still used XWayland, and the companion process kept its original backend. OneDrive stayed mounted and active through the companion reload.

## Wayland High Contrast, Reduced Motion and fractional scaling - 2026-11-15

- The taskbar uses GNOME’s live High Contrast preference. The private fixture checked all five controls, including monochrome icons, opaque backgrounds and the white keyboard focus ring. Standard and custom Start icons return when the setting is turned off. The private GTK/WebKit fixture checked opaque surfaces, decoration removal and focus, plus independent contrast and motion toggles without reloading. It also passed against the installed companion files.
- The real two-monitor Taskbar Motion fixture checked that GNOME’s animation preference pauses the taskbar and removes active Zorin window wobble. It verified prevention of new wobble while paused, including after the vendor extension was re-enabled, and normal behavior after turning animations back on. The existing saved preset and enabled extension settings are preserved.
- The private Wayland smoke test applied 125% and 150% to two virtual outputs and verified exact positions, logical sizes, native modes, values displayed by the companion, and a native window move onto the 150% monitor. The usual Start, Explorer, Settings, flyout, Task View, preview, notification and wallpaper checks passed in that session. Display-details unit tests also cover mirrored groups, rotation and physical layout mode. The physical laptop was read at its existing 2560 × 1600 and 125%. Physical 150% rendering and XWayland sharpness remain unverified.
- The companion changes were activated by restarting its service with no app windows open. The updated Shell files load at the next normal sign-in. Local custom Shell integrations and the Explorer bundle were preserved. OneDrive stayed mounted and its daemon continued running throughout.

Run `ZORIN11_TEST_FRACTIONAL=1 /usr/bin/python3 tests/gnome_live.py` for mixed scaling, `/usr/bin/python3 tests/taskbar_live.py` and `/usr/bin/python3 tests/motion_live.py` for Shell behavior, and `/usr/bin/python3 companion/test_accessible_appearance_live.py` for GTK/WebKit preference changes.

## Keyboard controls for the Wayland taskbar - 2026-11-15

- The private GNOME 46 test opens the real **Ctrl+Alt+Tab** picker and uses **Tab** and **Shift+Tab** to reach the five custom controls. It checks accessible names, the focus ring from the actor’s theme, activation with Enter, keypad Enter and Space, one activation while holding Space, Escape out of the panel, and one pointer activation. It observes which commands the controls dispatch. The separate GNOME integration test covers the opened companion surfaces.
- Private tests also passed for taskbar centering, desktop peek, launcher progress, Start icon changes and fallback, and Shell extension disable/enable. The installed code and stylesheet load at the next normal GNOME sign-in. The local deployment preserved independent Shell integrations, and the OneDrive process stayed active.

## Wayland reliability audit - 2026-11-15

- Saved layouts for **All displays** and a **specific display** keep separate identities and startup choices. A display-only restore first uses windows already on the target display (or remembered windows from that recipe). If it launches a missing app on the primary display, it can move a single newly appearing matching window to its saved display without borrowing an existing unrelated window. Ambiguous new matches wait; app identity and launch timing cannot distinguish a concurrent independent launch of the same app. The new regressions cover saved scope and off-display matching. Saved Groups cards show their scope and can be searched by display; the native GTK fixture passed against the installed runtime. A private two-monitor GNOME session also verified normal layout restore and window isolation. It did not verify physical outputs or real sign-in.
- A synchronous GNOME window read no longer consumes notifications for window close, focus or workspace change before the next asynchronous poll. A regression and the delayed private D-Bus fixture passed.
- Initial Start/Quick Settings/Notification popup placement uses Mutter’s compositor map event, with weak tracking to prevent moving an existing popup again after minimizing it. Adaptive taskbar centering owns only the offsets it applies and preserves other tray/app effects. The private taskbar fixtures verified these cases and exercised the actual **Win+Ctrl+T** pin/unpin shortcut with native Wayland and XWayland clients.
- Pre-update backups now skip obsolete keys left by retired settings schemas, and conservative repair includes the saved Always on Top shortcut. The prior automatic archive verified against its manifest and the OneDrive checksum; the live daily 03:00 schedule and no-reboot policy were checked without installing packages. Scoped source changes preserve independent Explorer, OneDrive and desktop extension files.
- Private GNOME smoke covered Start, Explorer, Settings, flyouts, groups, Task View, native window resizing/previews, notifications and the Zorin wallpaper catalog. Separate private tests exercised lock timing and stray-extension cleanup, X11 fence drag/drop, Snipping Tool’s installed recording binary with real PipeWire and a consent fixture, and the installer/recovery and companion model suites. Five browser suites passed after bringing the Start fixture up to date with the six-column default, drag targets and unified search. GUI fixtures are opt-in so unit discovery cannot launch them on a developer’s desktop.
- The actual session reported Wayland, NVIDIA active, the laptop at 125%, and OneDrive mounted and in sync at baseline. Kernel and NetworkManager logs showed two completed suspend/resume cycles on November 15 and successful Wi-Fi activation roughly 11–12 seconds after each wake. The Dell was disconnected during this audit. External-monitor wake, mixed scaling, and real sign-in restoration remain hardware checks. The local Shell changes and removal of temporary lock-screen title logging take effect on the next normal sign-in.

Run the isolation-friendly suites from this directory:

```sh
/usr/bin/python3 -m unittest discover -s tests -p 'test_*.py'
(cd companion && env XDG_CURRENT_DESKTOP=XFCE XDG_SESSION_TYPE=x11 GSETTINGS_BACKEND=memory \
  dbus-run-session -- /usr/bin/python3 -m unittest discover -p 'test_*.py')
/usr/bin/python3 tests/gnome_live.py
/usr/bin/python3 tests/taskbar_live.py
/usr/bin/python3 tests/taskbar_center_live.py
/usr/bin/python3 tests/lock_keep_on_live.py
```

## Taskbar left on the lock screen - 2026-11-13

- Seen on the real desktop on 2026-11-13: the taskbar was drawn over the lock screen after the lid was opened. The journal shows the session unlocking at 23:09:29.28 the night before and the lid closing 0.09 s later.
- Cause, from GNOME Shell 46's `extensionSystem.js`: after an unlock, extensions are switched on one at a time. `_callExtensionDisable` returns early for an extension whose state is not yet ACTIVE, so one that is still switching on when the screen locks is skipped, finishes, and stays on. The taskbar's `enable()` is asynchronous.
- `gnome-lockscreen-extension/stray-guard.js` switches such extensions off while the screen is locked, 0.3 s, 2 s and 6 s after the mode changes and after any extension changes state. It never switches anything on; GNOME does that at the next unlock.
- `tests/test_stray_guard.mjs` covers which extensions count as strays, the settle delay, a late arrival, unlocking mid-sweep, a failing extension and teardown. `tests/lock_keep_on_live.py` reproduces the fault on a private GNOME session with a desktop-only extension whose `enable()` takes 0.8 s, then checks that it is switched off while locked and back on after unlock.
- Not yet seen on the real desktop: the installed extension loads only after a sign-out.

## Lock screen stays visible - 2026-11-04

- A D-Bus trace of a real lock showed gsd-power setting PowerSaveMode to off 2 ms after the screen saver's ActiveChanged signal. Holding that signal back was not enough: traced locks then sent no off command at all, yet still went dark, because GNOME Shell fades a manual lock to a black lightbox and waits for input. After a manual lock (input within the last 5 seconds) the add-on now skips that fade and holds the signal back for 10 minutes. Unlocking drops it; idle locks fade and sleep as before. Both stay in place while GNOME cycles extensions during a lock.
- `tests/test_keep_awake.mjs` covers holding, release on unlock, idle locks, disabling and the time limit. `tests/lock_keep_on_live.py` locks a private GNOME session over D-Bus and watches the real signal. A private session has no real displays, so whether they stay on has not yet been seen on the real machine.

## Taskbar Motion tab and Apply - 2026-10-23

- Settings → Personalization → Taskbar opens a native preferences host with Zorin’s installed Style, Position, Behavior and Action pages plus Motion. The vendor source is loaded in place through GNOME 46’s preferences loader; vendor files and the companion frontend are unchanged. A separate Taskbar settings Start entry provides immediate access. Quick Settings Customize motion opens the same tab.
- Motion previews use delayed GSettings writes. Apply commits them and updates the active extension; Revert and closing without Apply discard them. Restore defaults waits for Apply too. Apply can enable an already-known disabled add-on, but a newly discovered add-on truthfully reports the first-sign-in requirement. It does not unpause globally disabled extensions. Preview timers stop when the Motion page is hidden or its window is inactive. Preset controls have explicit accessible names.
- The private two-monitor GNOME Wayland fixture passed the six presets, draft/Apply/Revert, persistence, disabled-extension activation, unknown-extension first-login message, native tab navigation, a real native panel-size slider, reduced-motion/battery/fullscreen pauses, and existing panel lifecycle checks. Screenshots show Motion next to the four native tabs, with Apply visible. The upstream headless GNOME app-grid/shutdown and first-frame allocation warnings documented below remain; no product JavaScript errors occurred.
- Two installer tests, twelve companion Settings tests, fifteen backup/update-guard/restore tests, and the pure JavaScript motion model test passed. The incremental installer patches only the legacy Settings launch block and preserves unrelated local code. Unsupported custom launch code fails before writing files. Recovery snapshots include the new controls and launcher.
- Installed through the existing recovery journal. The currently open companion shares its process with a OneDrive Explorer window and was left running; its in-memory Settings route changes on its next normal start. The separate Taskbar settings entry works immediately. Local AT-SPI button actions verified preview-only edits, Revert, Apply and the first-sign-in message, retaining the original six settings. All 181 protected runtime code files were unchanged, the existing companion PID stayed alive, and OneDrive reported up_to_date with zero pending items and no issues. Verified snapshots were created before and after deployment in the configured OneDrive folder. No sign-out, suspend, display changes, or OneDrive/Explorer frontend replacement was performed.

## Taskbar motion - 2026-10-23

- Added an independent GNOME 46 add-on with Aurora drift, Breathing glow, Light sweep, Edge ribbon, Active app halo and Off; saved accent/intensity/cycle settings; native GTK4 preview and native Quick Settings controls. No vendor extension file or companion frontend is replaced.
- `tests/test_motion.mjs` checks bounded geometry, cyclic timing, invalid input and pause policies. `tests/test_motion_install.py` checks the targeted file inventory, desktop launcher, schema compilation, backup coverage, update-repair membership and conservative cleanup.
- `tests/motion_live.py` runs on a private D-Bus/GSettings/Wayland session with two virtual monitors and the real Zorin taskbar. It exercises all native menu selections, GTK preset/color/sliders/defaults, preview pause, active-app geometry, Off/on, reduced motion, simulated battery state, actual Overview/fullscreen transitions, resizing, single/multiple taskbar reconstruction and extension disable/enable. Screenshots were visually inspected. The fixture adds its own private controls only to disposable source copies.
- Twenty-four installer, backup and update-guard regression tests passed. Headless GNOME retains existing upstream app-grid/shutdown diagnostics; panel reconstruction can also report a first-frame decorative-layer allocation warning before the next repaint. This is not a claim that the whole desktop is warning-free. Physical display scaling, logout and suspend/resume are not tested in this pass.
- Installed the add-on, launcher and five install/backup helper files locally through the recovery journal; all 34 prior settings originals were retained. The standalone preview is running without JavaScript errors. The taskbar extension is queued for the next normal sign-in, not claimed active in the existing Shell. A verified post-install OneDrive snapshot contains the extension and six settings. Protected application source hashes are unchanged; OneDrive reports `up_to_date`, zero pending items and no issues.

## Start appearance options and full-screen margin - 2026-10-22

- Phase 6 of the Start11-style work, built on the App style/Launcher/Full screen phase. `start_preferences.py` adds `transparency` (0/20/40/60), `corners` (style/rounded/square) and `button` (windows11/windows10/orb/custom). Each falls back on its own when the stored value is invalid.
- Transparency and corners: `src/main.jsx` sets `--start-tint`, `data-start-transparent` and `data-start-corners` on Start pages only. `src/start-more.css` turns these into the tint opacity over the backdrop, a transparent base background (the Start window already uses an RGBA visual) and corner overrides that beat each style's own radius.
- Start button: the GNOME extension (`gnome-extension/extension.js`) draws the taskbar buttons. Its schema gains `start-button`, a path where empty means the bundled icon. The extension rebuilds its buttons when the key changes, and a missing file falls back to `start.svg`. `app.py` writes the key through the installed extension's compiled schema (`EXTENSION_SCHEMAS`), only on GNOME and only when that schema has the key. It does this at startup and whenever the choice changes. Bundled images are in `companion/start-buttons/`. **Your image…** opens a native picker, rejects non-images and files over 8 MB, and saves a 64 px PNG. `zorin11://start-button/<name>` serves only the four known previews.
- Full-screen margin fix for phase 5: the extension's `_placeCompanion` keeps companion windows at least 12 px inside the work area. A full-height Start would therefore have hung 12 px under the taskbar. Full screen now opens 24 px shorter, at `y + 12`, which matches the extension's placement. The Xvfb test has no extension, so it could not show this; the cause was found by reading `_placeCompanion`.
- Tests:
  - `test_start_appearance.py` (4): key mapping for each button, custom conversion and rejection with the old picture kept, Xfce and old-schema no-ops, and the preview resource refusing unknown names.
  - `test_start_appearance_live.py`: defaults; that Settings pages aren't restyled; 40% transparency (tint 0.6, transparent base); square corners on Windows 11; rounded overriding Windows 10's square corners; back to the style defaults; the radio choices, the custom picker title and the stored picture.
  - New `tests/start_button_live.py`: a private headless GNOME Shell 46 with the real extension and the Zorin taskbar. The companion's real `apply_start_button` switches the button between the bundled, Windows 10, orb and custom (64 px PNG) images live, and the screenshot shows the orb on the taskbar. Clearing the key, and pointing it at a missing file, both return the default. There are no JS errors.
  - `tests/taskbar_live.py` (extension disable/enable, progress, desktop strip) and every Start, preferences, unified-search, model and native suite still pass.
- Deployment: the installed companion and extension files matched the previous branch before replacement, and there were no Fences changes; the Fences session was notified first. Backups of the companion files, `extension.js`, the schema XML and `gschemas.compiled` are in `Windows 11 Desktop Backups/start-menu-appearance-20261022-111544`. The schemas were recompiled, and the installed key reads `''`, so the user's button is unchanged. The verified snapshot is `2026-10-22_11-16-04_ceade7c9`. All seven Start live tests passed against a copy of the installed runtime, and OneDrive reported `up_to_date`. The running GNOME Shell keeps the previous `extension.js` until the next sign-in. No sign-out, suspend or display changes were made.

Reproduce from `./`: `/usr/bin/python3 -m unittest companion/test_start_appearance.py`, `/usr/bin/python3 companion/test_start_appearance_live.py`, `/usr/bin/python3 tests/start_button_live.py`.

## Start menu styles: App style with tabs, Launcher and Full screen - 2026-10-22

- Phase 5 of the Start11-style layouts, built on the Windows 11 options phase. Stardock describes its v2 designs as follows. **Launcher** draws on mobile launchers: a prominent account icon, a modern search interface and a large application canvas. **App style** opens the All apps list by default beside a medium-sized application canvas, and Stardock lists tabs among the layout features. Start11 also offers a **full-screen** menu. The three are built from those descriptions; Stardock's binaries and artwork are not used.
- `start_preferences.py` adds `tabbed`, `launcher` and `fullscreen`. In `app.py`, Start opens at 800×680 (tabbed) or 640×760 (launcher). Full screen takes the full work area at the work area's origin, so the taskbar stays visible.
- `src/main.jsx`: the paged Pinned/tab section and the Recommended section are now shared helpers (`pinnedSection`, `recommendedSection`). So are the A–Z list helpers from Windows 10 (`letterOf`, `w10Row`, `letteredList`), the search input, and the account/Settings/Power buttons. The Windows 11 and Windows 10 output is unchanged. Tab context-menu entries now appear in all three tab-capable styles. The new layouts' styles are in `src/start-more.css`. Menus open under the top bars in Launcher and Full screen. The tabbed and full-screen canvases hide sideways overflow; the first build showed a stray horizontal scrollbar.
- `test_start_more_layouts_live.py` covers:
  - the three new style options
  - App style with tabs: the A–Z list, the tabs, adding to a tab from the list's context menu, no All apps button or Desktop groups button, ArrowDown from search, the power menu, and the search hand-off
  - Launcher: the chips (Pinned, All apps, Games, Productivity, Utilities) and the canvas for each, launching, the large account picture, and the account and power menus
  - Full screen: the list, the remembered tab and switching back to Pinned, Recommended, square corners, and both menus
  - every menu stays on screen, and no session command is sent

  The Windows 10 test now expects seven style options. The Windows 11 options, Modern, Windows 10, Windows 7, Start search, preferences, unified-search, model and native suites pass.
- Deployment: the installed files matched the Windows 11 options branch before replacement. Backups are in `Windows 11 Desktop Backups/start-menu-more-layouts-20261022-105040`, and the verified snapshot is `2026-10-22_10-50-59_30c3c9c2`. The user had hidden their desktop groups (`groups_visible` false), and they stayed hidden after the companion restarted. All six Start live tests passed against a copy of the installed runtime. OneDrive reported `up_to_date`. The style is still unset (Windows 11), so the user's Start is unchanged. No sign-out, suspend or display changes were made.

Reproduce from `./companion/`: `/usr/bin/python3 test_start_more_layouts_live.py --output /tmp/start-more-shots`.

## Start menu styles: Windows 11 enhancements - 2026-10-22

- Phase 4 of the Start11-style work, built on the Modern phase. `start_preferences.py` adds `layout` (`default` / `more-pins` / `more-recommendations`, giving rows per page and recommendation counts), `columns` (6/7/8), `showRecommended` and `tabs`. Tabs allow up to 8, each with a name of up to 40 characters and up to 200 unique app ids; the id `pinned` is reserved. Each value falls back to its default on its own when the stored value is invalid. `snapshot()` now deep-copies, so callers can't change the nested tab lists. `app.py` sends `startOptions` (tabs list only installed apps) and adds a `start-tab` Start action (create/rename/delete/add/remove/move); `add` accepts only installed app ids. Changing layout, columns or Recommended in Settings refreshes Start at once.
- `src/main.jsx`: Pinned and named tabs share one paged grid. Pinned keeps drag, folders and reorder. Tab tiles open the shared context menu, which adds Add to / Move to first in / Remove from entries. Escape while naming a tab cancels the name through the existing dismiss chain, and a flag stops the cancelled name from being saved when the field loses focus. The Settings rows appear only when the Windows 11 style is selected.
- The Start search live test clicked the first switch on the Settings page, which is now **Show Recommended**. It now targets **Show recently opened documents** by label.
- `test_start_windows11_options_live.py` (20 pinned apps, 10 recent) covers:
  - the default 3×6 page with two page dots, the page-2 click and PageUp, and 6 recommendations
  - 8 columns with More pins (one page, 2 recommendations), and More recommendations (12 pins, 8 recommendations)
  - Recommended off (section gone, 20 pins on one page)
  - Escape cancelling a tab name without saving it or closing Start
  - creating Work, adding two apps from the context menu, the tab's order, no repeated "Add to" entry, Move to first, Remove, and Rename to Office through the … button, all checked against the file on disk
  - Delete returning to Pinned
  - the options hiding for the Windows 10 style

  `test_start_preferences.py` adds layout/columns/Recommended and tab life-cycle tests (10 tests). Every other Start suite passes.
- Deployment: the installed files matched the Modern branch before replacement. Backups are in `Windows 11 Desktop Backups/start-menu-win11-options-20261022-104505`, and the verified snapshot is `2026-10-22_10-45-22_c15bfcea`. The companion restarted, and both desktop groups returned. All five Start live tests passed against a copy of the installed runtime. OneDrive reported `up_to_date`. The user has 13 pins, so the default 3×6 page shows all of them and their Start looks the same as before. The live Start menu was not opened by automation. No sign-out, suspend or display changes were made.

Reproduce from `./companion/`: `/usr/bin/python3 test_start_windows11_options_live.py --output /tmp/start-w11-shots`.

## Start menu styles: Modern layout - 2026-10-22

- Phase 3 of the Start11-style layouts, built on the Windows 10 phase. Start11 has no single page that describes its Modern style. Stardock's documentation and reviews describe it as the two-column Windows 7 structure (apps on the left; places and Windows features on the right) with square Windows 10 edges, a translucent background and no live tiles. That is what this phase builds. `modern` joins the styles, and Start opens at 520×640.
- `src/main.jsx` renders Modern through the Windows 7 code path with a `modern` flag. Pinned/All apps tabs replace the All Programs button, and All apps is a flat alphabetical list instead of category folders. The search placeholder is the Windows 11 wording, and Shut down gets a power icon. `src/start-modern.css` restyles the classic classes inside `.start-modern`, so the Windows 7 look is unchanged.
- `test_start_modern_live.py` checks:
  - the style is saved and Start closes
  - Pinned is selected first, there is no All Programs button, and the list order is right
  - the panel has square corners and the programs pane is dark (computed styles)
  - the flat All apps list, launching from it, and Shift+F10 Pin to Start with no tile sizes
  - the Pinned tab returns, and place routing works
  - the power menu and Escape, and Shut down sends exactly one recorded `shutdown` action
  - ArrowUp from search, and the search hand-off (tabs are hidden while searching)
  - switching to Windows 7 still shows its All Programs button

  The Windows 10 test now expects four style options. The Windows 7, Windows 10, Start search, preferences, unified-search, model and native suites pass.
- Deployment: the installed files matched the Windows 10 branch before replacement. Backups are in `Windows 11 Desktop Backups/start-menu-modern-20261022-103624`, and the verified snapshot is `2026-10-22_10-36-41_2bf95a79`. The companion restarted, and both desktop groups returned. All four Start live tests passed against a copy of the installed runtime. OneDrive reported `up_to_date` with nothing pending. The saved style is still unset (Windows 11). The live Start menu was not opened by automation. No sign-out, suspend or display changes were made.

Reproduce from `./companion/`: `/usr/bin/python3 test_start_modern_live.py --output /tmp/start-modern-shots`.

## Start menu styles: Windows 10 layout - 2026-10-22

- Phase 2 of the Start11-style layouts, built on the Windows 7 phase. `start_preferences.py` adds `windows10` to the styles and a `tiles` map (app id → `small`/`wide`/`large`). Medium is the default and is not stored. The map is capped at 512 entries, and invalid stored values are dropped on load. A new Start action, `start-tile-size`, saves a size and refreshes Start. Start opens at 780×680 in this style.
- `src/main.jsx` + `src/start-windows10.css`: the layout described in the README. Tiles reuse the shared tile button, so dragging, folder creation, the context menu and app actions behave as in Windows 11. The resize choices are a button group in the shared context menu that appears only for pinned items in this style. The first build scrolled the whole Start panel when you jumped to a letter (`scrollIntoView`). It now scrolls only the app list, and the test asserts this.
- `test_start_windows10_live.py` (Xvfb, real WebKit and `Hub.dispatch`) covers:
  - the three style options and the switch closing Start
  - Most used order, and A–Z/# headers
  - the letter grid, with only populated letters enabled, and focus without scrolling the panel
  - resizing to Wide by mouse and to Small with Shift+F10, persisted to disk, with the Small label hidden
  - no resize choices for unpinned apps
  - rail expansion and its labels, and Documents routing
  - the power menu (Sleep, Shut down, Restart), with the rail collapsing when it opens; the account menu
  - ArrowDown/End from search, the search hand-off, and switching back to Windows 11

  The Windows 7, Start search, preferences, unified-search, model and native suites still pass.
- Deployment: the installed files matched the Windows 7 branch before replacement. Backups and a restore record are in `Windows 11 Desktop Backups/start-menu-windows10-20261022-103026`, and the verified snapshot is `2026-10-22_10-30-44_e9828aba`. The companion restarted, and both desktop groups returned. All three Start live tests passed against a copy of the installed runtime. OneDrive reported `up_to_date` with nothing pending. The saved style was still unset (Windows 11), so the user's Start is unchanged. The live Start menu was not opened by automation. No sign-out, suspend or display changes were made.

Reproduce from `./companion/`: `/usr/bin/python3 -m unittest -v test_start_preferences.py`, then `/usr/bin/python3 test_start_windows10_live.py --output /tmp/start-w10-shots`.

## Start menu styles: Windows 7 layout - 2026-10-22

- Phase 1 of the Start11-style layouts. `start_preferences.py` stores a `style` (`windows11` or `windows7`) next to the search folders. Files written before this change, or with an unknown value, load as `windows11`, and **Restore default search folders** leaves the style alone. Start's payload carries `startStyle` plus `startPlaces` (home and the XDG Documents/Pictures/Music/Videos/Download folders that exist). `open-path` accepts those folders. A new `open-computer` action opens This PC. `show_start` sizes the window at 456×620 for Windows 7 and 832×864 for Windows 11.
- `src/main.jsx` renders the Windows 7 layout from the same data, context menu, Start folder dialogs and session menu as Windows 11. Only the layout differs. Its styles are in `src/start-classic.css`.
- The rebuilt `dist/main.js` and `main.css` were checked first: rebuilding the unchanged PR #26 source reproduced the committed bundle byte for byte, so the bundle diff contains only this change.
- `test_start_classic_live.py` (Xvfb, private D-Bus, real WebKit and the real `Hub.dispatch`/`open_path`) picks Windows 7 in Settings and confirms the value persisted and Start closed. It also checks the pinned-then-frequent list without repeats, the category folders with nested launch, the Back button, the right-click Unpin item and the place routing (Documents, home, Computer). It covers the power menu's five items and Escape, and confirms that Shut down sends exactly one `shutdown` action. The test only records that action and never dispatches it. Finally, it checks ArrowUp/Home from search, search hand-off with All Programs hidden, and switching back to Windows 11. `test_start_preferences.py` covers persistence, migration and rejected values. `test_start_search_live.py`, `test_unified_search.py`, `test_model.py` and `test_native.py` still pass, which covers the Windows 11 layout after the shared overlays were factored out.
- Deployment: the installed `app.py`, `start_preferences.py` and `dist/main.{js,css}` matched the PR #26 head before replacement. Backups and a restore record are in `Windows 11 Desktop Backups/start-menu-styles-20261022-102436`. Only two desktop-group panels were open, and they returned after the companion restarted. Both live tests passed again against a copy of the installed runtime. OneDrive reported `up_to_date` with zero pending/uploading/downloading items, and the verified full snapshot is `2026-10-22_10-25-37_afd5c298`. The saved style is still `windows11`, so the user's Start is unchanged until they choose Windows 7. The live Start menu was not opened by automation, in line with the shell-crash caution. No sign-out, suspend or display changes were made.

Reproduce from `./companion/`: `/usr/bin/python3 -m unittest -v test_start_preferences.py`, then `/usr/bin/python3 test_start_classic_live.py --output /tmp/start-classic-shots`.

## GNOME desktop icons fail-safe and restore-test isolation - 2026-10-21

- Defect: the live Wayland desktop had no icons. GNOME Shell had logged `Error while trying to launch DING process` about 24,600 times since sign-in. On 2026-10-20 at 14:39, `tests/test_event_install.py` called the real `gnome_install.restore()`. That ran `desktop_menu_install.cleanup()` and the SnippingTool shortcut restore against the real home folder. It removed the desktop-menu overlay's Zorin links and compiled schema, plus both SnippingTool shortcuts. At the next sign-in the extension hooked Zorin's launcher anyway, because it checked only `app/desktopManager.js`. It then relaunched a missing `ding.js` every second.
- The extension now hooks the launcher only when `ding.js`, the adapter, the `zorinOriginal` link and `gschemas.compiled` are all present. It checks again before every relaunch and otherwise launches Zorin's own desktop. The install test now patches the three real-home restore helpers and asserts their calls. Under `strace` it opened, renamed or removed nothing in the real extension or SnippingTool paths.
- The headless GNOME Shell test reproduced the defect on the unpatched extension: the relaunch timed out with the same journal error. With the fix it covers three new cases. Links removed while loaded fall back to Zorin's desktop, which stays up. Re-enabling with an incomplete overlay leaves the running desktop untouched and unhooked. Reinstalled links and schema restore the adapter and rendering, with no DING launch errors. The existing hide/show steps also failed intermittently on unmodified `master` (2 of 5 runs). The test acted while Zorin's first desktop process was relaunching after a D-Bus `NoReply`, and it read stale render state. It now waits until one desktop process has drawn and stayed up for 1.5 s. After that change, three consecutive runs passed every step, and the original extension still failed at the fallback step with six launch errors.
- Live repair without signing out: backed up the installed `extension.js` and a recovery record to the OneDrive backup folder. Then recompiled the schema, recreated the links with the installer's `prepare()`, and wrote only `extension.js` through the journaled `write_files`. Zorin's desktop relaunched from the repaired overlay at 09:03:57, with one launch and no errors afterwards. Both SnippingTool shortcuts were restored with the installer's functions after a conflict scan. The live Shell still runs the previous `extension.js` until the next sign-in. The new guard was exercised only in the isolated Shell.
- The companion was not restarted. Explorer/OneDrive backend and frontend hashes were unchanged. OneDrive reported `up_to_date` with zero pending/uploading/downloading items and no issues before and after, and its mounted root listed 201 entries. Win+Shift+S/R were restored in settings but not pressed physically. No sign-out, suspend, Wi-Fi recovery or display changes were performed.

Reproduce from `./`: `/usr/bin/python3 -m unittest -v tests/test_event_install.py tests/test_desktop_menu.py`, then `/usr/bin/python3 tests/gnome_desktop_menu_live.py`. The live test starts a private headless GNOME Shell with a copied Zorin Desktop Icons extension and never touches the signed-in session.

## Wayland Alt+Tab preview lifecycle - 2026-10-21

- Reproduced capture races in the older Alt+Tab loop: queued work could spawn after the chooser closed, completed captures could repopulate a minimized/closed/scrolled-out window's preview, and viewport boundaries included fully hidden cards. Alt+Tab now rechecks visibility and native window lifetime before accepting results, skips obsolete queued work and preserves the single in-flight limit across close/reopen.
- Reuses the bounded Task View PNG decoder (1 MiB, 480×280), refreshes cache recency within the 36-image limit and recovers if the worker pool is unavailable. The capture timeout is three seconds, allowing the native bridge's 2.5-second timeout to finish. Already-running captures may complete after closing, but their data is ignored. No preview images are persisted.
- Eighteen targeted tests passed: seven new Alt+Tab lifecycle tests, four modifier tests and seven shared preview/decoder tests. Coverage includes visibility boundaries, minimized/closed clients, group-member deduplication, delayed results, queued jobs, rapid reopen, malformed/oversized data, cache limits and failed submission.
- A live GTK fixture with three disposable native Wayland clients passed forward/reverse navigation, release-to-activate of the selected native window, Escape preserving the current app, timer cleanup, changing window/group previews, minimize/cache/resume, closed-window/incomplete-group removal and delayed capture across close/reopen. It passed against source and installed runtime. The fixture controls modifier state within its own process and emits GTK key events; this does not claim another physical global-shortcut test. It restores prior focus and never captures user windows or changes workspaces.
- Deployed only `switcher.py` after a concurrent-change check and OneDrive rollback copy; no user Explorer/Settings windows were open during the companion restart. Installed Explorer listed the mounted OneDrive root successfully; sync reported `up_to_date`, zero pending transfers and no issues. Explorer/OneDrive backend and frontend hashes remained unchanged. A fresh verified full desktop snapshot was created afterward.
- No sign-out, sleep, Wi-Fi recovery or monitor changes were performed. Those hardware/session tests remain deferred. The shared Xfce path retains its existing implementation, but this pass does not claim new physical Xfce validation.

Reproduce from `companion/`: `/usr/bin/python3 -m unittest -v test_switcher_previews.py test_switcher_keys.py test_card_previews.py`, then `GDK_BACKEND=x11 /usr/bin/python3 test_switcher_wayland_live.py`. The live fixture requires GNOME Wayland; `ZORIN11_TEST_RUNTIME` selects an installed companion directory.

## Task View and Snap Layouts keyboard polish - 2026-10-21

- The parent GTK window now gives Task View first refusal of key events. Escape cancels a desktop-name draft before focus-out can save it, dismisses a context menu, or clears search before closing the panel. Ctrl+F focuses/selects the query; Enter still saves a desktop name. Search has an explicit accessibility name, and tooltips explain search/rename shortcuts.
- Snap Layouts starts on an enabled footer button, keys 1–6 skip disabled zones, and leaving a zone with the keyboard removes its target outline. An unavailable layout does not move focus.
- Five new keyboard tests and the twelve existing preview/caption-target tests passed. The live Task View fixture exercised real GTK key dispatch, cancellation without a rename, Enter saving once, Ctrl+F selection and staged Escape dismissal, plus live preview/filter/minimize/rebuild behavior. The native GTK/WebKit caption fixture verified enabled footer focus, number-key navigation, outline cleanup, correct-window snapping and restoration. Both fixtures passed against source and installed runtime in the running Wayland session. Workspace names and captured windows in these fixtures are disposable; user desktop names were not changed.
- Backed up and replaced only `multitasking.py` and `taskview.py`, then restarted the companion after confirming no user Explorer/Settings windows were open. Explorer/OneDrive backend and frontend hashes remained unchanged. The installed Explorer backend listed the mounted OneDrive root successfully, and the sync service reported no issues. Created a fresh verified full desktop snapshot in the configured OneDrive backup destination after deployment.
- Full screen-reader validation is still pending. No sign-out, suspend, Wi-Fi recovery or monitor rearrangement was performed; those hardware/session checks remain deferred.

Reproduce from `companion/`: `/usr/bin/python3 -m unittest -v test_multitasking_keys.py test_card_previews.py test_snap_targets.py`, then `GDK_BACKEND=x11 /usr/bin/python3 test_card_previews_live.py` and `GDK_BACKEND=x11 /usr/bin/python3 test_snap_caption_live.py` sequentially. The live tests require GNOME Wayland and briefly open disposable windows; set `ZORIN11_TEST_RUNTIME` to validate an installed companion directory.

## Task View and Snap Assist live previews - 2026-10-21

- Replaced the one-time batch of up to 36 capture jobs with a shared scheduler for visible cards. It checks every 300 ms, keeps at most one capture queued/running across panel rebuilds, skips filtered/scrolled-out/unmapped/minimized/closed windows, and discards obsolete results. The 36-image memory cache retains minimized previews; windows beyond the former first-36 limit can acquire previews when scrolled into view.
- Closing the panel removes its timer and prevents new captures/cache updates. An already-running capture can finish within its three-second timeout; a queued obsolete job exits without spawning a subprocess. PNG input is limited to 1 MiB and 480×280 before decoding. No screenshots are persisted to disk.
- Seven scheduler/decoder unit tests passed, covering visibility boundaries, minimized/closed windows, a visible window beyond index 36, round-robin refresh, one in-flight job, rebuild/close races, failure/retry, cache bounds and malformed/oversized images. The five existing caption-target tests also passed.
- The live fixture used two disposable native Wayland color windows and the real Task View/Snap Assist GTK UI. It verified changing pixels in both cards and the workspace thumbnail without rebuilding, filter/pause/resume, cached minimized previews, rebuild during capture, close-time scheduling/cache shutdown, and live Snap Assist refresh. It passed against both source and installed runtime. Fixture panels stay open across unrelated desktop focus changes; production focus-loss dismissal is unchanged.
- GNOME can stop frame callbacks for fully occluded clients. The fixture leaves part of each client exposed so it continues drawing; previews show the most recent compositor frame, not a guaranteed video frame rate for covered/minimized applications. Only visible cards are sampled; other desktop thumbnails use existing cache/icons until their cards become visible.
- Backed up the installed multitasking module to the configured OneDrive destination, added the preview helper and restarted only the desktop companion. No user Explorer/Settings windows were open during deployment. The installed Task View opened with search/window cards and ran refresh without preview errors. Explorer/OneDrive backend and frontend hashes were unchanged. OneDrive remained `up_to_date` with zero pending transfers and no issues.
- No changes to Shell extensions, graphics drivers, display arrangement or OneDrive integration. Sign-out, sleep, Wi-Fi recovery and two-monitor resume testing remain deferred. Xfce uses the shared implementation but this pass does not claim a new physical Xfce validation.

Reproduce from `companion/`: `/usr/bin/python3 -m unittest -v test_card_previews.py test_snap_targets.py` and `GDK_BACKEND=x11 /usr/bin/python3 test_card_previews_live.py`. The live test requires GNOME Wayland, briefly opens disposable windows, and restores prior focus. Set `ZORIN11_TEST_RUNTIME` to an installed companion directory to validate its modules.

## Wayland caption Snap Layouts - 2026-10-21

- Caption requests now resolve the originating companion window through the native GNOME bridge rather than passing an XID as a Mutter ID or falling back to the active application. Same-process/title matching uses frame geometry when titles repeat; hidden, closed and ambiguous matches are ignored. The X11 backend keeps its direct XID route.
- Explorer and Settings share a Maximize control with hover, right-click, Down, Context Menu and Shift+F10 access to Snap Layouts. Enter/click still maximizes or restores. Explicit picker requests cancel the pending hover timer.
- Five unit tests passed for native IDs, process isolation, duplicate titles, ambiguous/closed/unmapped windows, dispatch and hover cancellation. Browser interaction checks passed both caption controls and existing Explorer/Quick Settings behavior, including OneDrive navigation.
- The native GTK/WebKit fixture creates two disposable companion windows with identical titles. Both requested the picker while the other had focus, snapped only the requested window and restored its geometry. Delayed hover, leave cancellation and Escape passed. The same fixture passed using the installed runtime and built frontend through `ZORIN11_TEST_RUNTIME`. Separate native Wayland client checks passed all six layouts, compositor PNG previews and size restoration on the currently connected logical display.
- Four installed runtime files were backed up under the configured OneDrive backup folder and replaced after checking for concurrent edits. The companion restarted with its OneDrive folder and geometry restored; OneDrive/Explorer backend hashes were unchanged. OneDrive reported `up_to_date`, zero pending items and no issues before and after. No cloud test upload or user-file modification was performed.
- A separate attempt to inject keyboard input into the existing desktop Explorer through AT-SPI/XTest did not open the picker, so arbitrary desktop input injection is not claimed. Native WebKit event routing and browser key interactions are covered by the fixture tests. Sign-out, sleep, Wi-Fi recovery and another two-monitor resume test were explicitly deferred. No Shell extension replacement or sign-out is required for this change.

Reproduce from `companion/`: `/usr/bin/python3 -m unittest -v test_snap_targets.py`, `node test_window_chrome_ui.cjs`, `node test_explorer_ui.cjs`, `GDK_BACKEND=x11 /usr/bin/python3 test_snap_caption_live.py`, and `GDK_BACKEND=x11 /usr/bin/python3 test_wayland_live.py`. The latter two require a live GNOME Wayland session and briefly open disposable windows. Set `ZORIN11_TEST_RUNTIME` to an installed companion directory to test that runtime and its frontend.

## Playback EQ presets - 2026-10-20

- Settings and Quick Settings expose eight choices including Off, real processing status, unavailable/error states and six-band gains. Twenty-seven targeted Python tests and the audio, Explorer and Quick Settings browser tests passed.
- A private D-Bus/PipeWire/WirePlumber session with hardware monitors disabled measured all seven presets against expected biquad responses (maximum error 0.001 dB). Existing/new streams, live preset changes, output switching, unchanged hardware volume/default output and Off cleanup passed on silent virtual devices. Run `companion/test_audio_effects_live.py` to reproduce.
- Installed on the running desktop. Balanced created the real DSP graph while preserving the default output, microphone and hardware volume. Off restored playback and removed the virtual sink. Installed Settings shows Audio enhancements with no frontend errors; OneDrive remains mounted and the background thumbnail service continues.
- A legacy wallpaper test was found to touch GNOME despite mocking Xfce. Its test setup now explicitly selects the mocked backend. The live background was restored to the installed Zorin defaults after that test; wallpaper assets were not removed.

# Validation - 2026-10-17

## Persistent thumbnails and background library cache - 2026-10-20

- Added a private disk cache that survives companion restarts, validates file identity and timestamps, and evicts old entries around 2 GiB / 32,768 images. Folder prefetch coalesces requests, reserves capacity for visible images and stops obsolete work. It skips online-only OneDrive items.
- Added a low-priority systemd user service/timer for Pictures and the configured OneDrive library. It walks supported photos recursively, reuses unchanged cache entries, skips symlinks/hidden/dependency directories, and scans again 15 minutes after a completed pass. Online-only reads are opt-in; explicitly enabled on the requested desktop. Source photos, OneDrive configuration and Explorer's OneDrive backend are not modified.
- Passed 24 combined thumbnail/library/preview/Explorer tests and 8 GNOME tests. Coverage includes persistent cache reuse in a fresh instance, invalidation, eviction, unwritable storage, deduplicated foreground/background requests, cancellation, recursive library traversal and cloud download policy. The actual WebKit thumbnail/OneDrive navigation test passed with folder prefetch enabled. systemd verified both generated units.
- Applied the helpers and units locally with recovery records, enabled the timer, and started the full background pass. Verified its 25% CPU quota, nice level 15 and 768 MiB memory limit. A fresh process loaded 80 cached OneDrive photo thumbnails in approximately 4.5 ms without invoking a decoder. The initial library pass remains background work; completion of the full library is not claimed.
- Verified OneDrive remains signed in and its Explorer backend hash is unchanged. A fresh GTK 3 picture chooser enumerated 139 eligible root entries; GTK 4's image-filtered chooser listed 139 entries at the OneDrive root and 150 in Photos and successfully opened a selected photo. The earlier empty chooser could not be reproduced after reopening; no OneDrive filesystem patch was made.
- Real-photo cache, private chooser diagnostics and screenshots remain local. Unsupported/oversized/corrupt images keep their generic icon. Account picture contents were not changed.

Reproduce with `/usr/bin/python3 -m unittest -v test_file_thumbnails.py test_thumbnail_cache.py test_file_preview.py test_explorer.py` and `/usr/bin/python3 test_thumbnails_live.py --onedrive` from `companion/`. Run `thumbnail_cache.py --root /path/to/test/photos` to exercise a library pass independently.

## Explorer image thumbnails - 2026-10-20

- Explorer's grid previously displayed type icons for every image. Added actual raster thumbnails in Large icons and Details, with an 80 px large-icon area, preserved aspect ratio, corrected EXIF orientation and lazy viewport loading. The separate Preview pane retains its existing behavior.
- Six thumbnail tests passed: real subprocess decoding, dimensions/orientation and metadata stripping, supported formats and size limits, stale file versions, missing/corrupt/link/special-file fallback, cancellation/timeouts, cache eviction and requesting-window/current-listing authorization. The combined OneDrive/Explorer, Preview and thumbnail suite passed 19 tests.
- A private Xvfb/D-Bus WebKit test exercised the actual URI handler and decoder against 120 disposable photos. It verified lazy scrolling, large/detail geometry, generic-icon fallback, folder changes, replacement-image invalidation, unchanged source bytes and no frontend errors. The same native test passed against the combined OneDrive frontend with its sidebar/navigation enabled. Existing Explorer/Quick Settings browser checks also passed, including OneDrive navigation; a React update wait removes a race from the drive-order assertion.
- The original shared OneDrive source rebuilt to exactly the installed JavaScript/CSS before changes. The scoped thumbnail additions were applied on top of it, preserving the OneDrive backend. Deployment updated the Hub resource route, decoder and combined frontend, with a recovery backup. The desktop companion was reloaded after confirming no transfer/dialog was active, and Photos/Settings were reopened. The OneDrive sync process remained running.
- Actual downloaded OneDrive photos produced thumbnails locally. Details-view thumbnails in Photos on the Dell were visually checked after deployment; the native fixture test covers the large-icon grid. Installed diagnostics reported no broken images or frontend errors. Real photos, private diagnostic output, screenshots and backups remain outside Git.
- Frontend requests are limited to four and the dedicated pool to two decoders, with a bounded pending queue and 16 MiB/256-entry memory cache. Each decoder is limited to 32 MiB input, 64 megapixels, three seconds, two CPU seconds and 512 MiB address space. Only current listed files in the requesting Explorer window are served. Unsupported or unavailable files retain type icons; no remote download or sync operation is requested.
- Physical fractional scaling/Wayland, cloud-only placeholders and video/HEIC/PDF/Office thumbnails are not claimed. The OneDrive check covers its existing navigation and running service; it did not create or upload a cloud test file.

Reproduce with `/usr/bin/python3 -m unittest -v test_file_thumbnails.py test_file_preview.py test_explorer.py` and `/usr/bin/python3 test_thumbnails_live.py --onedrive` from `companion/`. The native test requires Xvfb and `dbus-run-session`; `ZORIN11_TEST_OUTPUT` optionally saves a fixture-only screenshot.

## Original Xfce validation - 2026-10-17
## GNOME Device Manager - 2026-10-20

- Standalone GTK3 hardware tree and launcher; shared Explorer/OneDrive sources and bundle are untouched. PCI names use optional bounded `lspci`; identities, classes and bound drivers come from sysfs. USB interfaces are deduplicated under physical devices, partitions/virtual disks are excluded, and equal names retain separate identities. Input/disk driver ancestors are identified explicitly.
- Seven inventory tests passed: driver/class/identity handling, USB deduplication, disk capacity/exclusions, missing/malformed data and unplug races, multi-term search, optional-tool failure, parent drivers and read-only behavior. Seventeen package tests passed.
- Native GTK/private-D-Bus/Xvfb tests passed expandable/collapsible groups, filtered expansion, actionable Properties and keyboard context menu, copying details to the isolated clipboard, refresh selection retention, unplug cleanup, unavailable/retry and closing safely. The screenshot was inspected.
- Installed only two new helpers and the desktop launcher through the recovery manifest. Existing recovery entries retained their contents. The real Start-searchable desktop entry launched a single instance. Real inventory showed 75 entries, both GPUs with i915/nvidia, both NVMe disks, Bluetooth and webcam drivers. Native icons, multi-term NVIDIA search, Properties and selection retention after Refresh passed.
- Live window and Properties screenshots were checked during the laptop 125% / external 100% X11 configuration. GTK renders at global scale 2 and XRandR requests per-output downsampling. This checks the new utility, not the final physical output: subsequent user verification confirmed the Dell is enlarged and cropped at its right/bottom edges. The laptop at 125% looks correct. With modesetting as source and NVIDIA-G0 as output sink, the Dell uses a 5120×2880 source for its native 2560×1440 mode. The captured desktop image is complete, but the physical output is cropped. This mixed-scale X11 configuration is a failed hardware validation, not a supported result. Wayland is installed; its real dual-monitor validation still requires a session change.
- At the user's request, both physical outputs were restored to 100% and persisted through Mutter: laptop primary at 2560×1600/165 Hz, Dell to the right at 2560×1440/59.95 Hz. Saved monitors.xml and subsequent DisplayConfig/XRandR readback agree; both transforms are identity and global UI scale is 1. No sign-out or driver change was performed.
- This is an on-demand inventory, not a hardware health test or driver-management tool. F5/Refresh is required after hotplug. No firmware, device enablement, drivers, mounts, partitions or user clipboard data were changed by the live test.

## GNOME Event Viewer - 2026-10-20

- Added a standalone GTK3 Event Viewer and desktop entry. Its dark sidebar, event list, severity icons and selectable details were visually checked on an isolated display and the installed Zorin GNOME/X11 desktop. The new modules do not import the shared Hub or Explorer frontend.
- Six backend tests passed: allowlisted journal arguments, kernel queries across boot/time ranges, metadata and literal message handling, malformed/binary/missing fields, record limits, real subprocess output/failure, byte limits, timeouts and cancellation. The 19 package tests passed, including fresh launcher/helper installation, repeated upgrade, original-file recovery and preservation of later user edits.
- The native GTK integration test uses a private Xvfb display/D-Bus session, temporary config/cache/runtime directories and a real fixture `journalctl` subprocess. It passed scope/time/severity controls, multi-term search, selection/details, Copy event on the private clipboard, refresh selection retention, stale-query cancellation, error/retry/empty states, the actual five-second auto-refresh timer, keyboard controls and close-time cancellation.
- Installed only the two new helpers and launcher through the recovery manifest. All 30 pre-existing records remained intact. The real desktop entry passed validation, appeared in the GNOME app catalog and activated the existing Event Viewer instance without duplicating its window.
- Live journal checks returned 250 events each for Application, System and Kernel without access warnings; the current-boot kernel error filter returned three events. The installed window passed selection/details, search, severity/time changes and refresh against real journal data. Test windows were closed and prior focus restored. Private journal data and screenshots remain outside Git; real event text was not copied to the user's clipboard.
- The shared checkout and installed Explorer/Hub/frontend files retained their original hashes. No shared frontend rebuild, Hub restart or full installation was performed. Mutter still reported laptop and Dell at 100% scale.
- Permission failures are covered by a fixture; actual restricted-account and native Wayland testing remain pending. The host accessibility bus was unavailable, so screen-reader validation is not claimed. Application logs are limited to messages in the user's journal; previous-boot history depends on retention. Queries load at most 250 events/4 MiB, time out after four seconds and truncate individual fields at 16,000 characters.

Reproduce the feature checks with `/usr/bin/python3 -m unittest -v test_event_logs.py` and `/usr/bin/python3 test_event_viewer_live.py` from `companion/`, plus `/usr/bin/python3 -m unittest discover -s tests -v` from `./`. The native test requires Xvfb and `dbus-run-session`; `ZORIN11_TEST_OUTPUT` optionally saves a fixture-only screenshot.

## Original Xfce validation - 2026-10-17

Validated on Zorin OS 18.1 Lite, Xfce 4.20, X11, Ubuntu noble, x86-64.

- Six persistence/model tests, five file-operation tests, and six portability tests passed.
- The complete companion was installed in a separate X11 display and D-Bus session with a disposable home directory, panel **4**, and deliberately nonstandard plugin IDs. It correctly found and styled the panel, installed the full-size status tray and terminal integration, upgraded without duplicating plugins, and restored **every managed file and Xfconf value** exactly. The original backup survived the upgrade.
- The laptop battery preservation branch is covered by the panel-layout tests. Physical laptop hardware has not yet been tested.
- A clean per-user installation of the downloaded tools and Cascadia fonts passed in a disposable home directory. PowerShell 7.6.7 executed on Linux; WezTerm reported its pinned version, parsed the configuration, and loaded Cascadia Mono. The real Xfce preferred-terminal helper launched a disposable command and preserved arguments containing spaces and a semicolon.
- The Compiz wobbly plugin loaded in a separate Xephyr display. Its independent watchdog restored Xfwm after the unconfirmed preview while retaining the application window. The user subsequently enabled the effect on the main desktop. Zorin's inherited `GTK_CSD=1` initially broke the decorator's backing pixmaps; setting `GTK_CSD=0` only for Compiz and its decorator fixed this. Regular applications retain their original client-side decoration setting.
- The live tray rendered the Microsoft Fluent network/speaker pair at 48×20 px. Clicking it opened the working Quick Settings surface. GTK CSS parsed successfully.
- The existing Start/Explorer/Quick Settings interface reported no broken images or JavaScript errors. Earlier live WebKit checks covered file creation, rename, clipboard copy/paste, Start alignment, and Explorer maximize/restore.

## Caption and Fluent polish pass

- The original Metacity caption theme loaded through the installed `libmetacity` parser. Its native Compiz frame renders with extents `1,1,32,1`; the Xfwm counterpart and GTK3 caption CSS were also visually checked. The nested Xephyr software renderer emitted texture warnings, so the main NVIDIA desktop was used to verify the final Compiz appearance.
- Explorer/Quick Settings browser interaction checks passed with the new Fluent glyphs. The live WebKit Explorer loaded all drive icons at 48 px, kept capacity bars clear of their icons, and maximized/restored correctly under Compiz.
- Start was centered exactly over its button (0 px center difference), with a 12 px taskbar gap. Quick Settings retained 12 px right and taskbar margins.
- A second isolated install/upgrade/restore run included the new caption assets and settings. Every managed file and Xfconf value returned to its original state; the first recovery record survived the upgrade. Network-applet process restart was stubbed in this session test to avoid touching the real desktop's agent.
- The live recovery record matched all 208 managed files and 53 Xfconf settings. The confirmed wobble setting remained enabled. Six portability tests and five file-operation tests also passed.

The session test uses the installed operating system and packages with a clean test home; it is not a test of a freshly installed Zorin ISO. A real laptop check is still needed for its GPU, display scaling, battery, and suspend/resume behavior. Compiz stays optional because graphics-driver behavior can differ between machines.

## Settings and daily backgrounds - 2026-10-17

- Native GTK/WebKit Settings window: all 12 category routes, direct Background launch, single-instance reuse, maximize/restore, 800×540 minimum size and wallpaper/avatar resources passed with no JavaScript errors.
- A System sounds toggle was applied through the WebKit bridge, read back from live Xfconf, then restored to its exact previous value/type.
- Backend tests reject invalid types, commands and stale sound-device IDs. Wallpaper tests cover URL allowlisting, feed parsing without tracking requests, offline retry throttling, current-image preservation, interrupted-apply recovery, and compare-safe restore after manual changes.
- Bing UHD also downloaded successfully at 3840×2160 into a disposable cache without changing the selected background.
- Installed app verification passed: active monitor wallpaper properties match the saved Spotlight image; Start pin and Win+I open Settings; Background resources load without JavaScript errors; login startup retains daily rotation.
- Windows 11 Spotlight v4 returned a real 3840×2160 landscape image and it was applied on the desktop. Daily mode was explicitly enabled by the user.
- Fresh install, repeat upgrade and restore passed in a separate Xephyr/private D-Bus session. Every managed file/setting restored exactly; original recovery records survived upgrade.
- Lock-screen sharing was verified against Xfce Screensaver's use of Xfce desktop backdrop properties. The user's session was not locked for a screenshot. LightDM login appearance was not modified.

## Notification/calendar flyout and expanded Quick Settings - 2026-10-17

- 29 backend/model/file tests passed, including notification text sanitization, selected-ID deletion, unavailable-service handling, bounded display history, backlight validation and stream routing that preserves other outputs.
- Browser tests passed for mute/volume/brightness messages, output selection, accessibility toggles, tile persistence requests, clear-history confirmation, calendar month navigation and keyboard focus. Existing Explorer UI tests also passed.
- Native WebKit + real Xfce Notifyd round trip passed inside a separate Xephyr display/private D-Bus/config/cache session: ingest a synthetic notification, mark it read, delete it, render the calendar, open audio outputs and save a tile edit. The live user's history and hardware settings were not changed by this test.
- Native notification toast and both flyouts were rendered and visually inspected. Fresh install, repeat upgrade and restore passed with exact recovery of all managed files/settings, including the clock command and replacement notification-bell plugin.
- This desktop has no `/sys/class/backlight` device or laptop battery. Brightness conversion and device/session validation use isolated tests; physical laptop backlight and battery testing remain pending.
- Installed session verified: taskbar clock toggles the new flyout, Win+N opens it, Quick Settings sits at the intended usable-area margin, icons/resources load, and no JavaScript errors were reported. Notification bell rendering was visually checked with the existing network/audio tray.


## Snap layouts, window switching and taskbar state - 2026-10-17

- The new native window test uses a fresh Xephyr/X11 display, private D-Bus/config/data directories and disposable app windows for each manager. Xfwm and Compiz passed all six layouts, frame-aware placement, geometry/maximized restoration, real XComposite preview capture, Snap Assist/group creation, Task View filtering/activation, minimized-window restore and closed-window rejection. Compiz's nested software renderer still logs decorator texture warnings; final appearance was checked on the live NVIDIA desktop.
- Compiz's ability to unredirect unobscured screen-sized windows requires previews to wait until the chooser maps. Captures traverse reparenting frames, validate image format/size, run in disposable helper processes, and fall back to an app icon when unavailable.
- Installed Win+Z and Win+Tab opened the actual native surfaces. Alt+Tab release selected the preceding disposable window. The live desktop retained wobbly windows and daily Spotlight.
- Live taskbar inspection confirmed the larger Start glyph, gray running markers, blue focused underline/background and absent markers for closed pins. Docklike's clipped old edge indicators were replaced with CSS markers inside each button.
- Fresh install, repeat upgrade and full restore passed with exact managed-file/Xfconf recovery, including Task View's allocated plugin ID and the new shortcuts. The original backup survives upgrades.
- 29 backend/model/file tests, six portability tests and Explorer/Quick Settings browser checks passed. A real WebKit maximize-hover event opened the native Snap picker for its own Settings window; Start remained exactly centered with a 12 px taskbar gap.
- A regression check retains a Task View card while its application closes, then forces garbage collection before stopping the WM. The controller keeps XIDs instead of raw WnckWindow wrappers to avoid a libwnck 43 closed-window finalization crash.
- Native geometry remains subject to application/WM constraints. The live Compiz session can impose a 10 px edge inset on some GTK windows even when the requested inset is smaller. Physical multi-monitor/laptop testing and full third-party caption-hover support remain pending.

## Virtual desktop management in Task View - 2026-10-18

- `companion/test_desktops_live.py` passed under both Xfwm and Compiz in separate Xephyr/private D-Bus sessions. It exercises creation, names and local persistence, switching, per-desktop filtering, global search, an actual XTest pointer drag onto a thumbnail, the Shift+F10 Move to menu, New desktop/Close controls, and the shortcut dispatcher.
- Closing a middle desktop moved its windows to the adjacent desktop and shifted later desktops without losing their names or apps. A maximized/minimized window retained both states, and a regular window retained its geometry. Closing an app while Task View remained open and collecting removed desktop/window wrappers did not crash. The final desktop could not be removed.
- Installed-session XTest checks passed for Win+Tab and Win+Ctrl+D/Left/Right/F4. A disposable application moved across newly created desktops, survived their closure, and returned to the original desktop. Temporary desktops/windows were removed afterward; the original desktop count and focus were restored. Final native appearance was inspected on the NVIDIA/Compiz desktop.
- 29 backend/model/file tests and six portability tests passed. A fresh install/upgrade/restore session recovered every managed file and Xfconf value, including all four new shortcuts, and preserved the original recovery record. The React Settings build includes the new desktop shortcuts.
- Compiz keeps its existing process, private effects profile, and wobble plugin while the horizontal desktop count changes. Shared Spotlight rotation remains enabled. Desktop names/preferences stay local; image previews are bounded in-memory snapshots, never persisted or uploaded. Hidden/unmapped windows can show a cached preview or icon rather than a live thumbnail.
- Exact Windows transition animations and physical multi-monitor/laptop validation remain pending. Reordering and individual wallpaper support were added in the following pass. Compiz layouts with multiple rows support preview/switch/move; creation/removal/reordering requires one row. Native tests that use the same free-display allocator must run sequentially.

## Desktop reordering and individual backgrounds - 2026-10-18

- `companion/test_desktop_personalization_live.py` passed under both Xfwm and Compiz with a real Xfdesktop process in isolated Xephyr/private D-Bus sessions. Root-window pixel assertions verified distinct pictures on different desktops and the newest shared picture after a simulated Spotlight update. No production backgrounds or user windows were used in those tests.
- Actual pointer dragging and the Shift+F10 Move right menu reordered names, app memberships and stable wallpaper identities together. The active logical desktop followed its new index. Task View retained focus through the native workspace transition. The native picture picker applied a local JPEG/PNG; returning one desktop to the shared background retained another desktop's custom picture.
- Reordering retained maximized/minimized state. An injected window-manager refusal exercised rollback without changing desktop identities or closing apps. Closing a middle desktop retained the correct remaining identities, and reconstructing the companion preserved order and background assignments.
- 35 backend/model/file tests and six portability tests passed. Recovery cases include interrupted Xfconf writes, exact original wallpaper/mode restoration after multiple shared updates, preserving subsequent manual changes, stale desktop rejection and keeping assigned photos after history eviction. Fresh install, repeated upgrade and full restore recovered every managed file and typed setting and retained the original recovery manifest.
- Existing native Snap/Alt+Tab and desktop-management suites also passed on both WMs. Installed-session accessibility/XTest checks exercised the actual picture picker, Xfdesktop image property, Move left menu and return-to-Spotlight action. Temporary desktops and the test picture were removed afterward; original desktop identities/names, user apps, Compiz and daily Spotlight were preserved. An active screen saver initially intercepted test input; normal deactivation allowed the live checks to pass.
- Desktop pictures are copied into the local cache and excluded from Git. Existing shared Spotlight/Bing daily rotation continues; custom pictures override it per desktop. A desktop's picture spans connected monitors. Smooth transitions are covered below; exact Windows easing and physical laptop/multi-monitor validation remain pending.

## Smooth desktop switching - 2026-10-18

- Native `test_desktop_motion_live.py` verified moving application positions and intermediate background colors under Compiz in a private Xephyr session. The Xfdesktop snapshot is separate from ordinary applications. Rapid viewport requests, animation-off, system reduced-motion handling, redundant background reconciliation and shutdown during a transition were exercised. Standard Xfwm retained its instant switching and did not create transition surfaces.
- The existing desktop and personalization suites passed on both window managers: create/name/reorder/close, window dragging, minimized/maximized state, middle-desktop migration, distinct backgrounds, shared Spotlight routing, persistence and closed-window cleanup.
- 41 backend/model/file tests and six portability tests passed. Motion tests cover supported speeds/types, off/reduced-motion handling, monitor refresh limits and restoring preferences after a failed profile update. A fresh install, repeat upgrade and full restore recovered managed files/settings exactly and preserved the original recovery manifest.
- Installed-session checks sampled actual app movement and intermediate wallpaper colors through Win+Ctrl+Right, then verified transition removal, reordering and returning a desktop to shared Spotlight. Temporary desktops/pictures were used; existing application windows, desktop identities and the Compiz process were preserved.
- The actual Settings WebKit interface applied animation off/on and Relaxed/Balanced speeds, with saved preferences and native Compiz values read back. Balanced is enabled. The existing wobbly-windows preference and daily Spotlight remain enabled.
- Compiz's legacy refresh detection reported 50 Hz on the 239.988 Hz monitor. Its supported setting maximum is 200 Hz; configuration now validates read-back and uses that cap, with vertical synchronization retained. The physical monitor mode was not changed. This verifies configuration and visible intermediate frames, not a sustained 200 FPS performance benchmark. Long slide budgets were avoided because Compiz holds an input grab while animating.
- Wallpaper fades are bounded, temporary, input-transparent surfaces using an in-memory Xfdesktop snapshot. They are discarded on completion, failure timeout or shutdown. Exact Windows easing/background motion and physical laptop/multiple-monitor performance remain future validation work.

## Live taskbar window previews - 2026-10-18

- `companion/test_taskbar_live.py` passed under Xfwm and Compiz using a real Xfce panel, the built plugin, private Xephyr/D-Bus/config/data directories and disposable windows. Root-window pixels verified covered-window content and changing thumbnail colors with the pointer inside the popup. Hover retained the active application's focus.
- Native pointer tests verified grouped and single-window cards, cached minimized previews, click-to-restore and dismissal, normal Close requests, an application's close veto, cold minimized-window closure, and removing only the selected window. Rapid window closures during asynchronous capture left the panel usable. Launcher-less windows shared one stable taskbar group.
- An eight-window group stayed within the monitor. Scrolling to the end exposed the final close button, and clicking it reached the correct application's close handler. GTK's accessibility bridge reported stale offscreen extents after horizontal scrolling, so this assertion used actual pointer input on the visibly rendered button. Closed pinned apps produced no window popup.
- The final build was installed and tested on the NVIDIA/Compiz desktop with two temporary windows. Both cards appeared in one popup, the covered window updated live, minimized restore worked, and Close respected the application's veto. Temporary windows were removed and the user's applications/focus restored. Existing taskbar pins and the original Compiz process were retained.
- Fresh install, repeat upgrade and restore recovered every managed file and typed setting exactly, including the per-user plugin library/descriptor and scoped styling. The original recovery record survived upgrades. Six portability checks and Python syntax validation passed. The pinned source archive's checksum was verified and the staged build removed private build-library search paths; no compiled binary or test screenshot is committed.
- The implementation extends GPL-licensed Docklike 0.5.0 locally; the distribution package stays installed. Captures use at most two disposable helpers with timeouts and weak widget references, refresh only while previews are shown, and remain in memory. Minimized/unavailable windows use a cached image or app icon. Exact Windows frame rate/peek behavior, physical laptop HiDPI and multiple-monitor validation remain pending. Snap Groups are covered below.


## Snap Groups in taskbar previews - 2026-10-18

- The native panel test covers a three-window arrangement spanning two app groups. Hovering either member app exposes a combined layout card; root-window pixels verify the other app appears inside the mosaic. Clicking the group restores all minimized members to their previous layout, dismisses the flyout and focuses the invoking app. Normal per-window previews and Close controls remain available.
- Closed members update an already open flyout: three becomes two, then the singleton group disappears. A replacement window cannot be activated by an old token. Disjoint groups appear separately under one app; overlapping re-snaps replace previous tokens. Stopping/restarting the companion removes stale cards and starts with no groups.
- Returning from another desktop activates the group's desktop before placing members. Moving one member onto a different desktop makes the group unavailable rather than scattering windows across desktops. Compiz's existing 10 px frame inset can adjust the requested 6 px inset; tests record the actual settled rectangles and require the same geometry after restoration.
- The companion waits for both mapping and the RESIZE action before resizing: these updates can arrive separately, and Xfwm removes RESIZE from hidden clients. The panel test injects a delayed RESIZE capability to verify the wait. Missing screen snapshots do not invalidate identities; actual closure removes a member (now verified with X11 destruction events, as described below). Task View uses the same group activation path. The Snap/Alt+Tab/Task View suite passed on Xfwm and Compiz, including minimized group restoration and reopening Task View while a prior activation is pending. A newer view or focus selection takes precedence over delayed group focus.
- Fresh install, repeated upgrade and full restore recovered every managed file and typed setting exactly, retaining the original recovery records. Six portability checks and Python syntax checks passed. The staged native build has no private RPATH/RUNPATH, and its sources and build fingerprint include the new Snap Groups extension.
- Membership is held in the current companion process and exposed over a typed local session-bus interface. Only known random group tokens can restore layouts; requested focus must belong to that group. Native calls are asynchronous, bounded and guarded by weak widget references. Group tiles share the existing two-capture-worker limit, and sampling/membership polling stop when the flyout hides.
- Installed-session tests created a real two-window Snap Assist arrangement and used the actual taskbar card to restore both minimized members and their settled positions. A normal Close removed the group while preserving its survivor. After fixing the remap/action timing, two consecutive runs passed without diagnostic logging. Temporary windows were removed, the user's applications/focus restored, taskbar settings retained exactly, and the original Compiz PID preserved. The installed library matches the staged build, runtime sources match the repository, and 296 original recovery values remain unchanged.
- Groups are created through the companion's Snap Assist, remain session-only and do not reopen applications. Alt+Tab group coverage is recorded below. Automatic grouping of arbitrary manually tiled windows, physical laptop HiDPI and multiple-monitor testing remain outside this delivery.

## Snap Groups in Alt+Tab - 2026-10-18

- A native GTK chooser now combines current-desktop windows and session Snap Groups, including minimized clients. It has live layout mosaics, an accent selection outline, recent-item ordering, forward/reverse cycling, arrows, release-to-select, Enter/click selection and Escape cancellation. Larger lists scroll; fast taps select without leaving a popup. Groups created in Snap Assist or activated through Task View/taskbar previews share this ordering and the existing restoration path.
- `companion/test_switcher_live.py` exercises real Xfce shortcut dispatch in private Xephyr/D-Bus sessions on both Xfwm and Compiz. Tests cover forward/reverse, release, rapid taps, cancellation, capturing both group members, minimized/moved whole-group restoration, combined MRU, closed-member removal, scrolling to the final selected card, closing/reopening and a conflicting keyboard grab. The final suite ran at 1024×768; earlier runs also exercised 1600×1000. Compiz's unchanged Ctrl+Alt+Tab binding was exercised and switched native windows.
- Xfce's command shortcut grabber requires Shift+Tab to be stored as `ISO_Left_Tab`; the Xfwm override retains its native `Tab` spelling. The installer saves both previous shortcuts. The private Compiz profile releases only its ordinary Alt+Tab bindings when Xfce is configured to launch this companion. It retains the native all-window switcher, wobble and snapping. No window-manager replacement is needed for this upgrade.
- The real NVIDIA/Compiz desktop exposed temporary Wnck `window-closed` events while remapping minimized clients. Group lifetime now follows actual X11 `DestroyNotify` events through a small isolated `window_watch.py` process. Temporary unmaps and Wnck close notifications retain the token; actual destruction invalidates it before XID reuse can resurrect that group. The watcher observes resource lifetime only. It exits with the companion; watcher failure clears groups safely, and the next Snap Assist can restart it. The isolated test injects a false Wnck close, kills/restarts the watcher and closes real members.
- Compiz also briefly focuses an underlying app between member remaps. The MRU tracker retains the selected group through that bounded restoration interval and reconciles the actual active window when the next shortcut arrives. This avoids dropping the group out of recent items during restoration.
- Two consecutive clean installed-session runs used actual Snap Assist and keyboard shortcuts with three disposable windows. Both verified the group mosaic, Escape restoring the origin, release restoring minimized members and their saved geometry, one-step MRU return, the reverse shortcut, fallback handling and removal of the group after a real close. Temporary windows were removed and user applications/focus restored. Installed runtime files match repository sources; debug instrumentation was removed. All 296 pre-existing recovery values, taskbar settings and the original Compiz PID were retained.
- Final taskbar and Snap/Task View regression suites passed on both Xfwm and Compiz after the lifetime changes: live native panel cards, normal close/veto handling, cross-desktop restoration, split-group rejection, delayed resize capability, token replacement, service restart, all Snap layouts and opening a newer Task View during restoration. Six portability tests and Python syntax checks passed. A final fresh install, repeat upgrade and full restore recovered every managed file and typed setting exactly, preserving the original recovery values.
- Captures run only while visible, one bounded helper at a time, and use the shared 36-image memory cache. Keyboard grabs are released on dismissal/shutdown and abandoned after a short conflict timeout. Groups remain session-only and originate in companion Snap Assist. Physical laptop HiDPI and multiple-monitor behavior remain to be tested; exact Windows animation/easing parity is not claimed.

## Saved Snap Groups and application-window styling - 2026-10-19

- Snap Assist now saves recipes containing installed desktop-entry IDs, window classes, stable desktop identity and normalized rectangles. Live XIDs, process arguments, titles and document contents are never persisted. Writes are atomic with mode 0600; corrupt files are preserved and reported. Saved groups support naming, removal, manual launcher selection for ambiguous apps and on-demand reopening from Task View.
- `test_saved_groups.py` covers restart/deduplication/update/rename/removal, private permissions, invalid launcher/geometry/schema rejection and corrupt-file preservation. The targeted companion suite passed 44 tests; the portable-package suite passed 6.
- `test_saved_groups_live.py` passed under both Xfwm and Compiz in private Xephyr/D-Bus sessions. It restarts the controller, closes and relaunches real disposable app processes, checks new live tokens even when X11 recycles numeric IDs, reuses existing windows without duplication, scales layout proportions, reopens two instances of one app, checks missing-app preflight, cancellation and removal. The fixture includes a mapped desktop window, as a real Xfce session does: Xfwm can otherwise leave `_NET_CLIENT_LIST_STACKING` absent when its very last client exits and the next client reuses that XID.
- The installed desktop passed actual Snap Assist creation, Saved groups rename, a full companion-process quit/restart, app relaunch with new PIDs, geometry restoration, fresh live-group registration and availability in the actual Alt+Tab chooser. Removing the recipe left its apps open. All test applications/launchers/recipes were removed; existing user windows and the original Compiz PID were preserved. A whole-machine reboot was not performed.
- Existing Alt+Tab integration passed again on both window managers: real Xfce shortcut dispatch, forward/reverse/release/cancel/rapid taps, group mosaics, minimized/moved restoration, MRU, real-close cleanup and conflicting grabs. Fresh install, repeat upgrade and compare-safe rollback restored every managed setting/file exactly in the disposable-home test.
- Native GTK3 app controls now share a dark neutral palette: toolbars, views, entries, buttons, tabs, progress, switches, sliders and file dialogs. The companion's Task View/Alt+Tab surfaces keep their own styles. Caption assets remain unchanged; GTK decoration borders are thinner. CSS loads without parser errors.
- Explorer and Settings have eight edge/corner resize targets backed by GTK's native window-manager resize requests. Targets disappear when maximized. Explorer dialogs use a separate dark action footer, accessible dialog names and Escape dismissal. The prebuilt frontend is included, so laptop installation does not require Node.
- The installed Explorer passed an actual pointer drag through WebKit → GTK → Compiz, maximize/restore resize-target changes and Escape dismissal. Explorer dialogs, native GTK controls and the native file chooser were visually checked from their untransformed compositor backing images. Final screenshots caught and corrected stylesheet ordering and GTK dialog-node coverage. All 80 pre-existing recovery entries, taskbar configuration and the original Compiz process were retained.
- Limits: app contents depend on application session restoration; same-class windows are matched by recent use on the target desktop. Other-desktop matches ask for manual relocation. Missing or single-instance apps can prevent a complete restore, with a bounded timeout and visible error. Multi-monitor-spanning recipes are not supported. GTK4/libadwaita, Qt and Electron can retain custom interfaces; these changes do not replace their internal toolkits. Physical laptop HiDPI, battery and display testing remain pending.


## GNOME Start folders and Explorer preview pane - 2026-10-19

- Start supports folders made by dropping an app onto the center of another pin, or through the keyboard-accessible Move to Start folder menu. Folder names, app order and membership persist in the existing local layout. Moving apps between folders avoids duplicate pins; moving all apps out replaces the folder in place. Existing version-1 layouts load without losing pins or desktop groups.
- Explorer's Preview button and Alt+P display allowlisted text/code and raster images. HTML is rendered as inert text. File size, decoded pixels, displayed text and helper execution time are bounded. Each window keeps one active preview and only its newest pending request; navigation, cancellation and window closure discard stale results. Preview content is never persisted or uploaded. PDF and Office previews are not included.
- The companion suite passed 62 tests, including folder persistence/order/recovery and invalid-request handling; text encodings, binary and oversized files, malformed images, image resizing, special-file handling and preview request coalescing. The package suite passed 17 tests. Python syntax checks, the frontend build and whitespace checks passed.
- `test_theme_items_live.py` passed in an isolated Xvfb/private D-Bus session using the real WebKit frontend, dispatch, model and decoding worker. Real DOM drag/drop created a folder; rename, reload persistence, move-out and ungroup passed. Selecting text and images rendered the expected content; HTML stayed inert, and the image was bounded to 1,024 px. Native snapshots were visually inspected. The existing six-action session menu integration suite also passed after these changes.
- The GNOME installer applied the update locally. On the installed desktop, keyboard navigation and Shift+F10 opened the actual folder picker; a temporary folder contained the original Brave and File Explorer pins with their real icons. Escape dismissed the folder while retaining Start. Move all apps out restored the original pin layout, and the temporary folder was removed.
- Installed Explorer rendered both a local text fixture and a 1,600×900 image in the preview pane. Native WebKit snapshots were visually inspected; diagnostics reported no JavaScript errors or broken images in Explorer, Start or the desktop groups. Only the disposable test Explorer window was closed afterward. No session-ending action or reboot was performed.
- NVIDIA GPU telemetry remains pending the user's reboot into the already installed NVIDIA driver. These Start/Explorer features are active without a reboot. Unified file/settings search, detailed copy/conflict dialogs and application notification badges remain separate parity work.


## Unified search and Explorer transfer dialogs - 2026-10-19

- Start/taskbar Search now returns applications, filenames, folders and real Settings pages. Apps/settings appear immediately; filename traversal is debounced, cancellable and coalesced, and stale responses cannot replace the latest query. Category filters, arrow/Enter navigation, double-click/Open, Open file location and bounded text/image previews share one interface. Settings uses the same page/keyword catalog in both search views.
- File search covers configured Desktop, Documents, Downloads, Pictures, Music and Videos directories. Hidden entries, links, special files and common dependency/build directories are excluded; document contents and queries are not indexed or saved. Traversal is bounded by time, entry count and depth, with a visible incomplete-results notice. Whole-disk/content indexing and configurable scopes are not included.
- Copy/cut/paste now creates an owned transfer job with progress, pause/resume/cancel, Replace/Skip/Keep both, folder merge and apply-to-remaining choices. File/folder mismatches cannot replace existing data. Merging retains unrelated destination files. File errors expose Retry/Skip; preparation failures display their error. Jobs stage files on the destination filesystem, publish new names without clobbering concurrent arrivals, recheck conflicts and changed source files, and remove unfinished staging files on cancellation. Closing the owning Explorer window cancels its job.
- Twelve transfer tests cover conflict choices, merging with partial moves, mid-file and conflict cancellation, late destination collisions, changed destination/source versions, write and metadata failures, pause/resume, apply-to-remaining, source retention, links/special files, self-copy and changed destination parents. Five search tests cover category matching, Unicode/multiple terms, scope exclusions, bounds, cancellation, deduplication, latest-query delivery and result authorization. The full companion suite passed 79 tests; the package suite passed 17.
- `test_search_transfer_live.py` passed using native WebKit, real Hub routes, the GTK clipboard, actual temporary files and transfer workers in an isolated Xvfb/private D-Bus session. It exercised search categories, keyboard app launch, settings/location routing, inert text preview, rapid query changes, copy/paste through Ctrl+L/Enter/Ctrl+V, every file conflict choice, canceling a move, an injected write failure followed by Retry, and Pause/Resume/Cancel during a slowed copy. No host user files or session services were changed by that test.
- Installed GNOME checks found a disposable file through Start, rendered its text preview, opened its exact Explorer folder, opened Sound settings from search and launched File Explorer from an app result. Actual Ctrl+C/Ctrl+V passed Keep both, Replace and Skip; canceling cut/paste retained both source and destination. Testing exposed and fixed lost keyboard focus after address navigation; focus now returns to Explorer after navigation and transfer dismissal.
- Native snapshots of installed Search and the conflict dialog were visually inspected. Installed diagnostics reported no JavaScript errors or broken images. Runtime Python, catalog and built frontend files match the repository. The existing minimized Downloads window and geometry were restored, disposable test windows were closed, and fixtures were moved into the local test-artifact directory. No reboot or session-ending action was performed.
- The existing Start-folder/Explorer-preview integration and native session-menu routing suites both passed again after the shared UI changes. Transfers leave completed items in place on cancellation; skipped/unfinished move sources remain. Directory trees may therefore be partially transferred, as the dialog explains. Permissions and mounted filesystem behavior still depend on the underlying Linux filesystem.


## Recent documents, search preferences and app actions - 2026-10-19

- Start Recommended now includes existing local recent-file history, with MIME-type icons, default-app launch and Open file location. The companion respects GNOME/GTK history switches, private entries, configured search folders and exclusions. Hidden paths, symlinks, missing files and nonlocal URIs are omitted. Suggestions can be disabled without deleting desktop history; there is no document-content index or new history database.
- Search & Start settings adds native folder pickers for search roots and exclusions, removal, an explicit reset, and the recent-documents toggle. Preferences are atomically saved with mode 0600; changes cancel stale search results and refresh suggestions. Existing bounded traversal and filename-only behavior are retained. Empty roots disable file suggestions/search while keeping app/settings search.
- Start context menus and app search expose validated installed desktop-entry actions. File Explorer supplies New window and This PC actions through both GNOME and legacy Xfce installers; GNOME reads these same actions for its native taskbar menu. App-specific recent-file jump lists remain pending.
- 86 companion tests and 17 package tests passed. The native `test_start_search_live.py` suite uses real WebKit, GTK recent history, a native folder chooser, actual temporary files and a desktop-entry action that creates a marker file. It covers action execution, recent location routing, changes to desktop privacy, folder selection, exclusions, persistence, reset and companion opt-out. It exposed and fixed a recent-history refresh race that could invalidate a click on a still-valid document. The existing search/transfer, Start-folder/preview and session-action native suites also passed during this pass.
- Installed GNOME checks opened a disposable recent document in its actual default application; This PC and New window launched the correct Explorer windows. Native folder selection, search inclusion/exclusion, recent-document opt-out/re-enable and Open file location passed. The original roots/preferences were restored, the temporary recent entry was removed, and test files were moved to local test artifacts. Start's keyboard context menu displayed the installed browser's actual New Window/Incognito actions. Screenshots were visually checked; diagnostics reported no broken images or JavaScript errors.
- Runtime sources, catalog and built frontend match the repository. All 57 preexisting file/settings recovery entries retained their original values through installation. Start stayed entirely on the primary laptop display at [864, 676, 832, 864] in the dual-monitor session.
- After the user's reboot, NVIDIA 595.99.02 loaded successfully and the prior Nouveau resume error was absent. Initially the external monitor was disconnected and the driver logged an EDID-read failure. During the monitor/cable check, it reappeared as DP-1-5 at 2560×1440 to the right of the primary 2560×1600 panel and remained active through testing. No forced display mode or driver reset was applied. Long-duration suspend/resume reliability still needs observation.
- Mission Center now shows both Intel GPU 0 and NVIDIA GPU 1. The actual RTX 4090 Laptop GPU page reported live utilization, clocks, memory (16 GiB total), power, temperature and encode/decode graphs. Driver installation remains separate from the theme installer; this pass made no driver changes or automatic reboot.


## GNOME Quick Settings power and Bluetooth controls - 2026-10-19

- Eight default editable tiles now include battery saver and airplane mode. Existing saved tile selections remain unchanged, with new choices available in the editor. Bluetooth opens an inline device page with connected/paired groups, device icons, reported battery, and Connect/Disconnect. Power, radio and device controls are also present in the corresponding Settings pages and discoverable through unified search.
- Ten hardware-control unit tests cover native/legacy power service detection, unavailable capabilities, exact previous-profile restoration, private atomic state writes, unsupported/inhibited modes, hardware airplane locks, invalid input, unconfirmed changes, service denial and fresh paired-device validation. The combined companion suite passed 96 tests; the portable package suite passed 17. The affected search/settings/flyout tests passed again after adding the new search terms.
- `companion/test_quick_hardware_live.py` passed using real GTK/WebKit, Hub dispatch and D-Bus calls against isolated power-profile, GNOME radio and BlueZ services on a private bus/display. Both Quick Settings and Settings passed saver/profile changes, airplane on/off, and paired-device connect/disconnect. Hardware lock, device refusal/retry, Bluetooth power, reported battery and saved tile edits were verified. The existing browser flyout test retained its six-tile custom selection and passed audio/output, accessibility, editing, notifications and calendar checks.
- Installed on Zorin 18.1/GNOME 46 X11. AT-SPI button actions changed the real power-profile daemon to power-saver and back to the original Balanced profile. The Settings power-mode dropdown and saver switch also changed/read back the real daemon. The installed airplane tile blocked the actual WLAN radio, then restored the original Wi-Fi connection and Bluetooth power. An independent recovery process guarded that temporary radio test. The installed Bluetooth Settings switch powered the adapter off/on; both device pages correctly displayed the no-paired-devices state.
- Installed screenshots of Quick Settings, Bluetooth and Power & battery were inspected. Runtime diagnostics reported no JavaScript errors or broken images. Both displays remained active: primary 2560×1600 and external 2560×1440. Personal layout and original GNOME recovery values survived the upgrade; temporary power/radio state was restored. Runtime source and bundled assets match the repository.
- No Bluetooth peripherals are paired on this laptop, so physical headset/keyboard connections and battery reporting remain unverified; these paths were tested against isolated native-service fixtures. Pairing/removal continues through native settings. Battery saver means the supported Linux power-saving profile, without Windows-specific background-app restrictions. Airplane mode requires GNOME's Rfkill service. Missing services/hardware disable the relevant controls, and external-monitor DDC/CI brightness remains outside this change.


## Bluetooth discovery clutter and pairing - 2026-10-19

- The native GNOME discovery page showed more than 100 unpaired entries, mostly repeated advertising names. The user paired their AirPods through the existing native flow. The live cleanup closed the scanning page and removed 105 unpaired, disconnected, untrusted/unbonded cache entries only after rechecking each device. The paired AirPods remained connected and trusted. Nearby advertisements can return during future scans; no device was blacklisted or unpaired.
- Add device now launches a dedicated GTK picker with name/address search, collapsed groups for identical names, signal labels and per-address selection. Grouping never treats different addresses as one physical device. Unnamed advertisements form their own group. Already paired, blocked, explicitly non-connectable and unavailable-adapter entries are omitted. Discovery starts only when this window opens or Search again is chosen, stops after one minute, and releases only this client's discovery lease.
- Pairing uses a private BlueZ connection and application-specific KeyboardDisplay agent. Requests must come from BlueZ for the explicitly selected device. The picker handles confirmation, PIN/passkey entry, display codes, cancellation, native errors, trust and connection. It rechecks the selected identity against a fresh snapshot and preserves rejected/failed devices for retry. Closing cancels outstanding pairing and unregisters the agent; it never requests ownership of the system's default agent.
- 35 targeted unit tests and 17 portable-package tests passed. The native GTK/D-Bus fixture passed 84 repeated names grouped/expanded, search, exact-device selection, passkey confirmation/rejection, numeric and legacy PIN, displayed-code cancellation, rejected pairing/retry, trust/connect, stale-device rejection and cleanup while another client's discovery remained active. The grouped picker screenshot was inspected.
- Installed Settings launched the new picker through its actual Add device button. Local discovery and search were checked with AirPods already paired; their connection was preserved. Test discovery entries were cleared afterward. Actual new pairing through the new picker remains unverified on physical peripherals; code exchanges and cancellation were tested against isolated BlueZ services.
- The per-user GNOME Bluetooth shortcut now opens the companion's paired-device page, with its prior entry retained by installer recovery. Gio desktop-entry resolution and a real launch confirmed the override opens the companion without starting the native discovery page. After cleanup, BlueZ contained only the paired AirPods and no active scan. The shortcut was applied individually to preserve concurrent Explorer/OneDrive work.

## HEIC photo previews - 2026-10-20

- Added HEIC/HEIF to thumbnail, preview and background-cache formats using the system libheif/GdkPixbuf decoder. No source photo is rewritten and no OneDrive integration code changes.
- Fifteen targeted tests passed: synthetic HEIC decoding, portrait proportions, PNG pixels, metadata removal, mixed-case names, corrupt/mislabeled inputs, dimension/version limits, existing thumbnails and previews. A real 3024×4032 OneDrive HEIC produced a 192×256 thumbnail and a bounded image preview locally.
- Installed the decoder bridge and restarted the existing cache pass to include HEIC/HEIF. Personal photographs and generated previews remain outside Git. The repository includes only an original synthetic test image.

## Native audio preset access and upgrade recovery - 2026-10-20

- A private GNOME 46 Wayland session exercised all eight native submenu actions through their subprocess handler and verified persisted selection and labels. The processing sink is hidden from the physical-output list. The existing per-user Sound launcher resolves to the companion EQ page and was actually launched on the desktop.
- Reproduced Music reverting to Vocal clarity: the running daemon retained the catalog loaded before Music was added. Its unknown-preset fallback selected Off until the caller timed out and restored the previous selection. Upgrades now refresh active services, and preset changes detect an older loaded engine before waiting for confirmation. A regression test covers this path and ensures subsequent changes do not restart the current engine.
- Seven focused unit tests passed. Music was applied locally and remained selected with active DSP beyond the reported 5–10 second failure window. The native submenu is installed but requires the next sign-in; no desktop session was restarted. The existing Sound Settings link works immediately.

## AAE original-photo previews - 2026-10-20

- Eighteen focused image/preview tests cover case-insensitive AAE sibling matching, HEIC decoding, orphan explanations, link rejection and bounded lookup, plus existing thumbnail/preview limits. AAE contents are never decoded as an image or interpreted as commands/paths.
- The native WebKit/Hub preview test rendered the matching original with its real filename, dimensions and visible warning that Apple edits are not applied. The existing Explorer browser test checks OneDrive navigation and file controls. No OneDrive backend code or original photo is changed.

## Native Rust Snipping Tool - 2026-10-20

- Release build and pixel/history unit tests passed. The private X11 desktop test exercised rectangle/freeform/window/full-desktop captures, pen, crop, undo/redo, PNG/JPEG save, overwrite cancellation, clipboard, delayed-capture cancellation and Escape. A private screenshot portal exercised interactive request/response and denial without replacing the prior image. This portal test is protocol coverage, not a live Wayland-session capture.
- A private GSettings test verified install, repeat upgrade, restore, existing-shortcut conflicts and preserving later user edits. The installed Start entry and actual Win+Shift+S shortcut were checked on the running desktop. Testing caught Mutter constraining the overlay to the work area; the corrected X11 overlay covers the complete 5120×1600 desktop, including the taskbar, and Escape restores the editor.
- Capture tests publish only generated fixtures. The source does not modify Explorer/OneDrive integration, change display settings or force a session restart.

## Live playback spectrum and player controls - 2026-10-20

- FFT unit tests cover frequency bands, silence, invalid samples and explicit output-monitor selection. The private PipeWire test measured all seven active EQ presets within 0.001 dB of the predicted response, then verified live spectrum response, silence decay and releasing capture streams when hidden. Browser tests exercised subscription, all eight selections and sixteen rendered bars.
- The actual GTK player widget test exercised selection, external state synchronization, failed-change recovery, spectrum rendering and the Sound settings action. The integration preserves the player's existing source, appearance and playback code; it uses the same helper and persisted selection as Settings.
- Scoped files were installed locally. Sound settings displayed Music and live bars from current output. Axentra Mini Media was rebuilt and installed, preserving its selected Spotify source. Personal recordings, screenshots and player state are excluded from Git. The spectrum samples only an explicitly resolved playback monitor and keeps samples in memory.

## Axentra SnippingTool guide coverage - 2026-10-20

- Expanded the Rust app against Microsoft's Windows 11 guide: recording, local OCR and redaction, eraser, emoji, exact color sampling, auto-save/copy settings, zoom/rotation, native sharing/printing and keyboard selection. The parity document identifies Copilot framing, external Microsoft applications and Wayland region limits explicitly.
- Native GTK tests use generated desktop/image fixtures. They verify actual Tesseract recognition, copied text, flattened redaction pixels, annotation erasing/history, emoji rendering, exact HEX output, settings persistence, auto-save/copy, keyboard selection, print/share cancellation, saved MP4 dimensions/duration and no audio when audio is disabled.
- The ScreenCast test transfers a real private PipeWire connection descriptor through a controlled portal, records actual test video plus virtual playback/microphone audio to WebM, validates streams/duration and checks session closure and denial. This does not claim testing the live Wayland compositor's source chooser; the current host desktop uses X11.
- Existing rectangle/freeform/window/full-desktop, PNG/JPEG overwrite protection, clipboard, delayed/Escape cancellation and screenshot-portal retention tests pass. Testing found and fixed an OCR progress dialog retaining its modal grab and blocking portal calls that could freeze accessibility/UI while awaiting a service.
- The final release was installed locally. Actual Win+Shift+S and Win+Shift+R each opened a 5120×1600 selector covering both displays; Escape returned to the editor. The installed desktop entry exposes both New snip and New recording. An original generated demo was opened for visual inspection. OneDrive remained mounted, its daemon running and account service signed in.
- Final recording checks cover extension-appended overwrite cancellation and a compositor-side Session.Closed signal stopping/finalizing the recorder. Both screenshot and recording shortcuts preserve existing bindings and later edits through install/restore tests. No desktop restart, display reconfiguration or Explorer/OneDrive code replacement was needed.

## GNOME desktop personalization - 2026-10-20

- Corrected per-user desktop Background, Display settings and Settings launchers. Live `Gio.DesktopAppInfo` activation of Background opened the existing companion's Background page: Spotlight, Bing and Zorin collection controls present, 54 images loaded, zero broken images or JavaScript errors.
- Live Bing and Spotlight downloads returned 3840×2160 images. Spotlight was applied and both GNOME light/dark wallpaper URIs were read back successfully; original Zorin values remain journaled. Daily rotation was enabled, and all 51 installed background entries remain available.
- `tests/test_desktop_menu.py` passed both tests. Real GTK menu callbacks exercised icon sizes, arrangement, visibility, sort, refresh, clipboard sensitivity, delegated file operations and settings/wallpaper launch routing. Vendor source bytes were unchanged.
- `tests/gnome_desktop_menu_live.py` passed in a private GNOME 46 Wayland session with a copied Zorin Desktop Icons extension. It verified login startup, the actual supervised desktop process using the adapter, actual file-item rendering, hide/show without deleting the fixture file, and disable/re-enable recovery. Private test paths ensure the vendor process cleanup never targets the live desktop.
- Eighteen wallpaper/settings/desktop-background tests passed, including three concurrent processes retaining all 60 nested state updates. No full companion rebuild, Explorer restart, OneDrive integration edits, monitor changes or session restart were needed.
- The per-user adapter is installed and queued for the next normal sign-in. GNOME 46 does not discover a new extension directory in an existing session; its deprecated ReloadExtension method is not used. Live-menu activation is pending that sign-in, while the corrected wallpaper entry points and daily Spotlight are already active.
- The installed Next desktop background helper fetched and applied another Spotlight image successfully without restarting the companion. OneDrive remained signed in, mounted and readable, with its service and the existing Explorer host still active.

## GNOME taskbar progress and desktop strip - 2026-10-19

- Added event-driven progress bars to existing Zorin taskbar icons, using real `com.canonical.Unity.LauncherEntry` updates and installed desktop-entry identities. Partial updates and visibility changes are supported; finite values are bounded to 0–100%. Each reporting connection owns its state, disconnects remove that state, and independent producers remain separate. State stays in memory, is capped at 256 entries and is discarded when the extension is disabled. No progress is invented for apps without protocol support.
- Native Zorin notification badges, previews, menus and app activation remain in place. The new non-interactive drawing actors provide an accessible percentage label and honor the taskbar's existing progress setting. Actor/signal teardown handles destroyed icons and panel reconfiguration without changing the vendor extension. The narrow 8 px far-right desktop strip retains native hover-to-peek and click-to-show/restore behavior.
- The progress-state suite passed partial updates, visibility, multiple producers, connection removal, invalid values/identities, numeric limits and capacity. All 17 portable package tests passed. `tests/taskbar_live.py` passed on an isolated GNOME 46/Wayland session with the installed Zorin taskbar: real D-Bus progress updates, a visible native count badge, a captured progress screenshot, size-setting changes, progress preference toggling, hidden progress, sender-exit cleanup and extension disable/enable. A virtual pointer exercised the actual desktop-strip hover and click handlers, including restoration of both fixture windows. No host windows or settings were used by the native fixture.
- The taskbar screenshot was visually inspected. No companion JavaScript errors were logged. The isolated GNOME app-grid disposal warnings, native badge-width warning and shutdown warning also reproduced with the unmodified extension baseline; this is not a claim of a warning-free upstream shell.
- Applied five taskbar settings on the installed desktop and verified their values. All 29 existing settings-recovery originals were retained. The installed primary taskbar screenshot confirmed the narrow desktop strip. Only the three GNOME extension sources and the GNOME setup helper were installed; Explorer, OneDrive, companion app sources and the shared frontend bundle were left intact.
- The desktop-strip settings are active immediately. **The new progress module is installed for the next sign-in**, because GNOME 46 does not reload imported extension code in the running session. No logout, shell restart, GPU/display change or full companion reinstall was performed. Progress is validated against a real protocol fixture; app-specific progress reporting and Xfce progress integration remain separate coverage.

## GNOME Advanced display - 2026-10-20

- Added a standalone GTK3 launcher, avoiding the shared Explorer/OneDrive frontend. Reads Mutter DisplayConfig, refreshes on monitor changes and preserves the selected connector when possible. Stale data clears on failure; Refresh retries. Physical size is matched by full monitor identity and rejected after a configuration serial change.
- Six unit tests cover primary ordering, rotation/scaling, mirroring/inactive outputs, unavailable current modes, panel identity/size, optional tools, GPU parsing and read-only service calls. Seventeen package tests passed.
- Native GTK/private-D-Bus/Xvfb test verifies monitor selection, refresh retention, hotplug fallback, failure/retry, window cleanup and the actual settings subprocess invocation against a recording executable. No host display changes are made by this fixture.
- Installed only the helper and desktop entry through the existing recovery mechanism. The installed window was visually checked on Zorin GNOME X11: built-in 2560×1600 at 165 Hz, 100% scale, reported 387×242 mm; external Dell 2560×1440 at 59.95 Hz. Intel and NVIDIA adapters are listed; Mesa Intel is explicitly labeled as the diagnostic client's renderer.
- Wayland, mixed-scale physical panels and other display servers still need hardware validation. Missing optional tools or unavailable physical dimensions are reported rather than inferred.
- Installed GTK controls were also exercised against the real two-monitor session: selecting each monitor rendered its resolution, Refresh retained selection, and Open display settings launched the native Settings window. All nine protected Explorer/shared-frontend source and runtime hashes remained unchanged.


## Consolidated chat audit and desktop snapshots - 2026-10-20

Reviewed all seven current Codex chats and all three archived Codex chats available at the time of this audit. Completed Windows-desktop fixes were compared against the installed runtime and consolidated into the master-bound history, including the separate taskbar progress, Advanced display, Device Manager and Event Viewer branches.

| Source chat / work | Included outcome |
| --- | --- |
| Apply Windows 11 theme | Spotlight/Bing, original Zorin wallpaper catalog, GNOME desktop menu, SnippingTool, thumbnails/cache, search/copy dialogs, taskbar and hardware utilities |
| Fix Windows 11 account photo sync | AccountsService photo lookup, local fallbacks, periodic refresh, cache invalidation and scaled PNG serving |
| Add EQ to the system menu | System EQ tile, native output submenu, saved Custom curve, temporary live slider preview and restore on close/expiry |
| Fix HEIC and AAE thumbnails | HEIC/HEIF frontend eligibility and newer private decoder, retained AAE original-photo behavior; hash-pinned dependency installer added |
| Add YouTube mini player app | Shared system EQ catalog/persistence and player adapter retained; Custom selection checked with the matching native widget fixture. Newer player-specific visuals and ongoing Spotify account work remain in that app's project; the adapter now refuses to overwrite a different existing EQ implementation |
| Locate Windows 11 Spotlight | Advice-only chat; existing tested Spotlight/Bing implementation retained |
| Keep Zorin awake while coding | Current idle, power and screen-lock settings included in private snapshots; no new display or power changes applied |
| Ensure apps run on Zorin Linux / Add Intel IMSM RAID 0 support / Import Edge favorites | Separate app/RAID/browser work reviewed for relevance; no unrelated app sources, disk changes, browser profiles or credentials copied into this desktop repository |

Validation in this consolidation:

- Three account-photo tests cover AccountsService precedence, refresh/cache invalidation, fallback behavior and bounded PNG delivery. No private photo is a test fixture.
- Thirteen EQ unit tests passed. A private PipeWire session measured every processing preset including Custom within 0.001 dB of the expected response, then verified preview restoration, persistent Custom controls, output switching, stream routing and Off cleanup. The GTK Custom editor, real GNOME System EQ tile/submenu and all nine browser preset choices passed.
- HEIF dependencies installed from the pinned wheel hashes into a disposable directory, then validated and reused with system Python. Real codec/thumbnail/cache tests passed; the WebKit Explorer test decoded a synthetic HEIC, exercised lazy scrolling, file invalidation and OneDrive navigation, and verified unchanged originals.
- Twenty-eight desktop/installer/backup unit tests passed. Backup tests cover archive hashes, symlink handling, failed destination copy cleanup, prior snapshot preservation and OneDrive mount guarding. HEIF installer tests cover verified reuse and retaining the previous runtime on installation failure.
- Eighteen wallpaper/settings tests passed. A legacy Xfce background test had lacked GNOME backend isolation; fixed both dispatch mocks and restored the live wallpaper from the verified snapshot. Future runs of this fixture cannot select the GNOME backend.
- Advanced display, Device Manager and Event Viewer native GTK fixtures passed. The private GNOME desktop menu fixture passed hide/show, real desktop rendering, disable/enable and child supervision on retry after an initial hide/show timeout.
- The rebuilt frontend matches the currently installed frontend byte-for-byte. Installed OneDrive remained mounted, signed in and readable; its service reported up to date. Desktop snapshots were verified locally in the configured OneDrive destination. The live wallpaper remained daily Spotlight, and the audio and thumbnail-cache services remained active.

These snapshots provide selective recovery, not automatic repair after every OS update. Major GNOME upgrades still require compatibility testing; the newly installed desktop menu adapter activates at the next normal sign-in. No forced sign-out, reboot, monitor change or OneDrive reinstallation was performed.


## Automatic APT desktop protection - 2026-10-20

- Added a root-owned APT pre/post hook. The bridge drops privileges to the configured desktop user before touching OneDrive, reading preferences or invoking user code. Administrator installation first saved a real verified snapshot through this bridge, without running an OS update, and only then enabled the APT configuration.
- Pre-update snapshots use the remembered OneDrive destination, retain a local verified repair archive, and share the first snapshot across dpkg calls in the same update batch. An unavailable mount or failed snapshot stops the pre-hook and postpones package installation. Two local repair archives are retained; cloud snapshots are not automatically deleted.
- The user repair timer is enabled and active. Its first automatic deferred pass completed successfully with status checked, no drift, no repairs and no review items. Package locks and inactive sessions defer work; the tested Zorin 18/GNOME 46 and desktop-adapter compatibility gates prevent blind restoration after unsupported changes.
- Thirty-eight desktop/installer tests passed, including ten focused protection tests. Tests cover failure blocking, transaction reuse, root privilege dropping, package-lock detection, default-setting recovery versus later customization, missing-file restoration, symlink-parent protection and preservation of OneDrive/Explorer code and personal configuration.
- A real unprivileged APT process used private configuration, package state, cache and logs plus a fake non-installing dpkg. The trace verified pre-hook before unpack/configure and post-hook afterward. A failing pre-hook prevented every dpkg call. No installed package state was changed.
- Existing backup tests passed after exposing the reusable snapshot API. systemd validated the user service/timer. Installed hook/config ownership and modes were checked, and apt-config reported both hooks exactly once.
- OneDrive remained signed in and mounted, then reported up to date with zero pending transfers and no issues. No sign-out, display/driver change, Explorer/OneDrive replacement or actual package upgrade was needed for validation.
- Coverage is APT-based transactions, not standalone dpkg, Flatpak/Snap or direct extension/file downloads. Unavailable OneDrive can postpone unattended or offline updates. Repair preserves existing edited files and arbitrary custom values; unsupported versions require review, and restored extension code may need the next normal sign-in.


## Wayland follow-up - 2026-10-20

- Native GTK Wayland window: six snap-layout geometries on each of two displays, valid PNG window previews and restore passed.
- Live Task View rendered window previews; Start rendered on the primary laptop with Dell above it.
- User confirmed actual screenshot portal capture opens in the Rust editor and actual ScreenCast recording plays.
- Installed Rust binary passed the isolated ScreenCast/PipeWire video/audio/cleanup/denial suite.
- 38 desktop/installer tests and 35 selected companion tests passed; motion tests now isolate their backend and never write the live GNOME animation setting.
- Fixed invisible zero-size helper entries, invalid XWayland root acrylic capture, and preference rollback on rejected GNOME animation writes.
- OneDrive daemon reports up_to_date, pending=0, issues=[]; FUSE mount intact. No OneDrive/Explorer source changes.
- Retained limits: GNOME-mediated screenshot selection, solid themed panel fallback, untested suspend/resume and exhaustive application compatibility.


## Suspend investigation - 2026-10-20

- Cycle 1 failed: kernel identified a Python decoder in FUSE `fuse_file_open`, parent `thumbnail_cache.py`; OneDrive logs independently identify its on-demand photo request. No evidence implicates RAID.
- Applied background mount exclusions locally. Six cache tests pass, including no stat/scan on excluded mounts, nested mount pruning, escaped mount names and opt-in bypass prevention. Local service pass completed: 70 examined, 68 cached, 2 created, zero unavailable.
- Cycles 2 and 3: kernel userspace freezing completed in 0.002 seconds; systemd-suspend exited successfully. Cycle 2 captured both monitors and healthy NVIDIA at 15/45 seconds. Cycle 3 watcher missed the initial sleep signal, so its missing automatic snapshots are not counted as a pass; kernel/systemd logs independently confirm sleep return. NVIDIA ACPI D-Notifier warnings remain recorded, without a demonstrated display failure.
- NetworkManager selected an unusable saved network awaiting secrets. Raised home profile priority locally; the next attempt still selected the unusable profile, so its autoconnect was disabled. That final profile change has not been sleep-tested.
- OneDrive was healthy after cycle 2 but lost its session-bus registration after later sign-out. Restarted its existing service; verified up_to_date, pending 0, issues []. Closed only its stuck tray UI afterward; sync remained healthy.
- Identified and terminated orphaned Soloist playback from an earlier login. Mini Media's persistent cleanup needs a separate app lifecycle fix.


## Wayland Alt+Tab recovery - 2026-10-21

- GNOME modifier tracking no longer loads libX11 or opens an X display. Xfce retains its X11 backend.
- A lost GNOME bridge cancels the chooser without activating a different window; an unavailable bridge at startup leaves the current window alone.
- Six modifier/bridge tests pass, covering no X11 dependency, modifier release, held Alt, and bridge failure. Live Shell modifier query succeeds.
- Live native Wayland fixture passed all six snap layouts, compositor PNG previews, and restore on the currently exposed monitor. This run does not establish dual-monitor coverage.
- Installed switcher module locally after backing up the previous file. Running hub was not restarted because Explorer was open; it loads the fix on its next launch.
- OneDrive reports up_to_date, pending 0 and no issues. No OneDrive or Explorer changes. Sign-out and sleep testing remain deferred.


## Notification keyboard access and reduced motion - 2026-10-21

- GNOME notification bodies are normalized to plain text, retaining line breaks/entities without interpreting links or commands. Two backend tests plus two existing Wayland bridge tests pass.
- Clear all now opens a modal confirmation with Cancel focused, Tab/Shift+Tab wrapping, inert background controls, and Escape cancellation with focus restoration. A second Escape closes the flyout through the native GTK route. Group expansion reports aria-expanded.
- Browser tests pass for Quick Settings controls, notification actions, confirmation keyboard behavior, calendar month/day navigation, group expansion, and reduced-motion animation suppression/restoration. Existing Explorer/Quick Settings UI regression passed.
- Native GTK/WebKit fixture ran on the unlocked Wayland session with fictional notifications. It verified native Escape routing, dialog focus/restoration, reduced-motion preference changes in both directions, fitting content sections and zero script errors. The explicit media-query listener ensures live restyling in WebKit. It changes only the fixture process's GTK preference.
- Installed only app.py, notifications.py and the rebuilt main.js/main.css bundle; backed up their previous versions in the configured OneDrive Windows 11 Desktop Backups folder. Restarted only the companion after checking Explorer had one OneDrive tab, an empty search and no transfer/dialog indicators. Reopened that tab and restored its geometry. Explorer/OneDrive support-module hashes remained unchanged. The restart also loaded the earlier Alt+Tab modifier fix.
- Installed UI: a temporary local notification verified plain text, focused Cancel, cancellation/focus restoration and retained history. Removed only that test notification. No real notifications were cleared.
- OneDrive reports up_to_date, pending 0, no issues after the backup and restart. Sign-out/login, Wi-Fi after sleep, and suspend tests remain deferred; the app lifecycle PR remains draft.

## Start search: Apps by default and app details - 2026-10-22

- Start/taskbar Search now opens on the Apps category instead of All. The other categories are one click away and keep their previous behaviour.
- For app results, the large icon in the details pane launches the app. The pane's Open button is replaced by a details list: version, publisher, install source, package and size on disk, plus the app's desktop categories. Files and Settings keep Open / Open file location.
- `app_details.py` resolves the selected app's `.desktop` file through `dpkg-query`, `flatpak info` or `snap info` in a worker thread, each with a 3-second timeout. User-local entries are labelled as local. It never reads `Exec` lines or launch arguments.
- `test_search_transfer_live.py` gained checks for the Apps default, the single app result, the details list finishing loading (`aria-busy=false`), absence of the Open button for apps, and launch by clicking the preview icon. The full test (search and every transfer case) passed under Xvfb with a private D-Bus session. An earlier run failed only in the transfer section, identically on `origin/master`, while the `~/OneDrive` FUSE mount was stale. It passed once OneDrive was remounted. `test_unified_search.py` passed (6 tests).
- A clean `origin/master` build reproduced the installed `dist/main.js` byte-for-byte before this change was built.

- Installed only `app.py`, the new `app_details.py`, and the rebuilt `dist/main.js`/`main.css`, after confirming the replaced files still matched `origin/master`. Their previous copies and a restore record are in the OneDrive backup folder `start-search-apps-20261022-091747`. Restarted only the companion, with `--quit`. The user then confirmed in the real session that Search opens on Apps, the preview icon launches the app and the details list appears.
- Caution: an automated installed check (Start `--search`, `xdotool type`, then a full AT-SPI tree walk of the companion) coincided with a GNOME Shell segfault in `libgobject` at 09:15:04. The session ended and the user signed back in. No core dump was available, so the cause is unconfirmed. Do not repeat that full AT-SPI walk against the live session; use the Xvfb fixture instead.
- Follow-up at the user's request: a single click on an app in the left results list now launches it, as in Windows 11. Hovering an app row selects it so the details pane follows the mouse, and arrow keys still move the selection. File, folder and Settings rows keep click-to-select and double-click/Enter to open. The status line reads "Click or press Enter to open" on the Apps filter. `test_search_transfer_live.py` now checks the single-click launch; the full test passed again under Xvfb.

## Fences-style desktop groups - 2026-10-22

- **What changed.** Group windows are now fences:
  - Desktop icons (X11 `text/uri-list`, as Zorin Desktop Icons offers) can be dragged in. WebKit hides drop paths from page scripts, so the WebView's GTK `drag-data-received` reads the drop.
  - Tiles can be dragged to reorder, to move between fences, or out to the desktop or other apps.
  - Fences snap to work-area edges and neighbouring fences.
  - Double-click rolls a fence up, and an optional setting expands it on hover.
  - Per-fence tint, transparency, icon size and sort.
  - Quick-hide: double-click empty desktop. Peek: Win+Shift+F. "New fence here" in the desktop menu.
  - Native GTK context menus, so menus can extend past small or rolled-up fences.
  - Real MIME and launcher icons. Launchers only run when executable, which matches desktop "Allow Launching".
- **How desktop icons are hidden.** A fenced desktop file is skipped by the desktop-icons overlay's `_drawDesktop` filter. Nothing uses `.hidden`, so Files and Explorer still list the file. The companion writes `fenced.json` with its PID. The overlay ignores the list when that process is gone or the JSON is invalid. On shutdown the companion publishes an empty list.
- **`test_fences.py` (8 tests).** Covers style sanitising, local-only URI parsing, one-fence-per-path moves, portal rejection, reordering, positioned new fences, the fenced-list scope, atomic unchanged-skip writes, sorting and snapping. It found and fixed a duplicate when one drop repeated a path.
- **`test_fences_live.py`** (Xvfb, private D-Bus, temporary HOME and config, real Hub/WebKit) passed:
  - real X drag from a stand-in desktop-icon source into a fence;
  - a WebKit tile dragged to a second fence;
  - a tile dragged out to a stand-in desktop drop target, which received the URI and un-fenced it;
  - tint, opacity and icon-size persistence, with unknown keys dropped;
  - roll-up and hover expand/collapse;
  - quick-hide and Peek in both directions;
  - a new fence at a point opening rename (this found and fixed a message race before mount);
  - delete returning icons;
  - shutdown clearing the list.
  The files were never modified.
- **`tests/gnome_desktop_menu_live.py`** (disposable headless GNOME Shell running the real Zorin desktop): the fenced fixture file was skipped while the publishing PID lived, shown again for a dead PID, and shown for invalid JSON, and the file stayed on disk. A later stage of that script, which removes adapter links and checks the fallback relaunch, timed out in this environment. The same script fails at a similar stage on the unmodified branch. `tests/test_desktop_menu.py` passed with the new "New fence here" item.
- **Companion unit suites.** 200 of 203 passed. The 3 `test_flyouts` notification failures also occur on the unmodified base branch. `test_ui.cjs` selectors were updated, but it was not run because Playwright is not installed here.


### October 26: monitor-centered taskbar and update status

- Restored native monitor-centered app placement. Private two-monitor GNOME/Wayland checks verify that adding one 48 px item grows the app area by 48 px and moves its left edge by 24 px; adding a tray item leaves the fitting app group in place. Growth, constrained scrolling space, shrinkage and non-overlap passed with four additional tray items. Extremely crowded trays remain subject to Zorin's native allocation limits.
- Update alerts rearm after a clear inventory, allowing a subsequent identical restart-required condition to notify again. Schedule status reads the saved policy without changing an unsaved form. Fourteen updater unit tests, eight GNOME setup tests and the private GTK interface test passed.
- Applied centering to the existing laptop and Dell profiles; installed only updater Python files and the matching setup defaults. The live updater window shows the daily 03:00 policy and retains its tray-only taskbar behavior. The root scheduling policy was unchanged.
- OneDrive remained active and synced; its executable and the companion app/frontend were unchanged. No sign-out, sleep or reboot testing was performed.


### October 27: Event Viewer actions on Wayland

- Right-click selects the event under the pointer; blank-area clicks clear stale selection. The keyboard context menu offers Event Properties and Copy event. Double-click/Alt+Enter opens an immutable Properties snapshot; Ctrl+C copies the selected event only while the tree is focused, preserving text-control copying.
- Six journal model/subprocess tests and the private GTK interaction suite passed. The interaction suite also passed on a private headless GNOME/Wayland compositor against both source and the installed runtime. It checks that changing selection after opening a menu cannot retarget its actions, Properties survives refresh unchanged, copying works, absent selections cannot open Properties, and existing filter/refresh/cancellation/cleanup behavior remains intact. Tests invoke GTK actions; physical mouse/key input is not injected.
- Installed only event_viewer.py through the existing compare-safe rollback manifest. OneDrive and the shared companion/frontend remain unchanged. Sign-out, sleep and reboot tests remain deferred.

## Adaptive taskbar centering - 2026-10-27

- **Problem.** The user raised display scaling to 150% and taskbar icons were clipped. With `centerMonitor`, Zorin Taskbar limits the apps group to the panel width minus twice the tray (`panel.js` allocation). At 150% the logical screen is a third narrower and the tray is relatively wider, so the apps scroll and clip. `centered` (used in #40) uses all the space beside the tray but is off the screen centre, which #41 reverted.
- **Fix.** `gnome-extension/taskbar-centering.js` checks each Zorin Taskbar panel once a second through `global.zorinTaskbar.panels`. Clipped apps (scroll adjustment larger than its page) switch that monitor to `centered`. When the allocated group would fit on the screen centre with a 24 px margin, it switches back to `centerMonitor`. A 2-second cooldown follows each switch.
  - Positions are written through Zorin Taskbar's own `panelSettings.js` module instance, so monitor IDs and its cache stay consistent.
  - It only acts while the taskbar element is Centered or Monitor Center. Vertical and dynamic-length panels are skipped.
  - The `adaptive-taskbar-center` key (default true) turns it off.
- **`tests/test_taskbar_center_state.mjs`.** Covers the decisions: clip to free space, fit with margin, no flapping at the boundary, the neighbouring-group limit, other layouts ignored, and no input mutation.
- **`tests/taskbar_center_live.py`.** Runs a private headless GNOME Shell with the real Zorin Taskbar at 1280 logical pixels, the width of a 1920 px screen at 150%, with synthetic app and tray widths:
  - few apps stay on the centre;
  - 500 px of apps beside a two-item crowded tray switch to `centered` and show every app without overlapping the tray;
  - fewer apps return to `centerMonitor` within 40 px of the screen centre and stay there;
  - with the key off, the setting is left unchanged;
  - no JS errors.
- **Other suites.** `tests/test_gnome.py` (8) and `tests/test_progress_state.mjs` pass.



### October 27: selectable Explorer address

Real WebKit tests passed against the rebuilt repository frontend and an address-only patch of the installed customized frontend. Verified full-path selection, actual clipboard contents, Ctrl+L from Search, Escape focus restoration, Enter navigation, last-breadcrumb editing, ancestor navigation and OneDrive sidebar dispatch. Applied only the guarded address patch locally through the rollback manifest; shared app/backend, OneDrive executable and other frontend content were preserved.


### October 27: display report and hotplug refresh

Six display parser/collector tests and the GTK/D-Bus fixture passed, including report clipboard contents, stale-result rejection after a monitor signal, selection retention, removal, failure/retry and cleanup. The installed helper was opened as a native Wayland window on the live session and successfully read both monitors and generated the report without configuration writes. Only display_details.py was installed through the rollback manifest; OneDrive remained synced. Sign-out and suspend/resume remain untested in this pass.


### October 27: nonblocking GNOME background window tracking

- Six tracking tests cover coalescing, closure/focus/workspace events, newer explicit snapshots, failures/retries, late shutdown replies and newly tracked windows. A private real D-Bus service delays responses while the GTK main-loop heartbeat continues; request bounding and cancellation passed.
- Disposable native Wayland windows passed all six snap layouts on both monitors, live thumbnail capture and original-geometry restoration. Alt+Tab forward/reverse, activation, Escape, live/group/minimized previews, closed-window cleanup and queued-capture lifecycle passed against source and installed runtime. These checks do not simulate sign-out or suspend.
- Installed only gnome_bridge.py through the rollback manifest. Refreshed the companion background service after confirming it had no visible windows; its app/frontend and the OneDrive executable were preserved. Foreground bridge commands/explicit refreshes remain synchronous.

### October 27: Zorin OS Update in Quick Settings

- **Quick Settings.** An Updates tile sits after Display. It opens Axentra Update and shows the last check: "Up to date", "N available", "Restart needed" or "Not checked yet". A saved tile layout gains the tile once; removing it in Edit quick settings sticks. When updates or a restart are waiting, the tile and the footer Settings gear show a dot, and the gear opens Settings → Windows Update.
- **Settings → Windows Update.** The page shows the update count, security count and last check time, with a primary button that opens Axentra Update.
- **Tray icon.** Axentra Update keeps running for notifications and scheduled runs. Its tray icon is Passive (hidden) unless "Show a separate update icon in the tray" is ticked. The agent writes `~/.config/zorin11-hub/update-status.json` after each inventory scan.
- **Tests.**
  - `test_flyouts.ControlTests` (6) pass, including tile migration and defensive status parsing.
  - `test_quick_hardware_live.py` passes with 9 tiles.
  - `test_flyouts.NotificationTests` reads the live notification service and fails on unmodified master as well.
- **Live check.** On the installed session, the Axentra Update StatusNotifierItem reports `Passive` and the status file was written on restart.

## Save current layout on Wayland (2026-10-28)

- Added named whole-desktop layouts in Task View’s Saved groups, with monitor-relative geometry, maximized/fullscreen state and missing-monitor fallback. Legacy Snap Groups remain supported.
- Nine focused model tests cover identity matching, private recipe persistence, validation, monitor reorder/scaling and disconnected-monitor fallback. The isolated GTK dialog fixture covers the actual Save button, blank-name rejection, persistence and cancellation.
- The live Wayland fixture uses three disposable native apps across both monitors. It verifies native desktop IDs despite changed class strings, reuse without duplicate launches, unaffected unrelated windows, save/move/restore geometry and maximized/fullscreen restoration. It also runs against the installed runtime. No real documents are opened or modified by this fixture.
- OneDrive sync and protected Explorer/frontend files are checked separately. Sign-out, suspend/resume and reboot tests remain deferred. Reopening specific documents after logout is outside this feature’s scope.

## Optional sign-in layout restore (2026-10-29)

- Added one persisted opt-in selection on saved layout cards, cleared when the chosen layout is removed. Session-manager identity and a private runtime marker prevent repeated restoration on companion restart, including when the feature was disabled at the beginning of the login.
- Four focused tests verify selection persistence/deletion, atomic once-per-session claiming, delayed scheduling, locked/busy behavior and disabling. The isolated GTK fixture toggles the actual checkbox both ways. A live fixture invokes the startup controller against disposable Wayland windows, with real placement and completion notification routing; the delay is bypassed only in that fixture.
- Actual sign-out/sign-in and sleep tests remain deferred. Existing Explorer windows are not interrupted for reloading installed Python helpers. OneDrive startup configuration and executable remain unchanged.

## Desktop icon Rename (2026-10-29)

- Zorin deliberately suppresses Rename on trusted desktop launchers. The per-user adapter now exposes that action and F2, with a dedicated displayed-name editor that preserves launch command, icon and executable mode. Blank/slash/newline names and symlinks are rejected; writes use an etag to detect intervening changes. Localized Name fields are updated too. Vendor files and OneDrive remain untouched.
- The isolated GTK menu test covers trusted/special icon eligibility, styled Rename action routing, the real dialog, persisted labels/localizations, invalid input and command/icon/mode preservation. Existing desktop menu tests pass. The installed icon process was reloaded without restarting GNOME, Explorer or OneDrive.
- The broader disposable-GNOME lifecycle test passed its initial render/menu/icon checks but timed out in the existing missing-adapter-links recovery section (line 197). That fallback lifecycle check is not reported as passing. No sign-out or sleep was performed.

## Glass-style desktop menus (2026-10-29)

- Desktop and icon context menus now use an Explorer-inspired charcoal tint, restrained gradient, soft rim/shadow, rounded hover highlights and muted separators. GTK3 does not support CSS backdrop blur; this is a glass-style finish, not a compositor blur effect.
- Existing GTK action/rename tests pass with the new stylesheet. Rendered preview inspected; theme-provided separator borders explicitly suppressed. Applied by reloading only the desktop icon process; Explorer and OneDrive untouched.

## Saved layout keyboard and visual polish (2026-10-29)

- Saved groups now filters by layout/app name, supports Ctrl+F, and treats Escape as cancel-name-edit → clear-search → close. Canceling an edited name before focus-out prevents unintended persistence. Successful renames refresh the search terms immediately. Cards use the restrained glass-style palette with explicit keyboard focus outlines.
- Extended GTK fixture passed against source and installed runtime: search/no results, actual manager key routing, cancel then focus-out preservation, rename/search refresh, startup toggle and save dialog. CSS loaded successfully and a rendered preview was inspected. Reloaded the companion only after verifying no visible companion windows; opened Saved groups locally.
- OneDrive reports synced and its executable plus Explorer/frontend hashes are unchanged. Sign-out, sleep and reboot testing remain deferred.

## Tray drawer (2026-10-29)

- `gnome-extension/tray-drawer.js` folds every icon in each Zorin Taskbar right box behind an arrow button placed last in that box; Quick Settings and the clock are separate taskbar elements and stay visible. Without Zorin Taskbar, GNOME's own `quickSettings` and `dateMenu` are skipped. The `tray-drawer` key (default true) turns it off; Settings › Personalization shows a switch once the installed schema has the key.
- **`tests/tray_drawer_live.py`** runs a private headless GNOME Shell with the real Zorin Taskbar and stand-in tray buttons, and clicks with a virtual pointer. It passed: icons fold and the tray narrows; clicking the arrow shows them all; an icon added while open shows and the arrow stays last; the drawer folds after the pointer leaves; an icon that hides or shows itself while folded keeps that choice; the arrow hides with nothing to fold; `tray-drawer=false` puts every icon back. No `JS ERROR` in the shell log. Folded and open screenshots were inspected.
- The companion's `extension_settings` helper read and wrote the key against a compiled copy of the schema; `apply_start_button` now uses the same helper. A rebuild of master's sources reproduced the committed `dist/main.js` before the change.
- Needs one sign-out to load on the real desktop.

## Display-only layouts and static window appearance (2026-10-30)

- Save dialog now offers individual displays. Display-only restore filters same-app candidates to that screen, matches nearby positions first, and reports a disconnected target display instead of moving laptop windows. All restored normal frames are clamped to the target work area.
- GTK save-dialog test covers selecting and persisting display scope. Model tests cover present/missing-monitor containment, and a restore test verifies a laptop browser is not borrowed for an external-screen recipe. The live native Wayland fixture checks display-only restoration with other-display windows unchanged. One initial legacy placement attempt was constrained by the compositor; the diagnostic rerun passed.
- Diagnosed a real oversized Brave frame beginning 17 pixels above the laptop work area; fitted only that frame to the laptop, leaving the four external-screen YouTube windows unchanged. Disabled the separately installed global Window Glass extension (90% active/85% inactive) and saved 100%/100%, no-blur settings; no app code was replaced.
- Sign-out and sleep testing remain deferred.

## GNOME Files Copy full path (2026-10-30)

- Independent Nautilus 4 MenuProvider adds selected-file and folder-background copy-path actions, preserving plain local paths and remote URIs. No file contents or sync operations are accessed. GNOME installer and selective backup include the new extension.
- Isolated GTK4/Nautilus fixture activates real menu items and reads the clipboard back, covering multiple files, spaces, Unicode, background folders and remote URIs. Installed locally and gracefully restarted Files, reopening its prior folder. The CloudDrive extension and OneDrive executable hashes are unchanged; OneDrive reports synced.

## Session reliability audit (2026-10-30)

- Found that the installed 2026-10-20 logout cleanup helper/service were absent from the repository installer. Added the helper and service generation, enablement and removal to GNOME installation. Added an active-session guard so maintenance stops cannot close apps. Current OneDrive daemon remains excluded.
- Three tests cover real disposable exact-executable cleanup, unrelated-process preservation, active/unknown-session skipping, logout states and unit/sync-daemon constraints. Installed helper skips safely during the current active session. Existing cleanup service remains active; no apps were terminated during local installation.
- Existing logs show s2idle exit at 15:10:36, NetworkManager wake at 15:10:37, policy auto-activation at 15:10:47 and successful Wi-Fi activation at 15:10:48. This is evidence of automatic Wi-Fi recovery for that one cycle, not universal suspend reliability.
- Current read-only snapshot: Wayland session, two logical monitors, NVIDIA query succeeds, network connected/full, OneDrive mounted/up_to_date with zero pending/upload/download counts. Snapshot stored locally under ~/.local/state/zorin11-audit/2026-10-30.
- Only a two-window layout named test is saved, with automatic restoration disabled. Actual sign-out/sign-in cleanup and visible dual-monitor wake behavior still require user testing; no new suspend or sign-out was triggered.

## YubiKey touch in GNOME's keyring prompt (2026-11-11)

- At the 2026-11-11 sign-in an app reached the keyring before the YubiKey unlock, so GNOME showed its own "Default keyring" password prompt, which couldn't take the key. The YubiKey went in about 45 s after sign-in, and the unlock script's own dialog appeared about 25 s late while the session bus was busy.
- The zorin11 extension now attaches to every keyring prompt as GNOME builds it (`Shell.KeyringPrompt.set_password_actor`; the prompter's `prompting` change comes before the prompt exists). For a keyring set up for YubiKey unlock, it shows a touch hint and runs `keyring_unlock.py password`. A touch fills the password and completes the prompt. The sign-in `unlock` now opens the same GNOME prompt through the Secret Service. It falls back to its own dialogs when the extension doesn't answer the `yubikey-prompt` bridge call.
- `tests/yubikey_prompt_live.py` runs a private headless GNOME 46 Shell with a private gnome-keyring-daemon and a stand-in key. It covers these cases:
  - An app's prompt filled after a touch, with the second keyring opened too.
  - A keyring that isn't set up left to typing.
  - A stale saved password tried once, with no loop.
  - Closing the prompt while waiting for the key stops the helper.
  - The sign-in unlock: one prompt, one touch, both keyrings open.
- The test fails without the extension hook. `tests/test_yubikey.py` (17 tests) covers prompt-to-keyring mapping and the helper's output. gnome-keyring-daemon 46 aborts (`perform_next_unlock: assertion failed`) when Unlock follows Lock immediately, so the test pauses after locking. The real sign-in never locks first.
- A real sign-in with the YubiKey is still to be checked after the sign-out that loads the extension change.


## YubiKey touch at the login and lock screens (2026-11-12)

- `pam_install.py login on` puts the same `auth sufficient pam_u2f.so` line above `@include common-auth` in /etc/pam.d/gdm-password. That file serves the login screen and the lock screen. It also turns GDM auto-login off, with a marker so `login off` turns it back on only if it was on before. `uninstall` undoes this too.
- Dry run on copies of the real gdm-password and custom.conf: the diff is the two marked lines in each, and `login off` restores both byte for byte. `tests/test_yubikey.py` is 21 tests.
- The patched gdm-password stack, run as the user with `pam_start_confdir` and the real YubiKey plugged in (no touch): GDM gets "Please touch the device." at 0.2 s; after about 29 s with no touch it asks "Password:", so the password still works. A touch on the same line is what sudo uses. A real touch at the login screen is still to be checked after the sudo step and a sign-out.
- Sign-in by touch gives gnome-keyring no password, so the keyrings still open with a second touch in GNOME's prompt (2026-11-11 entry).
## Explorer folder search with wildcards (2026-11-18)

- Reported: typing `*.mrimgx` on a mounted NTFS drive showed "No items match your search" although four such files existed. The box did a literal substring match on the current folder only, so `*` never matched and subfolders were never searched.
- `explorer.search` walks the folder breadth-first on a worker without following symlinked folders, matches `*`/`?` like Windows (brackets literal) or a case-insensitive substring, honors the hidden-items setting, can be cancelled by a newer request, and reports when it stops at its time, entry or result limit. The frontend keeps instant local filtering, sends `file-search` after 350 ms, shows each result's folder, and reloads the folder when the box is cleared. Folder-change refreshes no longer replace visible results.
- `test_explorer.py` covers wildcards, case, hidden items, bracket names, a symlink loop, limits, cancellation and empty queries; `test_explorer_ui.cjs` covers wildcard filtering, the `file-search` request, result folders and clearing. Against the real WD_Black drive (about 1.03 million entries) `*.mrimgx` found the three visible images in about 12 s warm; the copy in `.Trash-1000` appears only with hidden items shown.

- Installed live as a guarded patch of the installed `app.py`, `explorer.py`, `dist/main.js` and `dist/main.css`, because the installed bundle carries unmerged local changes not reproducible from any branch. Every anchor had to match exactly once; the staged copy passed `py_compile`, `node --check` and `test_explorer_ui.cjs` before install. Originals are in OneDrive `Windows 11 Desktop Backups/explorer-wildcard-search-20261118-085920` with `restore.json`/`RESTORE.txt`. The companion was restarted (no sign-out) and Explorer reopened at the drive; typing in the live window is left to the user.

## Companion review on Zorin 18.2 (2026-12-19)

- The Explorer browser test intercepts file commands on a synthetic listing. A hidden or removed selection produces no cut or trash request. Enter on Preview keeps the file closed. The WebKit fixture verifies nested Unicode search, Ctrl+F, Escape and real clipboard transfers with disposable files. Python tests also cover cancellation inside a flat folder, delayed commands and monitor refreshes during search.
- The Windows 11 Start fixture checks a sparse named tab and preserves multi-page controls. Its rename check waits for the rendered button before clicking it. At 832 × 864 with seven sample pins and six columns, the default grid used 168 instead of 228 logical pixels.
- Run `python3 companion/test_snap_picker_live.py` for the GTK picker test. Xvfb covers keyboard focus, overlay shaping, zone dimensions and cleanup with a simulated target. Physical mixed-scale displays and XWayland stacking still need a check.
- With Quick Settings hidden on GNOME, 15 simulated four-second timer callbacks scheduled no hardware read. The Xfce fixture checks continued panel refreshes. Separate private D-Bus fixtures cover the Quick Settings and Settings controls. These checks do not measure battery use.

### Update recovery and display tests

- The 93 project tests and 257 companion tests passed across the Xfce and GNOME profiles. Five GNOME target tests and the native Wayland child test ran separately from the Xfce profile. Five JavaScript checks and five browser suites passed. A fresh WebKit bundle build reproduced both tracked assets.
- The scheduler tests inject write, reload and activation failures, simulate a failed rollback, check independent active/enabled flags and reject changes while an update owns the lock. The private GTK fixture verifies the next systemd check, cancellation and a separate incomplete-recovery dialog.
- A disposable QEMU guest with systemd 255 ran the repository scheduler against real guest unit files and a harmless service. Failed writes, reloads and activations restored the previous files and timer state on first setup and from System managed and Daily. No package manager or host update job ran in these tests.
- Run `ZORIN11_TEST_FRACTIONAL=mixed python3 tests/gnome_live.py` for private 125% and 100% displays, or use `ZORIN11_TEST_FRACTIONAL=1` for 125% and 150%. Both passed with secondary-panel Start and Search, keyboard placement on the primary display, Settings, Task View, native Wayland windows and a thumbnail capture. The extra panel command exists only in the test session’s copy of the extension.
- The Explorer browser test checks 20 logical pixels at 100%, 125%, 150% and 200%, then returns to 100%. A separate GTK check measured centered Task View previews for one and two visible windows and restored the four-column grid after clearing the filter.
- Physical monitor wake, unplugging cables, live package installation, power loss during a save and cloud sharing permissions remain untested.

## Shortcut clashes, shell theme changes and app search (2026-12-23)

- `tests/shortcut_clash_live.py` (private headless GNOME Shell) presses Win+S and Win+I across six extension reloads, checks both Zorin keys return when the theme is turned off and that a moved key is kept, reads the taskbar's right-click menu, and switches dark/light and high contrast. The previous release fails seven of its ten checks.
- `test_center_ui.cjs` opens other Settings pages after Personalization and counts leftover rows.
- `test_unified_search.py` covers app keywords and the system name of a personally renamed app.

## Final audit fixes (2026-12-23)

- Every finding of the December 22 audit was reproduced on the earlier version where possible, fixed, and tested again: Alt+Tab, Task View, Snap Layouts at 200%, Settings without Bluetooth or 3D graphics, short searches, folder moves, undo, the start-up switch, YubiKey updates and the Snipping Tool.
- `test_search_window_live.py` opens Search with recent apps. Without them it missed that Search opened as an empty window.
- `tests/shortcut_clash_live.py` uses GNOME's standard mode and dconf, so its result doesn't depend on who runs it.
- Install, update and undo ran with the real commands in a private GNOME Shell with two displays, from a fresh system, the published version and two versions in a row. Only the test user's own changes were left after undo.
- GNOME Shell can lock up when a setting changes at the moment it frees old settings objects (its main thread waits for dconf, and dconf's thread waits for GJS). Undo set this off in 2 of 32 runs, because it changed settings about 10 seconds after switching the extensions off, when the Shell cleans up after them. Undo now waits 12 seconds first, and changes each program's settings in one step. The next 32 runs had no lock-up.
- `ZORIN11_TEST_HOVER_SCALE=200` covers Snap Layouts from the maximize button at 200%, which never opened before.
- Not tested: a real YubiKey, a PC without Bluetooth or 3D graphics, a wireless mouse, and a drive that refuses folder renames. All were simulated.
