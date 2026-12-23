//! Unprivileged readings from /proc, /sys and the NVIDIA driver.
use crate::store::{Kind, Reading};
use nvml_wrapper::Nvml;
use nvml_wrapper::bitmasks::device::ThrottleReasons;
use nvml_wrapper::enum_wrappers::device::{Clock, PcieUtilCounter, TemperatureSensor, TemperatureThreshold};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;

pub fn text(path: impl AsRef<Path>) -> Option<String> {
    let s = fs::read_to_string(path).ok()?;
    let s = s.trim();
    (!s.is_empty()).then(|| s.to_owned())
}

pub fn number(path: impl AsRef<Path>) -> Option<f64> {
    text(path)?.parse().ok()
}

fn names(dir: &str) -> Vec<String> {
    let mut v: Vec<String> = fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .collect();
    v.sort();
    v
}

/// "0-3,8" as a list of numbers.
pub fn cpu_list(s: &str) -> Vec<usize> {
    s.trim()
        .split(',')
        .filter_map(|part| {
            let (a, b) = part.split_once('-').unwrap_or((part, part));
            Some(a.parse::<usize>().ok()?..=b.parse::<usize>().ok()?)
        })
        .flatten()
        .collect()
}

/// Per-second change of counters that only go up.
#[derive(Default)]
pub struct Rates {
    before: HashMap<String, (f64, Instant)>,
}

impl Rates {
    pub fn per_second(&mut self, key: &str, value: f64) -> Option<f64> {
        let now = Instant::now();
        let old = self.before.insert(key.to_owned(), (value, now))?;
        let seconds = now.duration_since(old.1).as_secs_f64();
        // A smaller value means the counter started over (driver reload, unplugged).
        (seconds > 0.01 && value >= old.0).then(|| (value - old.0) / seconds)
    }
}

// ---------------------------------------------------------------- processor

#[derive(Clone, Debug, Default)]
pub struct Core {
    pub cpu: usize,
    pub core: usize,
    /// "P" or "E" on hybrid Intel processors, otherwise empty.
    pub kind: &'static str,
}

#[derive(Clone, Debug, Default)]
pub struct CpuFacts {
    pub model: String,
    pub cores: Vec<Core>,
    pub physical: usize,
    pub driver: String,
    pub governor: String,
    pub preference: String,
    pub max_mhz: f64,
    pub caches: Vec<String>,
    /// (label, watts) as set by the firmware.
    pub power_limits: Vec<(String, f64)>,
    /// Whether Linux may use clocks above the base clock.
    pub turbo: Option<bool>,
}

const CPU: &str = "/sys/devices/system/cpu";

pub fn cpu_facts() -> CpuFacts {
    let info = fs::read_to_string("/proc/cpuinfo").unwrap_or_default();
    let model = info
        .lines()
        .find_map(|l| l.strip_prefix("model name")?.split_once(':'))
        .map(|(_, v)| v.trim().replace("(R)", "").replace("(TM)", ""))
        .unwrap_or_else(|| "Processor".into());
    let list = |p: &str| text(p).map(|s| cpu_list(&s)).unwrap_or_default();
    let (fast, small) = (list("/sys/devices/cpu_core/cpus"), list("/sys/devices/cpu_atom/cpus"));
    let cores: Vec<Core> = list(&format!("{CPU}/online"))
        .into_iter()
        .map(|cpu| Core {
            cpu,
            core: number(format!("{CPU}/cpu{cpu}/topology/core_id")).unwrap_or(cpu as f64) as usize,
            kind: if small.is_empty() {
                ""
            } else if small.contains(&cpu) {
                "E"
            } else if fast.contains(&cpu) {
                "P"
            } else {
                ""
            },
        })
        .collect();
    let physical = cores.iter().map(|c| c.core).collect::<HashSet<_>>().len();
    let first = format!("{CPU}/cpufreq/policy0");
    let caches = names(&format!("{CPU}/cpu0/cache"))
        .iter()
        .filter(|n| n.starts_with("index"))
        .filter_map(|n| {
            let dir = format!("{CPU}/cpu0/cache/{n}");
            let size = text(format!("{dir}/size"))?;
            let level = text(format!("{dir}/level"))?;
            let kind = match text(format!("{dir}/type"))?.as_str() {
                "Data" => "d",
                "Instruction" => "i",
                _ => "",
            };
            Some(format!("L{level}{kind} {size}"))
        })
        .collect();
    let mut power_limits = Vec::new();
    let zone = "/sys/class/powercap/intel-rapl:0";
    let mmio = "/sys/class/powercap/intel-rapl-mmio:0";
    for (n, label) in [(0, "Sustained"), (1, "Short boost"), (2, "Peak")] {
        // Both controls apply at once, so the lower one is what counts.
        let watts = [zone, mmio]
            .iter()
            .filter_map(|z| number(format!("{z}/constraint_{n}_power_limit_uw")))
            .filter(|w| *w > 0.0)
            .fold(f64::INFINITY, f64::min);
        if watts.is_finite() {
            power_limits.push((label.to_owned(), watts / 1e6));
        }
    }
    CpuFacts {
        model,
        cores,
        physical,
        driver: text(format!("{first}/scaling_driver")).unwrap_or_default(),
        governor: text(format!("{first}/scaling_governor")).unwrap_or_default(),
        preference: text(format!("{first}/energy_performance_preference")).unwrap_or_default(),
        max_mhz: number(format!("{first}/cpuinfo_max_freq")).unwrap_or(0.0) / 1000.0,
        caches,
        power_limits,
        turbo: number(format!("{CPU}/intel_pstate/no_turbo"))
            .map(|off| off == 0.0)
            .or_else(|| number(format!("{CPU}/cpufreq/boost")).map(|on| on > 0.0)),
    }
}

#[derive(Default)]
pub struct Cpu {
    before: HashMap<String, [u64; 8]>,
}

/// Busy, system and waiting-for-disk shares, in percent.
pub fn cpu_shares(old: &[u64; 8], new: &[u64; 8]) -> Option<(f64, f64, f64)> {
    let d: Vec<f64> = new.iter().zip(old).map(|(n, o)| n.saturating_sub(*o) as f64).collect();
    let total: f64 = d.iter().sum();
    if total <= 0.0 {
        return None;
    }
    let share = |v: f64| v / total * 100.0;
    // user nice system idle iowait irq softirq steal
    Some((share(total - d[3] - d[4]), share(d[2] + d[5] + d[6]), share(d[4])))
}

impl Cpu {
    pub fn read(&mut self, facts: &CpuFacts, rates: &mut Rates, out: &mut Vec<Reading>) {
        let g = "Processor";
        let stat = fs::read_to_string("/proc/stat").unwrap_or_default();
        for line in stat.lines() {
            let mut f = line.split_ascii_whitespace();
            let Some(name) = f.next() else { continue };
            if let Some(rest) = name.strip_prefix("cpu") {
                let mut now = [0u64; 8];
                now.iter_mut().zip(f).for_each(|(a, b)| *a = b.parse().unwrap_or(0));
                let Some(old) = self.before.insert(name.to_owned(), now) else { continue };
                let Some((busy, system, wait)) = cpu_shares(&old, &now) else { continue };
                if rest.is_empty() {
                    out.push(Reading::new("cpu/load", g, "Total load", Kind::Load, busy));
                    out.push(Reading::new("cpu/system", g, "System share", Kind::Load, system));
                    out.push(Reading::new("cpu/wait", g, "Waiting for disk", Kind::Load, wait));
                } else {
                    out.push(Reading::new(
                        format!("cpu/{rest}/load"),
                        "Processor threads",
                        format!("Thread {rest} load"),
                        Kind::Load,
                        busy,
                    ));
                }
            } else if let ("ctxt" | "intr", Some(v)) = (name, f.next().and_then(|v| v.parse().ok())) {
                let label = if name == "ctxt" { "Context switches per second" } else { "Interrupts per second" };
                if let Some(rate) = rates.per_second(name, v) {
                    out.push(Reading::new(format!("cpu/{name}"), g, label, Kind::Count, rate));
                }
            }
        }
        let (mut sum, mut top, mut n) = (0.0, 0.0f64, 0);
        for core in &facts.cores {
            let c = core.cpu;
            if let Some(mhz) = number(format!("{CPU}/cpu{c}/cpufreq/scaling_cur_freq")).map(|k| k / 1000.0) {
                sum += mhz;
                top = top.max(mhz);
                n += 1;
                out.push(Reading::new(
                    format!("cpu/{c}/clock"),
                    "Processor threads",
                    format!("Thread {c} clock"),
                    Kind::Clock,
                    mhz,
                ));
            }
        }
        if n > 0 {
            out.push(Reading::new("cpu/clock", g, "Average clock", Kind::Clock, sum / n as f64));
            out.push(Reading::new("cpu/clock_top", g, "Fastest clock", Kind::Clock, top));
        }
        if let Some(load) = text("/proc/loadavg") {
            for (v, label) in load.split(' ').zip(["1", "5", "15"]) {
                if let Ok(v) = v.parse::<f64>() {
                    // Shown as a share of the processor so it reads like the other loads.
                    let share = v / facts.cores.len().max(1) as f64 * 100.0;
                    let name = format!("Queue, {label} min average");
                    out.push(Reading::new(format!("cpu/avg{label}"), g, name, Kind::Load, share));
                }
            }
        }
        let throttle = format!("{CPU}/cpu0/thermal_throttle");
        if let Some(count) = number(format!("{throttle}/package_throttle_count")) {
            out.push(Reading::new("cpu/throttles", g, "Heat slowdowns since start", Kind::Count, count));
        }
        if let Some(ms) = number(format!("{throttle}/package_throttle_total_time_ms"))
            && let Some(rate) = rates.per_second("throttle", ms)
        {
            let share = (rate / 10.0).min(100.0);
            out.push(Reading::new("cpu/throttling", g, "Time slowed by heat", Kind::Load, share));
        }
        for (what, label) in [("cpu", "Processor"), ("memory", "Memory"), ("io", "Disk")] {
            let some = text(format!("/proc/pressure/{what}")).and_then(|s| {
                s.lines().next()?.split(' ').find_map(|f| f.strip_prefix("avg10="))?.parse().ok()
            });
            if let Some(v) = some {
                let name = format!("{label} pressure");
                out.push(Reading::new(format!("pressure/{what}"), "Pressure", name, Kind::Load, v));
            }
        }
    }
}

// ---------------------------------------------------------------- hwmon and thermal zones

struct Chip {
    dir: PathBuf,
    group: String,
    key: String,
    inputs: Vec<Input>,
}

struct Input {
    file: PathBuf,
    id: String,
    name: String,
    kind: Kind,
    scale: f64,
    limit: Option<f64>,
}

/// How often a chip should be asked. Laptop firmware answers slowly.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Pace {
    Fast,
    Slow,
    /// Repeats another driver's sensors; only read while someone is looking.
    Repeat,
}

fn pace(chip: &str, all: &HashSet<String>) -> Pace {
    match chip {
        "dell_smm" if all.contains("dell_ddv") => Pace::Repeat,
        "dell_smm" | "dell_ddv" | "alienware_wmi" => Pace::Slow,
        _ => Pace::Fast,
    }
}

fn chip_title(name: &str, device: &str) -> String {
    match name {
        "coretemp" | "k10temp" | "zenpower" => "Processor temperature".into(),
        "nvme" => format!("SSD {device}"),
        "drivetemp" => format!("Drive {device}"),
        "alienware_wmi" => "Alienware fans and heat".into(),
        "dell_ddv" => "Dell board sensors".into(),
        "dell_smm" => "Dell board sensors (older driver, same parts)".into(),
        "amdgpu" => "AMD graphics".into(),
        "nouveau" => "NVIDIA graphics".into(),
        n if n.starts_with("iwlwifi") => "Wi-Fi card".into(),
        n if n.starts_with("r8169") => "Wired network card".into(),
        n => n.replace('_', " "),
    }
}

/// Numbers repeated names so that four "Ambient" sensors can be told apart.
fn distinct(names: &mut [String]) {
    let mut total: HashMap<String, usize> = HashMap::new();
    names.iter().for_each(|n| *total.entry(n.clone()).or_default() += 1);
    let mut seen: HashMap<String, usize> = HashMap::new();
    for n in names {
        if total[n.as_str()] > 1 {
            let i = seen.entry(n.clone()).or_default();
            *i += 1;
            *n = format!("{n} {i}");
        }
    }
}

fn scan_chip(dir: &Path) -> Option<(String, Chip)> {
    let name = text(dir.join("name"))?;
    // Batteries, adapters and USB-C ports are read from power_supply instead.
    let device = fs::canonicalize(dir.join("device")).ok();
    if device.as_ref().is_some_and(|d| d.to_string_lossy().contains("/power_supply/")) {
        return None;
    }
    let base = device
        .as_ref()
        .and_then(|d| Some(d.file_name()?.to_string_lossy().into_owned()))
        .unwrap_or_default();
    let mut found: Vec<(String, u32, Input)> = Vec::new();
    for file in names(&dir.to_string_lossy()) {
        let Some((sensor, tail)) = file.rsplit_once('_') else { continue };
        if tail != "input" && !(tail == "average" && sensor.starts_with("power")) {
            continue;
        }
        let digits = sensor.trim_start_matches(|c: char| c.is_ascii_alphabetic());
        let kind_name = &sensor[..sensor.len() - digits.len()];
        let (kind, scale, plain) = match kind_name {
            "temp" => (Kind::Temp, 1000.0, "Temperature"),
            "fan" => (Kind::Fan, 1.0, "Fan"),
            "in" => (Kind::Volt, 1000.0, "Voltage"),
            "curr" => (Kind::Current, 1000.0, "Current"),
            "power" => (Kind::Power, 1e6, "Power"),
            "freq" => (Kind::Clock, 1e6, "Clock"),
            _ => continue,
        };
        let limit = ["crit", "max"].iter().find_map(|k| {
            let v = number(dir.join(format!("{sensor}_{k}")))? / scale;
            (kind == Kind::Temp && (30.0..=130.0).contains(&v)).then_some(v)
        });
        let label = text(dir.join(format!("{sensor}_label"))).map(|l| match l.as_str() {
            l if l.starts_with("Package id") => "Whole package".to_owned(),
            "Composite" => "Drive temperature".to_owned(),
            "SODIMM" => "Memory modules".to_owned(),
            "Video" => "Graphics".to_owned(),
            "Unknown" => "Unnamed sensor".to_owned(),
            l => l.to_owned(),
        });
        found.push((
            kind_name.to_owned(),
            digits.parse().unwrap_or(0),
            Input {
                file: dir.join(&file),
                id: format!("hw/{name}/{base}/{sensor}"),
                name: label.unwrap_or_else(|| plain.to_owned()),
                kind,
                scale,
                limit,
            },
        ));
    }
    if found.is_empty() {
        return None;
    }
    found.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    let mut inputs: Vec<Input> = found.into_iter().map(|f| f.2).collect();
    let mut labels: Vec<String> = inputs.iter().map(|i| i.name.clone()).collect();
    distinct(&mut labels);
    inputs.iter_mut().zip(labels).for_each(|(i, l)| i.name = l);
    let chip = Chip { dir: dir.to_owned(), group: chip_title(&name, &base), key: name.clone(), inputs };
    Some((name, chip))
}

#[derive(Default)]
pub struct Hwmon {
    chips: Vec<Chip>,
    present: HashSet<String>,
}

impl Hwmon {
    pub fn discover(&mut self) {
        self.chips.clear();
        self.present.clear();
        for n in names("/sys/class/hwmon") {
            if let Some((name, chip)) = scan_chip(&Path::new("/sys/class/hwmon").join(n)) {
                self.present.insert(name);
                self.chips.push(chip);
            }
        }
    }

    pub fn read(&self, wanted: Pace, out: &mut Vec<Reading>) {
        for chip in &self.chips {
            if pace(&chip.key, &self.present) != wanted
                || text(chip.dir.join("device/power/runtime_status")).as_deref() == Some("suspended")
            {
                continue;
            }
            for i in &chip.inputs {
                let Some(v) = number(&i.file).map(|v| v / i.scale) else { continue };
                // Firmware reports odd values such as 0 °C for parts that aren't there.
                if i.kind == Kind::Temp && !(0.5..=150.0).contains(&v) {
                    continue;
                }
                out.push(Reading::new(&*i.id, &chip.group, &*i.name, i.kind, v).limit(i.limit));
            }
        }
    }
}

pub fn thermal_zones(out: &mut Vec<Reading>) {
    for zone in names("/sys/class/thermal") {
        if !zone.starts_with("thermal_zone") {
            continue;
        }
        let dir = Path::new("/sys/class/thermal").join(&zone);
        let Some(kind) = text(dir.join("type")) else { continue };
        // The first is a policy value, not a sensor; the others are read through hwmon.
        if kind.starts_with("INT3400") || kind == "x86_pkg_temp" || kind.starts_with("iwlwifi") {
            continue;
        }
        let name = match kind.as_str() {
            "TSKN" => "Laptop surface (TSKN)".into(),
            "TMEM" => "Memory area (TMEM)".into(),
            "NGFF" => "SSD area (NGFF)".into(),
            "VIDE" => "Graphics area (VIDE)".into(),
            "TCPU" => "Processor (TCPU)".into(),
            "TCPU_PCI" => "Processor, second sensor".into(),
            "MEM1" => "Memory slot 1".into(),
            "MEM2" => "Memory slot 2".into(),
            other => other.to_owned(),
        };
        if let Some(v) = number(dir.join("temp")).map(|v| v / 1000.0)
            && (0.5..=150.0).contains(&v)
        {
            out.push(Reading::new(format!("zone/{kind}/{zone}"), "Laptop zones", name, Kind::Temp, v));
        }
    }
}

// ---------------------------------------------------------------- memory

pub fn memory(info: &str, out: &mut Vec<Reading>) {
    let all: HashMap<&str, f64> = info
        .lines()
        .filter_map(|l| {
            let (k, v) = l.split_once(':')?;
            Some((k, v.split_ascii_whitespace().next()?.parse::<f64>().ok()? * 1024.0))
        })
        .collect();
    let get = |k: &str| all.get(k).copied().unwrap_or(0.0);
    let total = get("MemTotal");
    if total <= 0.0 {
        return;
    }
    let used = total - get("MemAvailable");
    let g = "Memory";
    out.push(Reading::new("mem/load", g, "In use, share", Kind::Load, used / total * 100.0));
    let swap = get("SwapTotal");
    if swap > 0.0 {
        let share = (swap - get("SwapFree")) / swap * 100.0;
        out.push(Reading::new("mem/swap_load", g, "Swap in use, share", Kind::Load, share));
    }
    for (id, name, v) in [
        ("used", "In use", used),
        ("available", "Available", get("MemAvailable")),
        ("cached", "Cached files", get("Cached") + get("Buffers") + get("SReclaimable") - get("Shmem")),
        ("free", "Completely free", get("MemFree")),
        ("shared", "Shared", get("Shmem")),
        ("total", "Installed for use", total),
        ("dirty", "Waiting to be written", get("Dirty") + get("Writeback")),
        ("kernel", "Used by the kernel", get("SUnreclaim") + get("KernelStack") + get("PageTables")),
        ("committed", "Promised to programs", get("Committed_AS")),
        ("swap_used", "Swap in use", swap - get("SwapFree")),
        ("swap_total", "Swap size", swap),
        ("zswap", "Compressed swap in memory", get("Zswap")),
    ] {
        out.push(Reading::new(format!("mem/{id}"), g, name, Kind::Data, v.max(0.0)));
    }
}

// ---------------------------------------------------------------- storage

#[derive(Clone, Debug, Default)]
pub struct Drive {
    pub name: String,
    pub model: String,
    pub size: f64,
    pub kind: String,
}

pub fn drives() -> Vec<Drive> {
    names("/sys/block")
        .into_iter()
        .filter(|n| !["loop", "ram", "zram", "dm-", "sr", "fd"].iter().any(|p| n.starts_with(p)))
        .filter_map(|name| {
            let dir = format!("/sys/block/{name}");
            let size = number(format!("{dir}/size"))? * 512.0;
            if size <= 0.0 {
                return None;
            }
            let model = match text(format!("{dir}/md/level")) {
                Some(level) => {
                    let parts = names(&format!("{dir}/slaves")).join(" + ");
                    format!("{} of {parts}", level.to_uppercase().replace("RAID", "RAID "))
                }
                None => text(format!("{dir}/device/model")).unwrap_or_else(|| name.clone()),
            };
            let kind = if name.starts_with("md") {
                "Combined drive"
            } else if name.starts_with("nvme") {
                "NVMe SSD"
            } else if text(format!("{dir}/removable")).as_deref() == Some("1") {
                "Removable drive"
            } else if text(format!("{dir}/queue/rotational")).as_deref() == Some("1") {
                "Hard drive"
            } else {
                "SSD"
            };
            Some(Drive { name, model, size, kind: kind.into() })
        })
        .collect()
}

pub fn disk_activity(stats: &str, drives: &[Drive], rates: &mut Rates, out: &mut Vec<Reading>) {
    let (mut read, mut written, mut any) = (0.0, 0.0, false);
    for line in stats.lines() {
        let f: Vec<&str> = line.split_ascii_whitespace().collect();
        let Some(drive) = f.get(2).and_then(|n| drives.iter().find(|d| d.name == **n)) else { continue };
        let v = |i: usize| f.get(i).and_then(|s| s.parse::<f64>().ok()).unwrap_or(0.0);
        let g = format!("Drive {}", drive.name);
        let n = &drive.name;
        let mut rate = |what: &str, value: f64| rates.per_second(&format!("disk/{n}/{what}"), value);
        if let (Some(r), Some(w)) = (rate("r", v(5) * 512.0), rate("w", v(9) * 512.0)) {
            out.push(Reading::new(format!("disk/{n}/read"), &g, "Read speed", Kind::Rate, r));
            out.push(Reading::new(format!("disk/{n}/write"), &g, "Write speed", Kind::Rate, w));
            // A RAID volume repeats what its member drives already count.
            if !n.starts_with("md") {
                (read, written, any) = (read + r, written + w, true);
            }
        }
        if let Some(ms) = rate("busy", v(12)) {
            out.push(Reading::new(format!("disk/{n}/busy"), &g, "Active time", Kind::Load, (ms / 10.0).min(100.0)));
        }
        if let (Some(ops), Some(ms)) = (rate("ops", v(3) + v(7)), rate("time", v(6) + v(10))) {
            out.push(Reading::new(format!("disk/{n}/ops"), &g, "Requests per second", Kind::Count, ops));
            let wait = if ops > 0.0 { ms / ops } else { 0.0 };
            out.push(Reading::new(format!("disk/{n}/wait"), &g, "Average wait, microseconds", Kind::Count, wait * 1000.0));
        }
    }
    if any {
        out.push(Reading::new("disk/read", "All drives", "Read speed", Kind::Rate, read));
        out.push(Reading::new("disk/write", "All drives", "Write speed", Kind::Rate, written));
    }
}

#[derive(Clone, Debug)]
pub struct Volume {
    pub device: String,
    pub mount: String,
    pub kind: String,
    pub total: f64,
    pub free: f64,
}

pub fn volumes() -> Vec<Volume> {
    let mut seen = HashSet::new();
    fs::read_to_string("/proc/mounts")
        .unwrap_or_default()
        .lines()
        .filter_map(|l| {
            let f: Vec<&str> = l.split(' ').collect();
            // Only local disks: asking a network share that is away can hang.
            let (device, mount, kind) = (*f.first()?, *f.get(1)?, *f.get(2)?);
            if !device.starts_with("/dev/") || device.starts_with("/dev/loop") || kind.starts_with("fuse.") {
                return None;
            }
            if !seen.insert(device.to_owned()) {
                return None;
            }
            let mount = mount.replace("\\040", " ");
            let s = rustix::fs::statvfs(mount.as_str()).ok()?;
            let unit = if s.f_frsize == 0 { s.f_bsize } else { s.f_frsize } as f64;
            Some(Volume {
                device: device.trim_start_matches("/dev/").into(),
                mount,
                kind: kind.into(),
                total: s.f_blocks as f64 * unit,
                free: s.f_bavail as f64 * unit,
            })
        })
        .collect()
}

// ---------------------------------------------------------------- network

#[derive(Clone, Debug, Default)]
pub struct Link {
    pub name: String,
    pub kind: &'static str,
    pub up: bool,
    pub speed: Option<f64>,
    /// Wi-Fi signal strength in percent.
    pub signal: Option<f64>,
    pub addresses: Vec<String>,
}

/// Signal strength in percent and speed in Mb/s from NetworkManager's list of networks,
/// where a star marks the one in use.
pub fn wifi(report: &str) -> (Option<f64>, Option<f64>) {
    let used = report.lines().find_map(|l| l.strip_prefix("*:")).and_then(|l| l.split_once(':'));
    let Some((signal, rate)) = used else { return (None, None) };
    (signal.parse().ok(), rate.split(' ').next().and_then(|r| r.parse().ok()))
}

fn ask_wifi(name: &str) -> (Option<f64>, Option<f64>) {
    let done = std::process::Command::new("/usr/bin/nmcli")
        .args(["-w", "2", "-t", "-f", "IN-USE,SIGNAL,RATE", "device", "wifi", "list", "ifname", name, "--rescan", "no"])
        .env("LC_ALL", "C")
        .output();
    done.map(|o| wifi(&String::from_utf8_lossy(&o.stdout))).unwrap_or_default()
}

fn addresses() -> HashMap<String, Vec<String>> {
    let mut out: HashMap<String, Vec<String>> = HashMap::new();
    let mut list: *mut libc::ifaddrs = std::ptr::null_mut();
    // SAFETY: getifaddrs fills `list`, which stays valid until freeifaddrs below. Each
    // address is read as the type its family names.
    unsafe {
        if libc::getifaddrs(&mut list) != 0 {
            return out;
        }
        let mut at = list;
        while !at.is_null() {
            let item = &*at;
            if !item.ifa_addr.is_null() {
                let name = std::ffi::CStr::from_ptr(item.ifa_name).to_string_lossy().into_owned();
                let ip: Option<std::net::IpAddr> = match (*item.ifa_addr).sa_family as i32 {
                    libc::AF_INET => {
                        let a = std::ptr::read_unaligned(item.ifa_addr.cast::<libc::sockaddr_in>());
                        Some(std::net::Ipv4Addr::from(u32::from_be(a.sin_addr.s_addr)).into())
                    }
                    libc::AF_INET6 => {
                        let a = std::ptr::read_unaligned(item.ifa_addr.cast::<libc::sockaddr_in6>());
                        Some(std::net::Ipv6Addr::from(a.sin6_addr.s6_addr).into())
                    }
                    _ => None,
                };
                if let Some(ip) = ip {
                    out.entry(name).or_default().push(ip.to_string());
                }
            }
            at = item.ifa_next;
        }
        libc::freeifaddrs(list);
    }
    out
}

pub fn links() -> Vec<Link> {
    let mut ips = addresses();
    let mut all: Vec<Link> = names("/sys/class/net")
        .into_iter()
        .filter(|n| n != "lo")
        .map(|name| {
            let dir = PathBuf::from("/sys/class/net").join(&name);
            let real = dir.join("device").exists();
            let up = text(dir.join("operstate")).as_deref() == Some("up");
            let wireless = dir.join("wireless").exists();
            let (signal, rate) = if wireless && up { ask_wifi(&name) } else { (None, None) };
            Link {
                kind: match (real, wireless) {
                    (_, true) => "Wi-Fi",
                    (true, _) => "Wired",
                    _ => "Virtual",
                },
                up,
                signal,
                speed: number(dir.join("speed")).filter(|s| *s > 0.0 && real).or(rate),
                addresses: ips.remove(&name).unwrap_or_default(),
                name,
            }
        })
        .collect();
    all.sort_by_key(|l| (l.kind == "Virtual", !l.up));
    all
}

/// Received and sent bytes, then errors and drops, per interface from /proc/net/dev. One
/// read there is far cheaper than a file per counter.
pub fn traffic(table: &str) -> HashMap<&str, (f64, f64, f64)> {
    table
        .lines()
        .filter_map(|l| {
            let (name, rest) = l.split_once(':')?;
            let v: Vec<f64> = rest.split_ascii_whitespace().filter_map(|n| n.parse().ok()).collect();
            // Receive: bytes packets errs drop fifo frame compressed multicast. Send: the same first four.
            (v.len() >= 12).then(|| (name.trim(), (v[0], v[8], v[2] + v[3] + v[10] + v[11])))
        })
        .collect()
}

pub fn network(links: &[Link], rates: &mut Rates, out: &mut Vec<Reading>) {
    let table = fs::read_to_string("/proc/net/dev").unwrap_or_default();
    let table = traffic(&table);
    let (mut down, mut up, mut any) = (0.0, 0.0, false);
    for link in links {
        let n = &link.name;
        let g = format!("{} network {n}", link.kind);
        let Some(&(rx, tx, bad)) = table.get(n.as_str()) else { continue };
        let r = rates.per_second(&format!("net/{n}/r"), rx);
        let t = rates.per_second(&format!("net/{n}/t"), tx);
        if let (Some(r), Some(t)) = (r, t) {
            out.push(Reading::new(format!("net/{n}/down"), &g, "Download", Kind::Rate, r));
            out.push(Reading::new(format!("net/{n}/up"), &g, "Upload", Kind::Rate, t));
            // Virtual networks pass their traffic on through a real card.
            if link.kind != "Virtual" {
                (down, up, any) = (down + r, up + t, true);
            }
        }
        out.push(Reading::new(format!("net/{n}/rx"), &g, "Received since start", Kind::Data, rx));
        out.push(Reading::new(format!("net/{n}/tx"), &g, "Sent since start", Kind::Data, tx));
        out.push(Reading::new(format!("net/{n}/bad"), &g, "Errors and drops", Kind::Count, bad));
        if let Some(share) = link.signal {
            out.push(Reading::new(format!("net/{n}/signal"), &g, "Signal strength", Kind::Load, share));
        }
    }
    if any {
        out.push(Reading::new("net/down", "All networks", "Download", Kind::Rate, down));
        out.push(Reading::new("net/up", "All networks", "Upload", Kind::Rate, up));
    }
}

// ---------------------------------------------------------------- batteries and ports

#[derive(Clone, Debug, Default)]
pub struct Battery {
    pub name: String,
    pub model: String,
    pub status: String,
    pub plugged: bool,
    /// Full charge now as a share of the full charge when new.
    pub health: Option<f64>,
    pub cycles: Option<f64>,
    pub full_wh: Option<f64>,
    pub design_wh: Option<f64>,
    pub made: Option<String>,
    /// Charging starts below and stops at these levels, where the driver tells.
    pub starts_at: Option<f64>,
    pub stops_at: Option<f64>,
}

fn uevent(path: &Path) -> BTreeMap<String, String> {
    fs::read_to_string(path.join("uevent"))
        .unwrap_or_default()
        .lines()
        .filter_map(|l| {
            let (k, v) = l.split_once('=')?;
            Some((k.strip_prefix("POWER_SUPPLY_").unwrap_or(k).to_owned(), v.to_owned()))
        })
        .collect()
}

pub fn supply(name: &str, all: &BTreeMap<String, String>, out: &mut Vec<Reading>) -> Option<Battery> {
    let num = |k: &str| all.get(k)?.parse::<f64>().ok();
    let micro = |k: &str| num(k).map(|v| v / 1e6);
    let kind = all.get("TYPE")?.as_str();
    let volts = micro("VOLTAGE_NOW");
    if kind == "USB" {
        let port = name.rsplit(':').next().unwrap_or(name).trim_start_matches('0');
        let g = "USB-C ports";
        if let Some(v) = volts {
            out.push(Reading::new(format!("usb/{name}/v"), g, format!("Port {port} voltage"), Kind::Volt, v));
        }
        if let Some(a) = micro("CURRENT_NOW") {
            out.push(Reading::new(format!("usb/{name}/a"), g, format!("Port {port} current"), Kind::Current, a));
            let w = a * volts.unwrap_or(0.0);
            out.push(Reading::new(format!("usb/{name}/w"), g, format!("Port {port} power"), Kind::Power, w));
        }
        return None;
    }
    // Wireless mice and keyboards are batteries too, but not this computer's.
    if kind != "Battery" || all.get("SCOPE").map(String::as_str) == Some("Device") {
        return None;
    }
    let g = "Battery";
    let id = |s: &str| format!("bat/{name}/{s}");
    let design_volts = micro("VOLTAGE_MIN_DESIGN").or(volts).unwrap_or(0.0);
    let wh = |charge: &str, energy: &str| micro(energy).or_else(|| Some(micro(charge)? * design_volts));
    let (now, full, design) =
        (wh("CHARGE_NOW", "ENERGY_NOW"), wh("CHARGE_FULL", "ENERGY_FULL"), wh("CHARGE_FULL_DESIGN", "ENERGY_FULL_DESIGN"));
    if let Some(v) = num("CAPACITY") {
        out.push(Reading::new(id("level"), g, "Charge", Kind::Load, v));
    }
    if let Some(v) = volts {
        out.push(Reading::new(id("volts"), g, "Voltage", Kind::Volt, v));
    }
    let amps = micro("CURRENT_NOW").map(f64::abs);
    if let Some(a) = amps {
        out.push(Reading::new(id("amps"), g, "Current", Kind::Current, a));
    }
    if let Some(w) = micro("POWER_NOW").map(f64::abs).or_else(|| Some(amps? * volts?)) {
        out.push(Reading::new(id("watts"), g, "Power in or out", Kind::Power, w));
    }
    if let Some(t) = num("TEMP") {
        out.push(Reading::new(id("temp"), g, "Battery temperature", Kind::Temp, t / 10.0).limit(Some(60.0)));
    }
    if now.is_some() && design.is_some() {
        let health = full.zip(design).filter(|(_, d)| *d > 0.0).map(|(f, d)| f / d * 100.0);
        if let Some(h) = health {
            out.push(Reading::new(id("health"), g, "Health compared with new", Kind::Load, h));
        }
    }
    let made = num("MANUFACTURE_YEAR").filter(|y| *y > 2000.0).map(|y| {
        let month = num("MANUFACTURE_MONTH").unwrap_or(0.0);
        if month > 0.0 { format!("{y:.0}-{month:02.0}") } else { format!("{y:.0}") }
    });
    Some(Battery {
        name: name.into(),
        model: format!(
            "{} {}",
            all.get("MANUFACTURER").map_or("", String::as_str),
            all.get("MODEL_NAME").map_or("", String::as_str)
        )
        .trim()
        .to_owned(),
        starts_at: number(format!("/sys/class/power_supply/{name}/charge_control_start_threshold")),
        stops_at: number(format!("/sys/class/power_supply/{name}/charge_control_end_threshold")),
        status: all.get("STATUS").cloned().unwrap_or_default(),
        plugged: false,
        health: full.zip(design).filter(|(_, d)| *d > 0.0).map(|(f, d)| f / d * 100.0),
        cycles: num("CYCLE_COUNT").filter(|c| *c > 0.0),
        full_wh: full,
        design_wh: design,
        made,
    })
}

pub fn supplies(out: &mut Vec<Reading>) -> Vec<Battery> {
    let (mut found, mut plugged) = (Vec::new(), false);
    for name in names("/sys/class/power_supply") {
        let all = uevent(&Path::new("/sys/class/power_supply").join(&name));
        if all.get("TYPE").map(String::as_str) == Some("Mains") {
            plugged |= all.get("ONLINE").map(String::as_str) == Some("1");
        }
        found.extend(supply(&name, &all, out));
    }
    found.iter_mut().for_each(|b| b.plugged = plugged);
    found
}

// ---------------------------------------------------------------- graphics

#[derive(Clone, Debug, Default)]
pub struct GpuFacts {
    pub id: String,
    pub name: String,
    pub details: Vec<(String, String)>,
    /// Why the card is running below its top speed right now.
    pub held_back: Vec<&'static str>,
    pub asleep: bool,
}

#[derive(Default)]
pub struct Gpu {
    nvml: Option<Nvml>,
    tried: Option<Instant>,
    /// Answers that take the driver long, kept for a few seconds.
    slow_at: Option<Instant>,
    slow: Vec<Reading>,
    details: HashMap<u32, Vec<(String, String)>>,
    pub memory_by_pid: HashMap<i32, u64>,
}

struct Card {
    name: String,
    dir: PathBuf,
    vendor: String,
}

fn cards() -> Vec<Card> {
    names("/sys/class/drm")
        .into_iter()
        .filter(|n| n.strip_prefix("card").is_some_and(|r| !r.is_empty() && r.bytes().all(|b| b.is_ascii_digit())))
        .filter_map(|name| {
            let dir = PathBuf::from("/sys/class/drm").join(&name);
            Some(Card { vendor: text(dir.join("device/vendor"))?, name, dir })
        })
        .collect()
}

fn held_back(r: ThrottleReasons) -> Vec<&'static str> {
    [
        (ThrottleReasons::SW_POWER_CAP, "Power limit"),
        (ThrottleReasons::SW_THERMAL_SLOWDOWN, "Heat (driver)"),
        (ThrottleReasons::HW_THERMAL_SLOWDOWN, "Heat (hardware)"),
        (ThrottleReasons::HW_POWER_BRAKE_SLOWDOWN, "Power supply"),
        (ThrottleReasons::GPU_IDLE, "Idle"),
    ]
    .into_iter()
    .filter(|(flag, _)| r.contains(*flag))
    .map(|(_, label)| label)
    .collect()
}

impl Gpu {
    pub fn read(&mut self, rates: &mut Rates, out: &mut Vec<Reading>) -> Vec<GpuFacts> {
        let mut found = Vec::new();
        for card in cards() {
            let asleep = text(card.dir.join("device/power/runtime_status")).as_deref() == Some("suspended");
            match card.vendor.as_str() {
                "0x10de" => {
                    // Asking a sleeping card anything would wake it and use battery.
                    if asleep {
                        self.memory_by_pid.clear();
                        found.push(GpuFacts { id: "nv0".into(), name: "NVIDIA graphics".into(), asleep, ..Default::default() });
                    } else {
                        found.extend(self.nvidia(out));
                    }
                }
                "0x8086" => found.push(intel(&card, rates, out)),
                "0x1002" => found.push(amd(&card, asleep, out)),
                _ => {}
            }
        }
        // The dedicated card first.
        found.sort_by_key(|g| g.id.starts_with("intel"));
        found
    }

    fn nvidia(&mut self, out: &mut Vec<Reading>) -> Vec<GpuFacts> {
        if self.nvml.is_none() && self.tried.is_none_or(|t| t.elapsed().as_secs() >= 30) {
            self.tried = Some(Instant::now());
            self.nvml = Nvml::init()
                .or_else(|_| Nvml::builder().lib_path("libnvidia-ml.so.1".as_ref()).init())
                .ok();
        }
        let Some(nvml) = &self.nvml else { return Vec::new() };
        let mut found = Vec::new();
        let refresh = self.slow_at.is_none_or(|t| t.elapsed().as_millis() >= 2900);
        if refresh {
            self.slow_at = Some(Instant::now());
            self.slow.clear();
            self.memory_by_pid.clear();
        }
        for i in 0..nvml.device_count().unwrap_or(0) {
            let Ok(d) = nvml.device_by_index(i) else { continue };
            let name = d.name().unwrap_or_else(|_| "NVIDIA graphics".into());
            let g = name.trim_start_matches("NVIDIA ").to_owned();
            let id = |s: &str| format!("gpu/nv{i}/{s}");
            let mut add = |s: &str, label: &str, kind: Kind, v: Option<f64>, limit: Option<f64>| {
                if let Some(v) = v {
                    out.push(Reading::new(id(s), &g, label, kind, v).limit(limit));
                }
            };
            let use_ = d.utilization_rates().ok();
            add("load", "Load", Kind::Load, use_.as_ref().map(|u| u.gpu as f64), None);
            add("memory_bus", "Memory bus load", Kind::Load, use_.map(|u| u.memory as f64), None);
            let slow = d.temperature_threshold(TemperatureThreshold::Slowdown).ok().map(|t| t as f64);
            let slow = slow.filter(|t| (60.0..=120.0).contains(t));
            add("temp", "Core temperature", Kind::Temp, d.temperature(TemperatureSensor::Gpu).ok().map(f64::from), slow);
            add("watts", "Power draw", Kind::Power, d.power_usage().ok().map(|w| w as f64 / 1000.0), None);
            for (clock, s, label) in [
                (Clock::Graphics, "clock", "Core clock"),
                (Clock::Memory, "memory_clock", "Memory clock"),
                (Clock::SM, "shader_clock", "Shader clock"),
                (Clock::Video, "video_clock", "Video clock"),
            ] {
                add(s, label, Kind::Clock, d.clock_info(clock).ok().map(f64::from), None);
            }
            let mem = d.memory_info().ok();
            if let Some(m) = &mem {
                add("memory", "Memory in use", Kind::Data, Some(m.used as f64), None);
                add("memory_total", "Memory size", Kind::Data, Some(m.total as f64), None);
                add("memory_load", "Memory in use, share", Kind::Load, Some(m.used as f64 / m.total.max(1) as f64 * 100.0), None);
            }
            for fan in 0..d.num_fans().unwrap_or(0) {
                add(&format!("fan{fan}"), &format!("Fan {} speed", fan + 1), Kind::Load, d.fan_speed(fan).ok().map(f64::from), None);
            }
            found.push(GpuFacts {
                id: format!("nv{i}"),
                name,
                held_back: d.current_throttle_reasons().map(held_back).unwrap_or_default(),
                ..Default::default()
            });
            if !refresh {
                continue;
            }
            let slow = &mut self.slow;
            let mut add = |s: &str, label: &str, kind: Kind, v: Option<f64>| {
                slow.extend(v.map(|v| Reading::new(id(s), &g, label, kind, v)));
            };
            add("encoder", "Video encoder", Kind::Load, d.encoder_utilization().ok().map(|u| u.utilization as f64));
            add("decoder", "Video decoder", Kind::Load, d.decoder_utilization().ok().map(|u| u.utilization as f64));
            let kb = |c| d.pcie_throughput(c).ok().map(|v| v as f64 * 1000.0);
            add("pcie_out", "Slot traffic, sent", Kind::Rate, kb(PcieUtilCounter::Send));
            add("pcie_in", "Slot traffic, received", Kind::Rate, kb(PcieUtilCounter::Receive));
            for p in d.running_graphics_processes().unwrap_or_default().into_iter().chain(d.running_compute_processes().unwrap_or_default()) {
                if let nvml_wrapper::enums::device::UsedGpuMemory::Used(bytes) = p.used_gpu_memory {
                    let slot = self.memory_by_pid.entry(p.pid as i32).or_default();
                    *slot = (*slot).max(bytes);
                }
            }
            let mut details: Vec<(String, String)> = Vec::new();
            let mut fact = |k: &str, v: Option<String>| details.extend(v.map(|v| (k.to_owned(), v)));
            fact("Driver", nvml.sys_driver_version().ok());
            fact("Card firmware", d.vbios_version().ok());
            fact("Power limit", d.enforced_power_limit().ok().map(|w| format!("{:.0} W", w as f64 / 1000.0)));
            fact("Power state", d.performance_state().ok().map(|s| format!("P{}", s.as_c())));
            if let (Ok(gen_), Ok(width), Ok(top), Ok(wide)) = (
                d.current_pcie_link_gen(),
                d.current_pcie_link_width(),
                d.max_pcie_link_gen(),
                d.max_pcie_link_width(),
            ) {
                fact("Slot link", Some(format!("Gen {gen_} x{width} (up to Gen {top} x{wide})")));
            }
            if let (Ok(core), Ok(memory)) = (d.max_clock_info(Clock::Graphics), d.max_clock_info(Clock::Memory)) {
                fact("Top clocks", Some(format!("{core} MHz core, {memory} MHz memory")));
            }
            self.details.insert(i, details);
        }
        out.extend(self.slow.iter().cloned());
        for (i, gpu) in found.iter_mut().enumerate() {
            gpu.details = self.details.get(&(i as u32)).cloned().unwrap_or_default();
        }
        found
    }
}

fn intel(card: &Card, rates: &mut Rates, out: &mut Vec<Reading>) -> GpuFacts {
    let gt = card.dir.join("gt/gt0");
    let id = |s: &str| format!("gpu/intel-{}/{s}", card.name);
    let g = "Intel graphics";
    // The share of time the graphics unit was not in its deepest sleep.
    if let Some(ms) = number(gt.join("rc6_residency_ms"))
        && let Some(asleep) = rates.per_second(&id("rc6"), ms)
    {
        out.push(Reading::new(id("load"), g, "Awake time", Kind::Load, (100.0 - asleep / 10.0).clamp(0.0, 100.0)));
    }
    if let Some(v) = number(gt.join("rps_act_freq_mhz")) {
        out.push(Reading::new(id("clock"), g, "Core clock", Kind::Clock, v));
    }
    let mut details = Vec::new();
    if let Some(top) = number(gt.join("rps_max_freq_mhz")) {
        details.push(("Top clock".into(), format!("{top:.0} MHz")));
    }
    if let Some(driver) = fs::read_link(card.dir.join("device/driver")).ok().and_then(|p| Some(p.file_name()?.to_string_lossy().into_owned())) {
        details.push(("Driver".into(), driver));
    }
    let held = [("pl1", "Power limit"), ("thermal", "Heat"), ("prochot", "Processor heat"), ("ratl", "Average heat limit")];
    let held_back = held
        .into_iter()
        .filter(|(f, _)| text(gt.join(format!("throttle_reason_{f}"))).as_deref() == Some("1"))
        .map(|(_, l)| l)
        .collect();
    GpuFacts { id: format!("intel-{}", card.name), name: g.into(), details, held_back, asleep: false }
}

fn amd(card: &Card, asleep: bool, out: &mut Vec<Reading>) -> GpuFacts {
    let id = |s: &str| format!("gpu/amd-{}/{s}", card.name);
    let dev = card.dir.join("device");
    let g = "AMD graphics";
    if !asleep {
        if let Some(v) = number(dev.join("gpu_busy_percent")) {
            out.push(Reading::new(id("load"), g, "Load", Kind::Load, v));
        }
        if let (Some(used), Some(total)) = (number(dev.join("mem_info_vram_used")), number(dev.join("mem_info_vram_total"))) {
            out.push(Reading::new(id("memory"), g, "Memory in use", Kind::Data, used));
            out.push(Reading::new(id("memory_total"), g, "Memory size", Kind::Data, total));
        }
    }
    GpuFacts { id: format!("amd-{}", card.name), name: g.into(), asleep, ..Default::default() }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn find<'a>(out: &'a [Reading], id: &str) -> &'a Reading {
        out.iter().find(|r| r.id == id).unwrap_or_else(|| panic!("no {id}"))
    }

    #[test]
    fn cpu_lists_and_shares() {
        assert_eq!(cpu_list("0-2,5\n"), [0, 1, 2, 5]);
        assert!(cpu_list("").is_empty());
        let old = [0; 8];
        assert_eq!(cpu_shares(&old, &[10, 0, 20, 60, 10, 0, 0, 0]), Some((30.0, 20.0, 10.0)));
        assert_eq!(cpu_shares(&old, &old), None);
    }

    #[test]
    fn interface_table() {
        let text = "Inter-|   Receive\n face |bytes    packets errs drop\n  eth0: 100 5 1 2 0 0 0 0 200 6 3 4 0 0 0 0\nbr0:7 1 0 0 0 0 0 0 9 1 0 0 0 0 0 0\n";
        let t = traffic(text);
        assert_eq!((t["eth0"], t["br0"], t.len()), ((100.0, 200.0, 10.0), (7.0, 9.0, 0.0), 2));
    }

    #[test]
    fn wifi_report() {
        assert_eq!(wifi(" :40:130 Mbit/s\n*:63:1200 Mbit/s\n"), (Some(63.0), Some(1200.0)));
        assert_eq!(wifi(""), (None, None));
    }

    #[test]
    fn repeated_labels_get_numbers() {
        let mut n = ["CPU", "Ambient", "Ambient"].map(String::from);
        distinct(&mut n);
        assert_eq!(n, ["CPU", "Ambient 1", "Ambient 2"]);
    }

    #[test]
    fn counters_that_restart_are_skipped() {
        let mut r = Rates::default();
        assert_eq!(r.per_second("a", 100.0), None);
        std::thread::sleep(std::time::Duration::from_millis(20));
        assert_eq!(r.per_second("a", 50.0), None);
        std::thread::sleep(std::time::Duration::from_millis(20));
        assert!(r.per_second("a", 60.0).unwrap() > 0.0);
    }

    #[test]
    fn memory_adds_up() {
        let mut out = Vec::new();
        memory("MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 400 kB\nSwapTotal: 200 kB\nSwapFree: 150 kB\n", &mut out);
        assert_eq!(find(&out, "mem/load").value, 60.0);
        assert_eq!(find(&out, "mem/swap_load").value, 25.0);
        out.clear();
        memory("", &mut out);
        assert!(out.is_empty());
    }

    #[test]
    fn chips_are_read_and_junk_is_dropped() {
        let dir = std::env::temp_dir().join(format!("axmon-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        for (f, v) in [
            ("name", "nct6775"), ("in0_input", "1056"), ("in0_label", "Vcore"), ("temp1_input", "45000"),
            ("temp1_crit", "100000"), ("temp2_input", "-128000"), ("fan1_input", "1200"), ("power1_average", "25000000"),
            ("power1_cap", "9"), ("temp10_input", "50000"),
        ] {
            fs::write(dir.join(f), v).unwrap();
        }
        let (name, chip) = scan_chip(&dir).unwrap();
        let hw = Hwmon { chips: vec![chip], present: [name].into() };
        let mut out = Vec::new();
        hw.read(Pace::Fast, &mut out);
        fs::remove_dir_all(&dir).unwrap();
        let got: Vec<_> = out.iter().map(|r| (r.name.as_str(), r.value, r.limit)).collect();
        assert_eq!(got, [
            ("Temperature 1", 45.0, Some(100.0)), ("Temperature 3", 50.0, None), ("Power", 25.0, None),
            ("Vcore", 1.056, None), ("Fan", 1200.0, None),
        ]);
    }

    #[test]
    fn battery_health_and_mouse() {
        let map = |s: &str| -> BTreeMap<String, String> {
            s.split(';').map(|p| p.split_once('=').unwrap()).map(|(a, b)| (a.into(), b.into())).collect()
        };
        let mut out = Vec::new();
        let b = supply("BAT0", &map("TYPE=Battery;CHARGE_FULL=5000000;CHARGE_FULL_DESIGN=10000000;CHARGE_NOW=4000000;VOLTAGE_MIN_DESIGN=10000000;VOLTAGE_NOW=12000000;CURRENT_NOW=-2000000;CAPACITY=80;TEMP=307"), &mut out).unwrap();
        assert_eq!((b.health, b.full_wh, b.design_wh), (Some(50.0), Some(50.0), Some(100.0)));
        assert_eq!(find(&out, "bat/BAT0/watts").value, 24.0);
        assert_eq!(find(&out, "bat/BAT0/temp").value, 30.7);
        out.clear();
        assert!(supply("mouse", &map("TYPE=Battery;SCOPE=Device;CAPACITY=50"), &mut out).is_none());
        assert!(out.is_empty());
    }

    #[test]
    fn raid_is_not_counted_twice() {
        let drives = ["nvme0n1", "md0"].map(|n| Drive { name: n.into(), ..Default::default() });
        let mut rates = Rates::default();
        let mut out = Vec::new();
        let stats = |n: u32| format!("259 0 nvme0n1 {n} 0 {n} 0 0 0 0 0 0 0 0\n9 0 md0 {n} 0 {n} 0 0 0 0 0 0 0 0\n9 1 other 1 1");
        disk_activity(&stats(0), &drives, &mut rates, &mut out);
        assert!(out.is_empty());
        std::thread::sleep(std::time::Duration::from_millis(30));
        disk_activity(&stats(1000), &drives, &mut rates, &mut out);
        let (all, one) = (find(&out, "disk/read").value, find(&out, "disk/nvme0n1/read").value);
        assert_eq!(all, one);
    }
}
