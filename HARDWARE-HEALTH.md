# CPU profiles and Hardware Health

The optional hardware service targets Intel laptops using the active Linux `intel_pstate` driver. It does not replace GNOME power modes, battery saver, firmware controls or fan curves. A separate utility that writes `no_turbo` or `max_perf_pct` can override it. Configure that utility to leave these two controls to Settings.

## Enable after installing the companion

Run this once from the desktop account that should own the readings. The installer expects a standard `/home/USERNAME` account, systemd, apt and the desktop's Python and Cairo packages. Install `smartmontools` for NVMe counters and `libnotify-bin` for notifications.

```bash
sudo /usr/bin/python3 -I ~/.local/share/zorin11-hub/hardware_admin.py --install
```

The installer copies a standalone helper to `/usr/local/libexec/zorin11-hardware`, installs system units, enables Cool on first setup, and installs and enables rasdaemon. Running setup again preserves the selected profile. Only the profile helper and hourly SMART reader require root. The sampler runs as the installing user and needs read access to the kernel journal, usually via the adm group. Rerun setup after a helper update. The system services are shared across logins.

Under **Settings → System → Power & battery**, select a CPU profile. Each switch requests administrator approval, checks both values and saves the selection in `/etc/zorin11-cpu-profile` for startup. Cool disables turbo. Balanced allows turbo and sets Intel's maximum performance percentage to 70. Performance allows turbo and sets it to 100. This percentage is a driver limit, not a guaranteed clock rate. Linux thermal protection stays enabled.

## Review readings

Open **Settings → Diagnostics → Hardware Health**. The graph shows peaks in 15-second intervals. Expand the CPU row for core temperatures, logical CPU load, MHz and cumulative throttle time since boot. Core numbers are Linux physical IDs on a single socket and may skip numbers. The CPU power estimate uses package energy deltas when readable. SMART counters refresh hourly. Missing counters, sleeping devices and unsupported sensors can leave gaps.

The user-owned SQLite database is in `~/.local/state/zorin11-hardware/`. It keeps five-second samples for 90 days and separate incident records until manually removed. Matching kernel and rasdaemon journal messages, persistent package heat (seven consecutive readings at or above 98 °C), and NVMe media errors or critical warnings feed Reliability Monitor. Notifications are limited to the first and third event in a rolling ten-minute window per category. A freeze or sudden power loss can prevent a record from being written. Check the separate rasdaemon database for processor and memory events if supported by the hardware.

**Export warranty report** creates a private folder under `~/Documents` with a PDF summary, up to 24 hours of samples and up to 90 days of incident messages in CSV format. Review messages and boot identifiers before sharing. The export does not load the warranty file.

## Local support details

**System → About** shows a support card when the owner has a private `~/.local/state/zorin11-hardware/support.json` (mode 0600). Use strings for `plan`, `start`, `end`, `ship`, `country`, `service`, `tag` and `code`. Dates use YYYY-MM-DD. Coverage status is derived from the saved dates. The service tag and express service code appear in full on the About page. Keep this file out of source control.

## Verify and disable

```bash
systemctl is-active zorin11-cpu.service zorin11-hardware.service zorin11-nvme.timer rasdaemon.service
cat /etc/zorin11-cpu-profile
cat /sys/devices/system/cpu/intel_pstate/{no_turbo,max_perf_pct}
sudo ras-mc-ctl --summary
```

To stop sampling and boot-time profile restoration, run the following before removing the companion.

```bash
sudo systemctl disable --now zorin11-hardware.service zorin11-nvme.timer zorin11-cpu.service
```

This keeps stored data, the last applied limits for this boot and the independent rasdaemon service. Restore any previous CPU policy separately. Rebooting without the CPU service lets the driver initialize its default limits.
