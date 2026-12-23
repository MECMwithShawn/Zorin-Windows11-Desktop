//! Readings Linux only gives to root: CPU voltage, energy counters, memory slots and
//! drive health, and the power settings in the BIOS. systemd starts one copy per connection. It takes no input at all;
//! it writes one JSON line a second until the monitor goes away.
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::fs::{self, File};
use std::io::Write;
use std::os::unix::fs::FileExt;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

pub const SOCKET: &str = "/run/zorin11-resource-sensors.sock";
const IA32_PERF_STATUS: u64 = 0x198;

/// Intel reports the requested core voltage in bits 47:32, in steps of 1/8192 V.
pub fn core_volts(raw: u64) -> Option<f64> {
    let volts = ((raw >> 32) & 0xffff) as f64 / 8192.0;
    (0.2..2.5).contains(&volts).then_some((volts * 10000.0).round() / 10000.0)
}

/// Watts between two readings of a counter that wraps at `range` microjoules.
pub fn watts(before: u64, after: u64, range: u64, seconds: f64) -> Option<f64> {
    let used = if after >= before { after - before } else { range.checked_sub(before)? + after };
    let watts = used as f64 / 1e6 / seconds;
    (seconds > 0.0 && watts < 2000.0).then_some((watts * 100.0).round() / 100.0)
}

/// The populated memory slots from the raw SMBIOS table (type 17 records).
/// Serial numbers and asset tags are left out on purpose.
pub fn memory_slots(table: &[u8]) -> Vec<Value> {
    let mut slots = Vec::new();
    let mut at = 0;
    while at + 4 <= table.len() {
        let len = table[at + 1] as usize;
        if len < 4 || at + len > table.len() {
            break;
        }
        let rec = &table[at..at + len];
        let mut end = at + len;
        while end + 1 < table.len() && table[end..end + 2] != [0, 0] {
            end += 1;
        }
        let strings: Vec<String> = table[at + len..end.min(table.len())]
            .split(|b| *b == 0)
            .map(|s| String::from_utf8_lossy(s).trim().to_owned())
            .collect();
        let word = |o: usize| (o + 2 <= len).then(|| u16::from_le_bytes([rec[o], rec[o + 1]]));
        let dword = |o: usize| {
            (o + 4 <= len).then(|| u32::from_le_bytes([rec[o], rec[o + 1], rec[o + 2], rec[o + 3]]))
        };
        let text = |o: usize| {
            let i = *rec.get(o)? as usize;
            strings.get(i.checked_sub(1)?).filter(|s| !s.is_empty()).cloned()
        };
        if rec[0] == 17 {
            let mib = match word(0x0c) {
                Some(0x7fff) => dword(0x1c).unwrap_or(0) as u64,
                Some(0xffff) | None => 0,
                Some(kb) if kb & 0x8000 != 0 => (kb & 0x7fff) as u64 / 1024,
                Some(mb) => mb as u64,
            };
            if mib > 0 {
                let kind = match rec.get(0x12) {
                    Some(0x18) => "DDR3",
                    Some(0x1a) => "DDR4",
                    Some(0x1e) => "LPDDR4",
                    Some(0x22) => "DDR5",
                    Some(0x23) => "LPDDR5",
                    _ => "",
                };
                let known = |o| word(o).filter(|v| *v != 0 && *v != 0xffff);
                slots.push(json!({
                    "slot": text(0x10), "mib": mib, "type": kind, "maker": text(0x17),
                    "part": text(0x1a), "rated": known(0x15), "speed": known(0x20),
                    "volts": known(0x26).map(|mv| mv as f64 / 1000.0),
                }));
            }
        }
        if rec[0] == 127 {
            break;
        }
        at = end + 2;
    }
    slots
}

/// The health figures worth showing, without serial numbers.
pub fn drive_health(report: &Value) -> Option<Value> {
    let mut out = Map::new();
    if let Some(ok) = report["smart_status"]["passed"].as_bool() {
        out.insert("passed".into(), ok.into());
    }
    out.insert("hours".into(), report["power_on_time"]["hours"].clone());
    out.insert("cycles".into(), report["power_cycle_count"].clone());
    out.insert("firmware".into(), report["firmware_version"].clone());
    let log = &report["nvme_smart_health_information_log"];
    for (name, key) in [
        ("used", "percentage_used"),
        ("spare", "available_spare"),
        ("media_errors", "media_errors"),
        ("unsafe_shutdowns", "unsafe_shutdowns"),
        ("warning", "critical_warning"),
        ("read_units", "data_units_read"),
        ("written_units", "data_units_written"),
    ] {
        out.insert(name.into(), log[key].clone());
    }
    out.retain(|_, v| !v.is_null());
    (!out.is_empty()).then_some(Value::Object(out))
}

fn drives() -> Value {
    let mut out = Map::new();
    for entry in fs::read_dir("/sys/block").into_iter().flatten().flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if !(name.starts_with("nvme") || name.starts_with("sd")) || !entry.path().join("device").exists() {
            continue;
        }
        // "-n standby" leaves a sleeping disk asleep.
        let child = Command::new("/usr/sbin/smartctl")
            .args(["-j", "-n", "standby", "-i", "-H", "-A", "--", &format!("/dev/{name}")])
            .stdin(Stdio::null())
            .stderr(Stdio::null())
            .output();
        if let Ok(done) = child
            && let Ok(report) = serde_json::from_slice(&done.stdout)
            && let Some(health) = drive_health(&report)
        {
            out.insert(name, health);
        }
    }
    Value::Object(out)
}

/// The BIOS settings the monitor shows. Nothing else is read, so tags, passwords and boot
/// settings never leave the firmware.
pub const BIOS_SETTINGS: [&str; 16] = [
    "PrimaryBattChargeCfg",
    "CustomChargeStart",
    "CustomChargeStop",
    "AdvBatteryChargeCfg",
    "AWThermalManagement",
    "TCCActOffset",
    "TurboMode",
    "Itbm",
    "OverClocking",
    "OcLevel",
    "Speedstep",
    "SpeedShift",
    "CStatesCtrl",
    "LogicProc",
    "MultipleAtomCores",
    "UsbPowerShare",
];

/// Name to [value now, value from the factory], for the settings this computer has.
fn bios_settings(class: &Path) -> Value {
    let mut out = Map::new();
    for maker in fs::read_dir(class).into_iter().flatten().flatten() {
        for name in BIOS_SETTINGS {
            let dir = maker.path().join("attributes").join(name);
            let read = |f: &str| fs::read_to_string(dir.join(f)).map(|s| s.trim().to_owned()).ok().filter(|s| !s.is_empty());
            if let Some(value) = read("current_value") {
                out.insert(name.into(), json!([value, read("default_value")]));
            }
        }
    }
    Value::Object(out)
}

fn number(path: &Path) -> Option<u64> {
    fs::read_to_string(path).ok()?.trim().parse().ok()
}

fn energy() -> BTreeMap<String, (u64, u64)> {
    let mut out = BTreeMap::new();
    for entry in fs::read_dir("/sys/class/powercap").into_iter().flatten().flatten() {
        let path = entry.path();
        // The MMIO zone repeats the package counter.
        if !entry.file_name().to_string_lossy().starts_with("intel-rapl:") {
            continue;
        }
        if let (Ok(name), Some(uj), Some(range)) = (
            fs::read_to_string(path.join("name")),
            number(&path.join("energy_uj")),
            number(&path.join("max_energy_range_uj")),
        ) {
            out.insert(name.trim().to_owned(), (uj, range));
        }
    }
    out
}

/// Streams readings to `out` until it closes.
pub fn stream(mut out: impl Write) -> std::io::Result<()> {
    let intel = fs::read_to_string("/proc/cpuinfo").is_ok_and(|s| s.contains("GenuineIntel"));
    let cpus = fs::read_to_string("/sys/devices/system/cpu/present")
        .ok()
        .and_then(|s| s.trim().rsplit('-').next()?.parse::<usize>().ok())
        .map_or(0, |last| last + 1);
    let msrs: Vec<Option<File>> = (0..cpus)
        .map(|n| File::open(format!("/dev/cpu/{n}/msr")).ok().filter(|_| intel))
        .collect();
    let slots = fs::read("/sys/firmware/dmi/tables/DMI").map(|t| memory_slots(&t)).unwrap_or_default();
    let mut before = (Instant::now(), energy());
    // Drive health takes a moment, so it follows the first live readings.
    let mut health_due = Instant::now() + Duration::from_secs(2);
    let mut first = true;
    loop {
        std::thread::sleep(Duration::from_secs(1));
        let volts: Vec<Option<f64>> = msrs
            .iter()
            .map(|msr| {
                let mut raw = [0u8; 8];
                msr.as_ref()?.read_exact_at(&mut raw, IA32_PERF_STATUS).ok()?;
                core_volts(u64::from_le_bytes(raw))
            })
            .collect();
        let now = (Instant::now(), energy());
        let seconds = now.0.duration_since(before.0).as_secs_f64();
        let power: Map<String, Value> = now
            .1
            .iter()
            .filter_map(|(name, (uj, range))| {
                let old = before.1.get(name)?.0;
                Some((name.clone(), json!(watts(old, *uj, *range, seconds)?)))
            })
            .collect();
        before = now;
        let mut line = json!({"volts": volts, "watts": power});
        if std::mem::take(&mut first) {
            line["memory"] = json!(slots);
        }
        writeln!(out, "{line}")?;
        out.flush()?;
        if Instant::now() >= health_due {
            health_due = Instant::now() + Duration::from_secs(600);
            writeln!(out, "{}", json!({"bios": bios_settings(Path::new("/sys/class/firmware-attributes"))}))?;
            writeln!(out, "{}", json!({"drives": drives()}))?;
            out.flush()?;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decodes_core_voltage() {
        assert_eq!(core_volts(0x2400_0000_0000), Some(1.125));
        assert_eq!(core_volts(0x1234), None);
    }

    #[test]
    fn energy_counter_can_wrap() {
        assert_eq!(watts(1_000_000, 46_000_000, 100_000_000, 1.0), Some(45.0));
        assert_eq!(watts(90_000_000, 5_000_000, 100_000_000, 1.0), Some(15.0));
        assert_eq!(watts(0, 5, 10, 0.0), None);
    }

    #[test]
    fn reads_memory_slots() {
        let mut rec = vec![0u8; 0x28];
        (rec[0], rec[1]) = (17, 0x28);
        rec[0x0c..0x0e].copy_from_slice(&0x7fffu16.to_le_bytes());
        rec[0x1c..0x20].copy_from_slice(&32768u32.to_le_bytes());
        (rec[0x10], rec[0x12], rec[0x17], rec[0x18], rec[0x1a]) = (1, 0x22, 2, 3, 4);
        rec[0x15..0x17].copy_from_slice(&5600u16.to_le_bytes());
        rec[0x20..0x22].copy_from_slice(&5200u16.to_le_bytes());
        rec[0x26..0x28].copy_from_slice(&1100u16.to_le_bytes());
        rec.extend(b"DIMM A\0Hynix\0SECRET-SERIAL\0HMCG88\0\0");
        let mut empty = vec![0u8; 0x28];
        (empty[0], empty[1]) = (17, 0x28);
        empty.extend([0, 0]);
        let mut table = empty.clone();
        table.extend(&rec);
        table.extend([127, 4, 0, 0, 0, 0]);
        let slots = memory_slots(&table);
        assert_eq!(slots.len(), 1);
        assert_eq!(
            slots[0],
            json!({"slot":"DIMM A","mib":32768,"type":"DDR5","maker":"Hynix","part":"HMCG88",
                   "rated":5600,"speed":5200,"volts":1.1})
        );
        assert!(!slots[0].to_string().contains("SECRET"));
        // Cut-off tables must not panic.
        for n in 0..table.len() {
            memory_slots(&table[..n]);
        }
    }

    #[test]
    fn only_listed_bios_settings_are_read() {
        let class = std::env::temp_dir().join(format!("bios-settings-{}", std::process::id()));
        for (name, file, value) in [
            ("TurboMode", "current_value", "Disabled\n"),
            ("TurboMode", "default_value", "Enabled\n"),
            ("CustomChargeStop", "current_value", "80\n"),
            ("SvcTag", "current_value", "SECRET\n"),
        ] {
            let dir = class.join("maker/attributes").join(name);
            fs::create_dir_all(&dir).unwrap();
            fs::write(dir.join(file), value).unwrap();
        }
        let found = bios_settings(&class);
        fs::remove_dir_all(&class).unwrap();
        assert_eq!(found, json!({"TurboMode": ["Disabled", "Enabled"], "CustomChargeStop": ["80", null]}));
    }

    #[test]
    fn drive_report_has_no_serial() {
        let report = json!({"serial_number":"SECRET","firmware_version":"1.0","smart_status":{"passed":true},
            "power_on_time":{"hours":12},"nvme_smart_health_information_log":{"percentage_used":8}});
        let health = drive_health(&report).unwrap();
        assert_eq!(health, json!({"passed":true,"hours":12,"firmware":"1.0","used":8}));
        assert!(drive_health(&json!({})).is_none());
    }
}
