"""Shared page routes for the Control Center and GNOME installer."""

# key, title, symbolic icon, view module, factory, search aliases
PAGES = (
    ('home', 'Overview', 'computer', 'ax_health', 'build', 'System health Hardware Storage'),
    ('recovery', 'Recovery Center', 'document-revert', 'ax_recovery', 'build', 'Backups Restore point Snapshots Extensions'),
    ('reliability', 'Reliability Monitor', 'utilities-system-monitor', 'ax_health', 'reliability', 'History Events Failures Crashes'),
    ('profiles', 'Desktop profiles', 'preferences-system', 'ax_profiles', 'build', 'Work Gaming Media Battery Presentation Privacy Rules'),
    ('displays', 'Displays', 'video-display', 'ax_displays', 'build', 'Monitor Dock Start Taskbar Brightness Window recovery'),
    ('explorer', 'File tools', 'folder', 'ax_explorer', 'build', 'Explorer Dual pane Duplicates Rename Tags'),
    ('tools', 'PowerToys', 'applications-utilities', 'ax_tools', 'build', 'Clipboard Ruler Shortcuts Capture Color picker'),
    ('appearance', 'Appearance', 'preferences-desktop-wallpaper', 'ax_appearance', 'build', 'Midnight Acrylic Settings Glass Colors Sound Motion'),
    ('updates', 'Updates', 'software-update-available', 'ax_updates', 'build', 'APT Flatpak Snap Firmware GNOME Extensions Upgrade'),
    ('privacy', 'Privacy & security', 'security-high', 'ax_privacy', 'build', 'Permissions Camera Microphone Firewall'),
)


# Older launchers and hotkeys use these stable IDs. The Settings sidebar and
# breadcrumbs are owned by settings_catalog.json.
PANELS = {'recovery': 'recovery', 'reliability': 'reliability', 'profiles': 'profiles',
          'displays': 'displays', 'explorer': 'explorer', 'utilities': 'tools',
          'appearance': 'appearance', 'update-management': 'updates', 'permissions': 'privacy'}
LEGACY = {value: key for key, value in PANELS.items()}


def launcher(destination):
    aliases = ';'.join(title for _, title, *_ in PAGES)
    return ('[Desktop Entry]\nType=Application\nName=Settings\nNoDisplay=true\n'
            'Comment=Check desktop health, browse backups and manage your PC\n'
            f'Exec=/usr/bin/python3 "{destination / "ax_center.py"}"\n'
            'Icon=preferences-system\nTerminal=false\nCategories=Settings;\n'
            'StartupWMClass=Zorin11-settings\nOnlyShowIn=GNOME;\n'
            f'Keywords=Control Center;Settings;{aliases};\n').encode()
