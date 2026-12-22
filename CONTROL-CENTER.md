# Settings and desktop tools

On Zorin GNOME, open **Start → Settings**. Settings now hosts the former Control Center tools in the same window. Older launcher IDs and commands such as `ax_center.py reliability` still open the corresponding page. The compatibility launcher stays hidden from the app list.

Use **Ctrl+F** to find a setting by name or task. Select a result, then use the breadcrumb links to move up a level. **Alt+Left** clears the search or returns to the previous page. Select the star beside a page title to add or remove a favorite on Home. **Clear recent** clears the five most recently visited pages and keeps favorites.

Settings stores only page identifiers in `~/.config/zorin11-hub/settings-navigation.json`. Search terms, filenames and event details stay out of this file. Pausing desktop history hides recent pages and pauses recording.

The GNOME installer includes the companion, native tools and compiled interface. Review `python3 setup.py preview` before installing over a customized desktop. Keep a backup of any personalized runtime. Sign out and back in after upgrading to reload desktop integration.

## Midnight Acrylic

On Zorin GNOME, **Personalization → Colors and materials → Desktop surfaces** has two independent switches. **Midnight Acrylic in advanced Settings panels** applies the muted blue Settings palette and colored line icons to the embedded tools. **Midnight Acrylic on desktop** uses the Settings finish on Start, Search, File Explorer, Snap Layouts, Snap Assist, saved groups, Task View, the window switcher, Quick Settings, Notifications and Calendar. These surfaces can reuse the blurred wallpaper when desktop glass is available. Desktop utilities such as Event Viewer, Device Manager, the equalizer and Bluetooth pairing use the same slate tones as the taskbar, menus and volume and brightness indicators. Desktop groups keep their chosen fill colors.

Choose **Apply surfaces and schedule** to save. Open companion windows update in place. Reopen a desktop context menu to see its new appearance. To return to the previous desktop finish while keeping the advanced panels blue, switch off only **Midnight Acrylic on desktop**. Existing profiles with Midnight Acrylic turned off start with both switches off.

The artwork is local. Your wallpaper, pins, shortcuts, screen layout, sign-in screen and other applications keep their own settings. High contrast uses native colors and symbolic icons. Earlier icon preferences stay in your profile and do not change the Settings icons. For a plainer background, turn on **Use custom surfaces**, choose **Solid** and apply. In dark mode the GNOME Files window uses the same colors; reopen Files to see a change. Adjust Start transparency and corners in Start settings without changing other surfaces.

## Home and diagnostics

**Home** shows your account picture, wallpaper thumbnail, computer name and model. **Device information** opens the About page in Settings. If a picture is unavailable, the controls remain usable with a placeholder. Select **System health** on Home to open Diagnostics. Expand **System health** there to see each result. The list always covers restart status and system disk space. It includes security updates when the APT inventory is less than 24 hours old and desktop repair when a pre-update record is available. Select a warning to open the relevant settings. **Diagnostics → Performance and hardware** shows available sensor readings and startup times. Live performance refreshes every four seconds while visible. A sleeping or unsupported GPU can show **N/A**.

Under **Maintenance**, select a row title or arrow to open the page. **Create restore point** starts a snapshot in your configured destination or asks for a folder on first use. **Check for updates** asks before contacting supported sources and installs nothing. The date on the Software Update row refers to the last recorded APT inventory.

## Find the right tool

| Page | What you can do |
| --- | --- |
| Home | Inspect CPU, memory, storage and supported GPU readings. System health summarizes available maintenance checks. It cannot certify hardware health or cloud synchronization. |
| Recovery | Make a restore point, verify an archive, compare settings, restore a selected group, inspect extensions or pause user extensions for troubleshooting. |
| Diagnostics → Reliability Monitor | Select a day or event type to inspect changes and errors over seven days. Expand an entry for context, then follow the review link. The monitor reads up to 250 errors per journal and separately checks up to 32 GNOME Shell crashes for the current user. It distinguishes recognized GNOME sessions from other Shell processes and counts duplicate journal records once. Stack signatures can guide investigation but cannot establish a cause. |
| Personalization → Desktop profiles | Preview a preset and optional saved layout. Review skipped controls and confirm. Use **Preview undo** to restore owned settings that still match. |
| System → Display → Display tools | View monitor geometry, open the native editor and color profiles, adjust supported backlights, choose a keyboard Start target, configure per-display taskbars and rescue windows. |
| PowerToys → File tools | Open **Explorer → More options → Open dual-pane file tools** to work in the current folder. Use **Ctrl+L** for the location and **Space** for preview. |
| PowerToys → Desktop utilities | Open a command palette, temporary clipboard history, portal color picker, logical pixel ruler, pointer settings, SnippingTool text capture or recording. Assign shortcuts individually. |
| Personalization → Colors and materials | Preview accent, material, corners, menus and transitions. Configure wallpaper color, motion, alerts, sounds and volume or brightness overlays. |
| Software Update → Update management | Review APT, firmware, Flatpak, Snap, GNOME extensions and the desktop project. See restart indicators, backup protection, update history and GNOME compatibility. |
| Privacy & security → Permissions and security | Inspect PipeWire activity, application permissions, UFW, visible disk encryption layers, security keys, direct face login rules and recent authentication or USB events. Settings actions open native applications. |

## Recovery and privacy

A backup contains installed desktop files and selected preferences. It excludes This PC shortcut documents, the thumbnail index and the sealed keyring enrollment file. Older snapshots retain their original contents. Extra per-user extensions are opt-in and include reference copies of top-level JavaScript, CSS, metadata and schema XML. Review extensions for embedded private data before selecting them.

**Verify and compare** checks the archive digest, inventory and content before presenting changes. Restore one supported preference group at a time. Recovery first creates another snapshot and checks for edits since the preview. Existing recent history is preserved when restoring pins. Review unknown, incompatible or locked settings manually. Executables and administrator configuration never get unpacked by this operation. Trust only snapshots you control. Checksums detect corruption and cannot authenticate the author.

Safe desktop mode pauses GNOME user extensions as a group, including the taskbar. Choose **Resume extensions** in Recovery when ready. If Settings, WebKit or the taskbar cannot start, open the independent GTK recovery window from a terminal in your graphical session.

```bash
/usr/bin/python3 "$HOME/.local/share/zorin11-hub/ax_center.py" --standalone-recovery
```

The privacy page uses local, bounded observations. Direct device reads can bypass PipeWire. Login rule detection does not access face templates, use the camera, authenticate anyone or change PAM. The installer does not add a face recognition service.

## Profiles and displays

The **Work**, **Gaming**, **Media**, **Presentation**, **Battery** and **Privacy** presets list their effects before activation. Available effects depend on the desktop, devices, equalizer and power services. Privacy and Presentation hide recent items in the companion while retaining history. Presentation keeps screen locking available. Manually starting a saved layout can open apps. Undo leaves those apps open.

Automatic switching starts only after saving a rule. Stable power, monitor and audio output changes can activate presets. Power takes priority, followed by displays and headphones. Rules do not launch apps. Choose **No action** for every rule to stop automatic switching.

Clicking a panel still puts Start and Search on that display. Keyboard activation uses the chosen connector when available and falls back to the original pointer or primary policy. The optional display recovery service remembers positions in memory. It skips ineligible windows and avoids undoing a manual move after disconnection. Use **Display tools → Window recovery** to turn it off. Turn off these optional automations and remove custom shortcuts before uninstalling.

## File handling and shortcuts

Select the source pane, then copy or move across. Existing names are protected. Move stays on one filesystem. Use copy between devices. Review the bulk rename preview including extensions. History lasts for the current Settings window. Undo checks for subsequent edits and sends unmodified copies to Trash. Scans skip hidden, linked and remote content and have time, byte and item limits. Tags, view choices and network favorites are private local metadata stored by path. Provider icons depend on available sync attributes.

Clipboard history starts disabled, operates in memory and can contain sensitive text. Pause or close to clear it. Pinned items survive normal expiry only in the current history window. Wayland may limit background clipboard access. The pointer tool configures GNOME's own locator. Use **Text actions** after a snip for OCR. Platform permissions and existing SnippingTool save preferences still apply.

## Updates and customization

Review online checks before running them. The GitHub check compares project revisions when a Git checkout supplied a reference. If the repository is private, it tries your existing GitHub CLI sign-in for the same read-only query. It does not compare or upload personal files. Native package managers perform installations and authentication. The GNOME compatibility check reads declared extension versions and is advisory. Only the existing APT hook provides automatic pre-update desktop snapshots.

Custom accent, material and sizing overrides are opt-in. High contrast uses native colors and symbolic icons. Earlier icon preferences stay in your profile and do not change the Settings icons. Use custom times or follow Night Light for automatic dark mode. The Night Light option follows sunset when that service uses its automatic schedule. Avoid overlapping Zorin Auto Theme and custom schedules. Native menus and overlays require the Shell extension.

## Validation

Run the project and companion suites from [the test guide](README.md#development-and-validation). On a private display with a temporary home and temporary XDG directories, run `GSETTINGS_BACKEND=memory XDG_CURRENT_DESKTOP=GNOME python3 tests/settings_pages_live.py` to check embedded tools, resizing, Back and cleanup. Run `python3 tests/ax_center_live.py` separately for the independent GTK window. Run `node companion/test_center_ui.cjs` with Playwright for both entry points and `gjs -m tests/test_ax_appearance_shell.mjs` for the Shell preferences. The GNOME multi-display fixture exercises panel clicks, preferred connector routing, connector fallback and work areas.
