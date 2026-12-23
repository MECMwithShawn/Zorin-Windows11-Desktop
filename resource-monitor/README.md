# Resource Monitor

System resources and every hardware sensor, in one window.

- **Overview:** load, memory, storage, network, heat, power, fans and the busiest programs.
- **Processor:** load, temperature, clock, core voltage and power, plus every core with its own load, clock, temperature and voltage. Shows power limits and heat slowdowns.
- **Graphics:** NVIDIA load, temperature, power, clocks, memory, slot traffic and what is holding the card back. Basic Intel and AMD readings.
- **Memory, Storage, Network:** details, live graphs, drive wear and errors, module speed and voltage.
- **Power and battery:** every voltage and power reading, battery health and cycles, the limits in force now, and the charging, turbo, thermal and overclocking settings in the BIOS on computers that share them (mostly Dell and Alienware).
- **All sensors:** the full list with current, lowest, average and highest values. Search it, filter it by kind, click a sensor for a large graph, or save the readings as a CSV file in Documents.
- **Programs:** sort, search and end your own programs.

Readings stay in memory for up to 3,600 samples (one hour at one a second) and are gone when the window closes. Nothing is sent anywhere.

## Shortcuts

Ctrl+1 to Ctrl+9 switch pages. Ctrl+F searches. `zorin11-resource-monitor cpu` opens a page directly; `zorin11-resource-monitor --help` lists the pages.

## The sensor service

Linux only lets administrators read processor voltage, power counters, memory module details, drive health and BIOS settings. Setting up the reader (one command in INSTALL.md) adds `zorin11-resource-sensors.socket` for this. It starts a small reader while the window is open, stops it afterwards, takes no commands, leaves serial numbers out and reads a fixed list of BIOS settings without changing any. Only root and members of the `adm` group (administrator accounts on Zorin OS and Ubuntu) can connect. The app works without it, minus those readings.

    systemctl status zorin11-resource-sensors.socket

To turn it off: `sudo systemctl disable --now zorin11-resource-sensors.socket`

## What a computer may not report

Laptops rarely expose the 12 V, 5 V and 3.3 V rails or graphics chip voltage to Linux. Desktop boards with a supported sensor chip do, and those show up by themselves. Core voltage is read on Intel processors.

## Build

    cargo build --release --locked
