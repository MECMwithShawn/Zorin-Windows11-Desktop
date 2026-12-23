//! The background thread that gathers every reading and hands it to the window.
use crate::helper::SOCKET;
use crate::procs::{Process, Scanner};
use crate::sources::{self, *};
use crate::store::{Kind, Reading, Store};
use serde_json::Value;
use std::io::{BufRead, BufReader};
use std::os::unix::net::UnixStream;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

#[derive(Default, Clone)]
pub struct Facts {
    pub computer: String,
    pub bios: String,
    pub cpu: CpuFacts,
    pub gpus: Vec<GpuFacts>,
    pub drives: Vec<Drive>,
    pub volumes: Vec<Volume>,
    pub links: Vec<Link>,
    pub batteries: Vec<Battery>,
    pub memory_slots: Vec<Value>,
    pub drive_health: Value,
    /// Name to [value now, value from the factory].
    pub bios_settings: Value,
    pub uptime: f64,
    pub sensors_ready: Ready,
}

/// Whether the root-only readings are available.
#[derive(Default, Clone, Copy, PartialEq, Eq, Debug)]
pub enum Ready {
    #[default]
    Waiting,
    Live,
    /// The service isn't installed.
    Missing,
    /// Installed, but this account may not use it or it stopped.
    Refused,
}

pub struct Shared {
    pub store: Mutex<Store>,
    pub facts: Mutex<Facts>,
    pub processes: Mutex<Vec<Process>>,
    pub interval_ms: AtomicU64,
    pub want_processes: AtomicBool,
    pub want_repeats: AtomicBool,
}

pub fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
    m.lock().unwrap_or_else(PoisonError::into_inner)
}

#[derive(Default)]
struct Root {
    at: Option<Instant>,
    live: Value,
    memory: Vec<Value>,
    drives: Value,
    bios: Value,
    state: Ready,
}

/// Test builds can point this at a stand-in.
fn socket() -> PathBuf {
    #[cfg(feature = "shots")]
    if let Some(path) = std::env::var_os("RESOURCE_MONITOR_SOCKET") {
        return path.into();
    }
    SOCKET.into()
}

/// Keeps a connection to the sensor service, trying again if it goes away.
fn follow_root(root: Arc<Mutex<Root>>) {
    loop {
        match UnixStream::connect(socket()) {
            Ok(stream) => {
                let _ = stream.set_read_timeout(Some(Duration::from_secs(60)));
                for line in BufReader::new(stream).lines() {
                    let Ok(line) = line else { break };
                    let Ok(mut v) = serde_json::from_str::<Value>(&line) else { continue };
                    let mut r = lock(&root);
                    if let Value::Array(slots) = v["memory"].take() {
                        r.memory = slots;
                    }
                    if v["drives"].is_object() {
                        r.drives = v["drives"].take();
                    } else if v["bios"].is_object() {
                        r.bios = v["bios"].take();
                    } else {
                        r.live = v;
                        r.at = Some(Instant::now());
                        r.state = Ready::Live;
                    }
                }
                lock(&root).state = Ready::Refused;
            }
            Err(_) => {
                lock(&root).state = if socket().exists() { Ready::Refused } else { Ready::Missing };
            }
        }
        std::thread::sleep(Duration::from_secs(5));
    }
}

fn root_readings(live: &Value, facts: &CpuFacts, out: &mut Vec<Reading>) {
    let mut volts = Vec::new();
    for core in &facts.cores {
        if let Some(v) = live["volts"][core.cpu].as_f64() {
            volts.push(v);
            let name = format!("Thread {} voltage", core.cpu);
            out.push(Reading::new(format!("cpu/{}/volts", core.cpu), "Processor threads", name, Kind::Volt, v));
        }
    }
    if let Some(top) = volts.iter().copied().reduce(f64::max) {
        let mean = volts.iter().sum::<f64>() / volts.len() as f64;
        out.push(Reading::new("cpu/volts", "Processor", "Core voltage, average", Kind::Volt, mean));
        out.push(Reading::new("cpu/volts_top", "Processor", "Core voltage, highest", Kind::Volt, top));
    }
    for (zone, name) in [
        ("package-0", "Whole package power"),
        ("core", "Cores power"),
        ("uncore", "Built-in graphics power"),
        ("dram", "Memory power"),
        ("psys", "Whole platform power"),
    ] {
        if let Some(w) = live["watts"][zone].as_f64() {
            out.push(Reading::new(format!("cpu/watts/{zone}"), "Processor", name, Kind::Power, w));
        }
    }
}

pub fn start(interval_ms: u64, wake: impl Fn() + Send + 'static) -> Arc<Shared> {
    let shared = Arc::new(Shared {
        store: Mutex::default(),
        facts: Mutex::default(),
        processes: Mutex::default(),
        interval_ms: AtomicU64::new(interval_ms),
        want_processes: AtomicBool::new(false),
        want_repeats: AtomicBool::new(false),
    });
    let root = Arc::new(Mutex::new(Root::default()));
    let for_root = Arc::clone(&root);
    std::thread::spawn(move || follow_root(for_root));
    let ours = Arc::clone(&shared);
    std::thread::spawn(move || run(&ours, &root, wake));
    shared
}

fn due(last: &mut Option<Instant>, every: f64) -> bool {
    let yes = last.is_none_or(|t| t.elapsed().as_secs_f64() >= every);
    if yes {
        *last = Some(Instant::now());
    }
    yes
}

fn run(shared: &Shared, root: &Mutex<Root>, wake: impl Fn()) {
    let begun = Instant::now();
    let (mut cpu, mut gpu, mut hwmon, mut scanner) =
        (Cpu::default(), Gpu::default(), Hwmon::default(), Scanner::default());
    let mut rates = Rates::default();
    let mut facts = Facts {
        computer: ["sys_vendor", "product_name"]
            .iter()
            .filter_map(|f| text(format!("/sys/class/dmi/id/{f}")))
            .reduce(|a, b| if b.starts_with(&a) { b } else { format!("{a} {b}") })
            .unwrap_or_else(|| "This computer".into()),
        bios: text("/sys/class/dmi/id/bios_version").unwrap_or_default(),
        ..Default::default()
    };
    // Slow sources keep their last answer between visits so their graphs have no holes.
    let (mut slow, mut repeats): (Vec<Reading>, Vec<Reading>) = Default::default();
    let (mut slow_at, mut repeats_at, mut layout_at, mut space_at, mut procs_at) = (None, None, None, None, None);
    // Speeds and loads need two looks. Taking the first one now means the first sample is
    // already complete.
    facts.cpu = cpu_facts();
    facts.drives = drives();
    facts.links = links();
    let mut unused = Vec::new();
    cpu.read(&facts.cpu, &mut rates, &mut unused);
    gpu.read(&mut rates, &mut unused);
    disk_activity(&std::fs::read_to_string("/proc/diskstats").unwrap_or_default(), &facts.drives, &mut rates, &mut unused);
    network(&facts.links, &mut rates, &mut unused);
    std::thread::sleep(Duration::from_millis(250));
    loop {
        let tick = Instant::now();
        if due(&mut layout_at, 15.0) {
            hwmon.discover();
            facts.cpu = cpu_facts();
            facts.drives = drives();
        }
        if due(&mut space_at, 10.0) {
            facts.volumes = volumes();
            facts.links = links();
        }
        if due(&mut slow_at, 1.9) {
            slow.clear();
            hwmon.read(Pace::Slow, &mut slow);
            facts.batteries = supplies(&mut slow);
            thermal_zones(&mut slow);
        }
        if !shared.want_repeats.load(Relaxed) {
            repeats.clear();
            repeats_at = None;
        } else if due(&mut repeats_at, 5.0) {
            repeats.clear();
            hwmon.read(Pace::Repeat, &mut repeats);
        }
        let mut out = Vec::with_capacity(512);
        cpu.read(&facts.cpu, &mut rates, &mut out);
        {
            let r = lock(root);
            if r.at.is_some_and(|t| t.elapsed().as_secs() < 4) {
                root_readings(&r.live, &facts.cpu, &mut out);
            }
            facts.memory_slots.clone_from(&r.memory);
            facts.drive_health.clone_from(&r.drives);
            facts.bios_settings.clone_from(&r.bios);
            facts.sensors_ready = r.state;
        }
        hwmon.read(Pace::Fast, &mut out);
        out.extend(slow.iter().cloned());
        facts.gpus = gpu.read(&mut rates, &mut out);
        sources::memory(&std::fs::read_to_string("/proc/meminfo").unwrap_or_default(), &mut out);
        let stats = std::fs::read_to_string("/proc/diskstats").unwrap_or_default();
        disk_activity(&stats, &facts.drives, &mut rates, &mut out);
        network(&facts.links, &mut rates, &mut out);
        out.extend(repeats.iter().cloned());
        facts.uptime = text("/proc/uptime").and_then(|s| s.split(' ').next()?.parse().ok()).unwrap_or(0.0);

        if shared.want_processes.load(Relaxed) && due(&mut procs_at, 1.4) {
            let list = scanner.scan(&gpu.memory_by_pid);
            *lock(&shared.processes) = list;
        }
        *lock(&shared.facts) = facts.clone();
        lock(&shared.store).commit(begun.elapsed().as_secs_f64(), out);
        wake();

        let every = Duration::from_millis(shared.interval_ms.load(Relaxed).clamp(250, 10_000));
        std::thread::sleep(every.saturating_sub(tick.elapsed()).max(Duration::from_millis(50)));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn root_values_reach_the_right_thread() {
        let facts = CpuFacts { cores: [0, 2].map(|cpu| Core { cpu, core: cpu, kind: "P" }).into(), ..Default::default() };
        let mut out = Vec::new();
        root_readings(&json!({"volts":[1.0,null,1.2],"watts":{"package-0":45.5}}), &facts, &mut out);
        let get = |id: &str| out.iter().find(|r| r.id == id).map(|r| r.value);
        assert_eq!(get("cpu/2/volts"), Some(1.2));
        assert_eq!(get("cpu/volts"), Some(1.1));
        assert_eq!(get("cpu/watts/package-0"), Some(45.5));
        out.clear();
        root_readings(&Value::Null, &facts, &mut out);
        assert!(out.is_empty());
    }

    #[test]
    fn samples_this_computer() {
        let shared = start(250, || {});
        shared.want_processes.store(true, Relaxed);
        std::thread::sleep(Duration::from_millis(1600));
        let store = lock(&shared.store);
        assert!(store.times.len() >= 2);
        assert!(store.value("cpu/load").is_some_and(|v| (0.0..=100.0).contains(&v)));
        assert!(store.value("mem/load").is_some_and(|v| v > 0.0));
        assert!(!lock(&shared.processes).is_empty());
    }
}
