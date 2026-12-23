# Install the Windows 11 desktop on Zorin OS

There are two ways to install: [run the commands yourself](#install-it-yourself) or [have an AI assistant do it](#have-an-ai-assistant-install-it). Both run the same installer, and both can be [undone](#undo-it).

## Before you start

- **Zorin OS 18** with the standard GNOME desktop (Core, Pro or Education). For Zorin Lite, see the [Xfce guide](XFCE.md).
- An Intel or AMD 64-bit computer. On other processors, add `--skip-terminal` to the install command.
- An internet connection, and your password for the system packages.
- **Zorin Taskbar**, **Zorin Menu** and **User Themes** turned on in the Extensions app. They are normally on already.

If the computer matters to you, make a backup first. The installer records the settings it changes, but it is not a full system backup.

## Install it yourself

Run these in Terminal, one at a time, as your normal user. Do not put `sudo` in front of them; the second one asks for your password itself.

1. Download the project:

   ```bash
   git clone https://github.com/MECMwithShawn/Zorin-Windows11-Desktop.git
   ```

   If Terminal says `git` is missing, run `sudo apt install git` first.

2. Install the system packages it needs:

   ```bash
   cd Zorin-Windows11-Desktop && ./install-system-deps.sh
   ```

3. Check that the computer is ready. This changes nothing:

   ```bash
   python3 setup.py check
   ```

   Continue when it prints a line starting with `Ready:`.

4. Install:

   ```bash
   python3 setup.py install
   ```

   This downloads icons and tools and builds the screenshot tool, so it can sit on one step for a few minutes.

5. **Sign out and sign back in.** The new taskbar and menus do not load until you do.

Add `--skip-terminal` in step 4 if you do not want PowerShell and WezTerm.

## Have an AI assistant install it

Use an assistant that can run commands on your computer, such as Claude Code or Codex. Open it in your home folder on the Zorin computer and paste this:

```text
Install the Windows 11 desktop for Zorin OS on this computer from
https://github.com/MECMwithShawn/Zorin-Windows11-Desktop

1. Clone it into my home folder and read INSTALL.md, setup.py and
   install-system-deps.sh before running anything. Tell me in a few plain
   sentences what will change.
2. Confirm this is Zorin OS 18 with the GNOME desktop, and that you are running
   as my normal user inside my desktop session. If not, stop and tell me.
3. install-system-deps.sh needs my password. If you cannot ask for it safely,
   give me the command to run in Terminal myself and wait. Never ask me to paste
   my password into this chat.
4. Run "python3 setup.py check". If it reports a problem, explain it and fix only
   that problem.
5. Ask me before you run "python3 setup.py install". Allow several minutes.
6. If a step fails, stop and show me the exact error. Do not edit the project's
   files, force settings, or delete anything to get past it.
7. Do not sign me out or restart. When it finishes, tell me to save my work, sign
   out and sign back in, and remind me that "python3 setup.py restore" undoes it.
```

If your assistant only chats and cannot run commands, follow the steps above yourself and paste any error message into the chat.

## What it changes

- **System packages:** `install-system-deps.sh` installs packages from Zorin's software sources, adds Flathub and installs Mission Center.
- **Your account:** the desktop extensions, the Start, Explorer and Settings companion, icons, fonts and tools go into your home folder. Taskbar, theme and shortcut settings are changed, with the old values saved in `~/.config/zorin11-gnome/`.
- **Lock screen:** it gets a Windows 11 look with the wallpaper that came with Zorin. Unlocking still uses your normal password. Daily Spotlight or Bing photos start only if you choose them in **Lock screen settings**.
- **Running in the background:** the desktop companion, an update checker that notifies you about system updates but installs nothing, low-priority jobs that prepare photo thumbnails and keep the search index current, and a small sign-out cleanup. You can turn off the update checker in **Settings → Software Update**.
- **Search index:** a private list of your file names, plus the words in your documents, is kept in `~/.cache/zorin11-hub` and only your account can read it. Nothing is sent anywhere. **Settings → Search & Start** lets you exclude folders or turn off searching inside documents. Undoing the theme deletes the index and the prepared thumbnails.
- **Not changed:** your documents, desktop wallpaper, sign-in screen and passwords. Other accounts on the computer keep their own desktop.

Hardware monitoring, scheduled updates, security-key sign-in and snapshots before updates are optional extras with their own setup. They stay off until you set them up. If you use scheduled updates, save your schedule again in **Settings → Software Update** when an update of the theme tells you to: that part runs as administrator, so it is only replaced when you confirm it.

## Update

```bash
cd ~/Zorin-Windows11-Desktop && git pull
```

```bash
./install-system-deps.sh
```

```bash
python3 setup.py preview
```

```bash
python3 setup.py install
```

The second command adds any system packages the new version needs. It asks for your password. `preview` lists the installed files that will be replaced. If you edited any of them, copies are kept in `~/.local/state/zorin11-gnome/upgrades/`. Your Start pins, Desktop Groups and saved layouts are kept, and so are choices you made after installing, such as light mode, icons, taskbar layout, and extensions and background services you turned off. If you changed the WezTerm settings, your version stays. If you set up the YubiKey helper or the start-up switch, their programs are updated too; your registered key and its settings are not touched. The first search after some updates can take a few minutes while the index is built again. Sign out and back in afterwards.

## Add Resource Monitor

An optional app that shows every temperature, voltage, fan, clock and power reading your computer reports, with graphs. It needs Rust 1.95 or newer to build. Zorin OS 18 has that as an extra package:

```bash
sudo apt install cargo-1.97 rustc-1.97
```

```bash
cd ~/Zorin-Windows11-Desktop && python3 resource_monitor_install.py
```

Open **Resource Monitor** from Start. After your next sign-in it also takes the System Monitor place in the taskbar's right-click menu. Task Manager stays in Start.

Linux only lets administrators read processor voltage, processor watts, memory module details, drive health and BIOS settings. To see those too, install a small reader that runs only while the window is open:

```bash
sudo apt install smartmontools
```

```bash
cd ~/Zorin-Windows11-Desktop && sudo /usr/bin/python3 -I resource_monitor_install.py --sensors
```

After an update of the theme, run the same commands again. `python3 resource_monitor_install.py --remove` takes the app out, and `sudo /usr/bin/python3 -I resource_monitor_install.py --remove-sensors` takes the reader out. Undoing the theme does not remove them.

## Undo it

```bash
cd ~/Zorin-Windows11-Desktop && python3 setup.py restore
```

Sign out and back in to finish. Settings you changed yourself after installing, your pinned apps and your own extensions are left as they are, and system packages and downloaded tools stay installed. If you deleted the project folder, run this instead:

```bash
python3 ~/.local/share/zorin11-hub/gnome_install.py restore
```

## If something goes wrong

| Message or symptom | What to do |
| --- | --- |
| `Run as your desktop user, without sudo.` | Run the command again without `sudo`. |
| `Run inside your Zorin GNOME desktop session.` | Use Terminal on the desktop itself, not SSH or a text console. |
| `The GNOME adaptation supports Zorin OS 18.` | Upgrade Zorin OS first. Other versions are not supported. |
| `Enable Zorin Taskbar, Zorin Menu and User Themes…` | Turn those three on in the Extensions app, then run the check again. |
| `Missing dependencies: …` | Run `./install-system-deps.sh` again and look for a failed package. |
| Nothing looks different | Sign out and sign back in. Locking the screen is not enough. |
| `The installation stopped: …` | Read the line under it. It says whether anything on the desktop changed and what to run next. |
| Start or Alt+Tab opens Zorin's own version | The desktop companion could not start. Run `python3 setup.py install` again, then sign out and back in. |
| You need to undo it from a text console | Run `python3 ~/.local/share/zorin11-hub/gnome_install.py restore`. |
| A download fails | Check the connection and run `python3 setup.py install` again. It is safe to repeat. |
