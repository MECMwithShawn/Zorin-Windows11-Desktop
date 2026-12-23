//! What each source costs: wall time and processor time per read, then sampling as a whole.
use monitor::sources::*;
use std::time::Instant;

fn used() -> f64 {
    let mut t = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    // SAFETY: t is a valid place for the answer.
    unsafe { libc::clock_gettime(libc::CLOCK_PROCESS_CPUTIME_ID, &mut t) };
    t.tv_sec as f64 * 1e3 + t.tv_nsec as f64 / 1e6
}

fn time(name: &str, mut f: impl FnMut()) {
    f();
    let (wall, cpu) = (Instant::now(), used());
    (0..5).for_each(|_| f());
    println!("{name:<16} wall {:>6.1} ms   processor {:>6.1} ms", wall.elapsed().as_secs_f64() * 200.0, (used() - cpu) / 5.0);
}

fn main() {
    let facts = cpu_facts();
    let (mut rates, mut cpu, mut gpu, mut hw) = (Rates::default(), Cpu::default(), Gpu::default(), Hwmon::default());
    let links = links();
    let disks = drives();
    let mut out = Vec::new();
    time("discover", || hw.discover());
    time("cpu", || cpu.read(&facts, &mut rates, &mut out));
    time("fast chips", || hw.read(Pace::Fast, &mut out));
    time("slow chips", || hw.read(Pace::Slow, &mut out));
    time("repeat chips", || hw.read(Pace::Repeat, &mut out));
    time("zones", || thermal_zones(&mut out));
    time("batteries", || drop(supplies(&mut out)));
    time("gpu", || drop(gpu.read(&mut rates, &mut out)));
    time("network", || network(&links, &mut rates, &mut out));
    time("links", || drop(monitor::sources::links()));
    time("disks", || disk_activity(&std::fs::read_to_string("/proc/diskstats").unwrap(), &disks, &mut rates, &mut out));
    time("cpu facts", || drop(cpu_facts()));
    let mut scan = monitor::procs::Scanner::default();
    time("programs", || drop(scan.scan(&Default::default())));
    drop(monitor::sampler::start(1000, || {}));
    std::thread::sleep(std::time::Duration::from_secs(2));
    let before = used();
    std::thread::sleep(std::time::Duration::from_secs(10));
    println!("sampling as a whole: {:.1}% of one core", (used() - before) / 100.0);
}
