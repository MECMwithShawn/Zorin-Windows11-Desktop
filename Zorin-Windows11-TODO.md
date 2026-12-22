# Windows 11 Desktop Parity - TODO

Target: Zorin OS 18.1 GNOME 46 (default), with Lite/Xfce 4.20 retained. Extend the existing Python/GTK3/WebKit/React companion. Existing Xfce-only validations below do not imply GNOME parity.

Source of truth: [PARITY.md](PARITY.md). Refer to [VALIDATION.md](VALIDATION.md) before modifying tested behavior.

## P0 - Highest-impact desktop improvements
- [x] Taskbar: live grouped hover thumbnails, per-window Close, minimized/icon fallbacks and scrollable overflow. Includes launcher-less app grouping; verified on Xfwm, Compiz and the installed desktop on 2026-10-18.
- [x] GNOME taskbar: native per-app notification badges and app-reported progress indicators, with partial updates, visibility controls and sender-exit cleanup. Native protocol fixture, taskbar rebuilds, disable/enable and desktop-strip hover/click verified 2026-10-19. New extension code loads at the next sign-in.
- [ ] Xfce taskbar: per-app badges and progress indicators when real application state is available.
- [x] Taskbar: Snap Group cards with live layout previews; restore grouped positions and minimized members together; remove stale/closed members.
- [x] Window switching: native GTK Alt+Tab chooser with individual windows and Snap Groups, live mosaics, combined MRU, forward/reverse cycling, release-to-select and Escape. Xfce shortcuts work on Xfwm and Compiz; verified 2026-10-18.
- [x] Wayland background window tracking: asynchronous, bounded requests with stale-response rejection, shutdown cancellation and safe tracking of newly opened group members. Delayed real D-Bus and native snapping/Alt+Tab checks passed 2026-10-27.
- [x] Wayland Alt+Tab preview lifecycle: sample only visible/nonminimized clients, discard stale results, skip obsolete queued captures, retain minimized previews and reject oversized images. Native Wayland client/GTK fixtures passed against source and installed runtime 2026-10-21; physical Alt-key state is controlled inside the fixture.
- [x] Start: app folders with drag/drop creation, persistent ordering, rename, keyboard-accessible move controls and ungrouping. Shared GNOME/Xfce interface; verified 2026-10-19.
- [x] Start: optional recommended/recent documents from existing local desktop history, respecting search scopes, private entries and exclusions. Verified 2026-10-19.
- [x] Start: selectable layout (Settings → Search & Start) with a Windows 7 two-column menu: pinned/frequent programs, All Programs categories, bottom search, places column and Shut down split button. Xvfb/WebKit tests passed against source and installed runtime 2026-10-22.
- [x] Start: Windows 10 layout with rail, Most used, A–Z list with letter jump, and pinned tiles resizable to small/medium/wide/large (saved per app). Xvfb/WebKit tests passed against source and installed runtime 2026-10-22. No live tile content.
- [x] Start: Modern layout (Start11's two-column style in a dark, square Windows 10 skin) with Pinned/All apps tabs. Xvfb/WebKit tests passed against source and installed runtime 2026-10-22.
- [x] Start: Windows 11 enhancements: named pin tabs, paged Pinned grid, 6/7/8 columns, More pins/Default/More recommendations, Show Recommended toggle. Xvfb/WebKit tests passed against source and installed runtime 2026-10-22.
- [x] Start: App style with tabs, Launcher and Full screen layouts (Start11 v2 designs). Xvfb/WebKit tests passed against source and installed runtime 2026-10-22.
- [x] Start: shared appearance: transparency, corner shape and GNOME taskbar Start button image (bundled or custom), applied live through the extension's `start-button` key. WebKit, unit and headless GNOME Shell tests passed 2026-10-22; the extension change loads at the next sign-in.
- [x] Search: unified apps, scoped local filenames/folders and settings search with previews, filters and keyboard navigation. Verified 2026-10-19.
- [x] Search: configurable folders and exclusions through Search & Start settings. Verified 2026-10-19.
- [ ] Search: optional content indexing beyond bounded filename search.
- [ ] Perform Windows 11 screenshot-based visual comparisons at matched scale for taskbar, Start, flyouts and window chrome.

## P1 - Window management and Explorer
- [x] Add maximize-hover Snap Layouts for Brave on Wayland through its accessibility controls.
- [x] Extend exact maximize-hover detection to GTK4 Files, Calculator and native GNOME Settings, plus the Chrome Flatpak. Add the shared Customize toggle.
- [ ] Assess caption controls in other apps. Win+Z is available across window types.
- [x] Companion Snap Layouts: native GNOME caption targeting, duplicate-title handling, right-click and Down/Shift+F10 access on Maximize. Live Wayland/WebKit fixtures and installed runtime passed 2026-10-21; arbitrary desktop keyboard injection remains unverified.
- [x] Persist Snap Group app/layout recipes across restarts; on-demand relaunch, rename/remove and monitor scaling.
- [x] Style the native top-edge snap bar on Zorin GNOME, with a toggle in Settings → System → Multitasking.
- [x] Suggest open windows for the remaining zones after a top-edge drag snap.
- [x] Restore live drag-created Snap Groups from a native Zorin taskbar preview card.
- [ ] Assess free-form zone editing in the companion's Win+Z picker.
- [x] Task View: workspace thumbnails plus create, rename and remove desktop actions. Verified 2026-10-18.
- [x] Task View/Snap Layouts keyboard polish: Escape cancels a desktop rename before focus-out saves it, clears search before closing, Ctrl+F selects search, explicit search accessibility label, enabled-zone number shortcuts and outline cleanup. Native Wayland-session fixtures passed against source and installed runtime 2026-10-21.
- [x] Task View/Snap Assist: bounded live refresh of visible cards, native Wayland frame updates, hidden/minimized filtering and stale-result rejection across rebuild/close. Installed runtime verified 2026-10-21; compositor-throttled applications retain their latest frame.
- [x] Task View: reorder desktops and choose separate desktop wallpapers. Drag or Move left/right; local JPEG/PNG per desktop; shared Spotlight fallback. Verified 2026-10-18 on Xfwm and Compiz.
- [x] Desktop switching: native Compiz slides, individual-picture crossfades, three speeds and reduced-motion controls. Standard Xfwm retains instant switching. Verified 2026-10-18.
- [x] Task View: display Snap Groups and per-workspace previews. Includes drag/Move to, cross-desktop search and Win+Ctrl desktop shortcuts; verified on Xfwm and Compiz.
- [x] Explorer: read-only image/text preview pane with allowlisted content, file/pixel limits, timed decoding and stale-selection rejection. Verified 2026-10-19.
- [x] Explorer: persistent photo cache and low-priority local-library scans. Background FUSE/network reads are excluded after suspend testing; OneDrive thumbnails remain on demand. Verified 2026-10-20.
- [x] Explorer: actual image thumbnails in Large icons and Details, lazy viewport loading, bounded decoding/cache, orientation correction and fallback icons. OneDrive navigation retained; verified 2026-10-20.
- [x] Explorer: Windows-style context menus, Rename, Properties, Copy as path and drive details.
- [x] Explorer: copy/move progress, pause/resume/cancel, Replace/Skip/Keep both, folder merge, apply-to-remaining choices and per-item error/retry dialogs. Verified 2026-10-19.
- [x] Start/search: real installed desktop-entry actions; Explorer New window/This PC also appear in the native GNOME taskbar menu.
- [ ] Expand app-specific recent-file jump lists where supported.

## P2 - System appearance and utilities
- [ ] Match corner radii, caption spacing, shadows, controls and hover states across supported window managers.
- [ ] Acrylic/Mica-inspired translucent surfaces with solid/reduced-effects fallback and reasonable GPU use.
- [ ] Validate GTK3, GTK4/libadwaita, Qt, Electron and Flatpak differences; avoid fragile global overrides.
- [ ] Improve live notification actions and animations while respecting DND and logging preferences.
- [x] Notification text normalization, keyboard-focused Clear all confirmation, Escape cancellation/focus restoration, accessible group expansion and live reduced motion. Native Wayland/WebKit and installed UI verified 2026-10-21.
- [x] Quick Settings: supported battery saver with previous-mode restoration, GNOME airplane mode, connected/paired Bluetooth controls and reported device battery. Shared Settings controls and unavailable/hardware-lock states; verified 2026-10-19. AirPods stayed connected during live discovery/cleanup. Searchable pairing groups duplicate names, preserves address selection, handles confirmation/PINs and stops scanning after one minute; new physical pairing through this picker remains pending.
- [x] GNOME clock and avatar with native unlock. Private Wayland tests verify immediate lock notifications and one desktop launch per unlock.
- [ ] Assess clock and avatar presentation for Xfce while preserving native authentication.
- [x] GNOME Task Manager: Mission Center, expandable application groups, program icons, merged usage and supported GPU graphs. Intel and NVIDIA RTX 4090 laptop telemetry verified in Mission Center after the local NVIDIA driver reboot.
- [x] GNOME Device Manager: expandable hardware categories/icons, driver and ID search, Properties/copy details and manual refresh. Read-only PCI/USB, disks and input endpoints; verified locally on 2026-10-20.
- [x] GNOME Event Viewer: Application/System/Kernel journal sources, time/severity filters, loaded-event search, details, Copy event, refresh and optional five-second auto-refresh. Native GTK and installed GNOME/X11 tests passed 2026-10-20.
- [x] Event Viewer interaction polish: right-click actions, double-click/Alt+Enter Properties and tree-scoped Ctrl+C; preserve event identity during auto-refresh. Native Wayland and GTK tests passed 2026-10-27.
- [ ] Device driver-management actions and Disk Management; Task Manager includes Mission Center's Services view.
- [ ] Polish cursor, emoji input, scaling, accessibility, keyboard navigation and reduced-motion behavior.
- [ ] Evaluate per-monitor taskbars, wallpapers, snapping and mixed-DPI layouts. Confirm physical output on each screen: laptop 125% / Dell 100% fails with external cropping on the tested Intel/NVIDIA X11 output-sink configuration; the user confirmed improved scaling on Wayland and the prior native snapping/preview checks passed; broader mixed-DPI hardware coverage remains pending.
- [x] Retain existing 4K Spotlight/Bing rotation and Zorin wallpaper catalog; restore Personalize/Background entry points. Verified 2026-10-20.

## Premium Visual Fidelity - rendering and polish
- [x] Extend the dark palette to native GTK3 controls/dialogs; match Explorer dialog footers, active/inactive borders and all-edge/corner resizing in Explorer/Settings. Other toolkits still need app-specific work.
- [x] GNOME Advanced display detects current/preferred resolution, refresh, active scale, rotation and reported panel size/current-mode DPI without changing modes. Optional GPU inventory and OpenGL diagnostic-client renderer are shown; compositor GPU identification remains separate.
- [ ] Verify native-resolution rendering at 1080p, 1440p and 4K, including 100%, 125%, 150% and 200% scaling where supported; document Xfce/X11 fractional-scaling limits.
- [ ] Eliminate blurry text and bitmap upscaling in the companion; ensure appropriate WebKit device scale and consistent font hinting/antialiasing.
- [ ] Standardize Segoe UI Variable where locally available and license-permitted, with Selawik fallback; tune weights, line heights and baseline alignment.
- [ ] Render Fluent vector icons or multi-resolution assets at intended pixel sizes and test HiDPI tray, taskbar and Explorer icons.
- [ ] Establish design tokens for radii, spacing, shadows, colors, translucency and accent states across Start, Settings, Explorer and flyouts.
- [ ] Offer GPU-friendly Acrylic/Mica-inspired effects with graceful fallback, reduced-motion support and no sensitive-content capture.
- [ ] Refine window transitions, hover and focus animations for consistent pacing without introducing input lag or tearing.
- [ ] Ensure Spotlight/Bing wallpaper downloads match the target monitor aspect ratio and available native resolution while preserving cached originals.
- [ ] Produce matched Windows 11/Zorin screenshot comparisons at identical resolution and UI scale; record visual defects as reproducible issues.
- [ ] Profile CPU/GPU use, memory, idle activity, frame pacing and launch latency on real hardware before enabling effects by default.
- [ ] Maintain exact restore/rollback coverage for every new rendering or appearance setting.

## Validation and release requirements
- [ ] Define screenshots, geometry, interaction states and keyboard accessibility acceptance criteria before implementation.
- [ ] Verify fresh install, upgrade, rollback and user-setting preservation on isolated X11/Xephyr sessions.
- [ ] Verify Xfwm and optional Compiz separately with fail-safe window-manager recovery.
- [ ] Test actual laptop battery, backlight, touchpad, scaling, suspend and external displays.
- [ ] Preserve private Windows assets/fonts locally; never commit proprietary exports, credentials or recovery manifests.
- [ ] Make no changes to bootloader, partitions, GPU drivers, disk layout or unrelated fixes.
- [ ] Update PARITY.md, VALIDATION.md and README.md after each verified milestone.

**Definition of done:** a stable, reversible, reproducible Windows 11-like Linux desktop. Exact third-party app parity and Windows API compatibility are out of scope.

- [x] Playback EQ presets in Sound and Quick Settings with persistent PipeWire service, Off restoration and measured audio-response tests.


## Update recovery and shared fixes - 2026-10-20
- [x] Verified dated desktop snapshots in a user-selected destination, including current GNOME layout, wallpaper/EQ preferences, account photo and installed runtime; mount guarding and selective restore notes.
- [x] Consolidate AccountsService account-photo refresh, Custom EQ/live preview, System EQ menu and modern HEIC decoder fixes from the related chats.
- [x] Optional APT pre-update snapshots and deferred, compatibility-gated repair of missing desktop files/reset layout settings. OneDrive failure postpones updates; arbitrary app updates and major GNOME changes still require separate handling.
- [x] Desktop icons survive an incomplete desktop-menu adapter (falls back to Zorin's desktop at sign-in and relaunch); package restore tests no longer touch the live desktop menu or SnippingTool shortcuts.

- [x] Saved layouts across monitors, optional once-per-GNOME-login restoration, name/app search, Ctrl+F and Escape cancellation, glass-style cards. Local GTK/controller/Wayland fixtures verified; actual sign-out remains deferred.
- [x] Trusted desktop shortcut Rename/F2 and glass-style icon menus. User confirmed the live menu and finish; launcher commands/icons remain intact.

- [x] Consolidate installed logout cleanup into GNOME installer, protect current OneDrive sync daemon, and skip cleanup on maintenance stops during active sessions. Disposable process tests pass (2026-10-30).
- [x] Verify automatic Wi-Fi reconnection in one recorded sleep/wake cycle (2026-10-30: connected approximately 12 seconds after resume). Broader physical monitor, repeated sleep and sign-out checks remain pending.

## Wayland audit follow-ups - 2026-11-15
- [x] Keep display-only recipes separate, recover a newly launched window from the primary display, and preserve window lifecycle events used by the switcher and previews.
- [x] Fix initial popup placement and prevent adaptive centering from overriding other taskbar effects. Verify native Always on Top and preserve it through update repair.
- [x] Verify Wi-Fi reconnection in two more recorded sleep/wake cycles (about 11–12 seconds). No new suspend or logout was triggered.
- [ ] On physical laptop + Dell: verify mixed scaling, pointer boundaries, taskbar on both displays, saved display-only layout, and monitor wake after sleep.
- [ ] During a planned sign-out: test opted-in layout restore once, legacy player cleanup, OneDrive survival and the latest lock screen.
- [x] Verify repeated lock/unlock, immediate lock signals and slow extension startup in a private Shell.
- [ ] Track GNOME session crashes in internal issue #96. Distinguish accessibility bridge stacks from other Shell failures.
- [x] Add keyboard activation, accessible names and visible focus to the custom GNOME taskbar buttons.
- [x] Apply High Contrast and Reduced Motion across companion and taskbar surfaces. Verify 125% and 150% display readout and Wayland window geometry on virtual displays.
- [x] Compare native Wayland and XWayland at 125% and 150% on the physical laptop. Preserve app backend selection through the companion’s launch paths.
- [ ] Compare rendering on the physical Dell and verify Brave’s opt-in launcher on the next normal sign-in.
