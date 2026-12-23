//! Running programs, read from /proc.
use std::collections::HashMap;
use std::fs;
use std::os::unix::fs::MetadataExt;
use std::time::Instant;

#[derive(Clone, Debug, Default)]
pub struct Process {
    pub pid: i32,
    pub name: String,
    pub command: String,
    pub user: String,
    pub mine: bool,
    /// Share of the whole processor, 0 to 100.
    pub cpu: f64,
    pub memory: u64,
    pub threads: u32,
    pub read: f64,
    pub written: f64,
    pub gpu_memory: u64,
    /// Clock ticks since boot; with the PID this names one exact process.
    pub started: u64,
}

pub struct Stat {
    pub name: String,
    pub ticks: u64,
    pub threads: u32,
    pub started: u64,
}

pub fn parse_stat(text: &str) -> Option<Stat> {
    // The name is in brackets and can itself contain spaces and brackets.
    let (open, close) = (text.find('(')?, text.rfind(')')?);
    let rest: Vec<&str> = text.get(close + 1..)?.split_ascii_whitespace().collect();
    let field = |n: usize| rest.get(n - 3)?.parse::<u64>().ok();
    Some(Stat {
        name: text.get(open + 1..close)?.to_owned(),
        ticks: field(14)? + field(15)?,
        threads: field(20)? as u32,
        started: field(22)?,
    })
}

struct Before {
    started: u64,
    ticks: u64,
    io: Option<(u64, u64)>,
}

pub struct Scanner {
    before: HashMap<i32, Before>,
    at: Instant,
    users: HashMap<u32, String>,
    hertz: f64,
    page: u64,
    cpus: f64,
    uid: u32,
}

impl Default for Scanner {
    fn default() -> Self {
        let users = fs::read_to_string("/etc/passwd")
            .unwrap_or_default()
            .lines()
            .filter_map(|l| {
                let f: Vec<_> = l.split(':').collect();
                Some((f.get(2)?.parse().ok()?, f[0].to_owned()))
            })
            .collect();
        // SAFETY: plain queries without pointers.
        let (hertz, page, cpus, uid) = unsafe {
            (
                libc::sysconf(libc::_SC_CLK_TCK),
                libc::sysconf(libc::_SC_PAGESIZE),
                libc::sysconf(libc::_SC_NPROCESSORS_ONLN),
                libc::getuid(),
            )
        };
        Self {
            before: HashMap::new(),
            at: Instant::now(),
            users,
            hertz: hertz.max(1) as f64,
            page: page.max(1) as u64,
            cpus: cpus.max(1) as f64,
            uid,
        }
    }
}

fn io(pid: i32) -> Option<(u64, u64)> {
    let text = fs::read_to_string(format!("/proc/{pid}/io")).ok()?;
    let find = |key: &str| text.lines().find_map(|l| l.strip_prefix(key)?.trim().parse().ok());
    Some((find("read_bytes:")?, find("write_bytes:")?))
}

impl Scanner {
    pub fn scan(&mut self, gpu: &HashMap<i32, u64>) -> Vec<Process> {
        let now = Instant::now();
        let seconds = now.duration_since(self.at).as_secs_f64().max(0.05);
        let mut next = HashMap::with_capacity(self.before.len() + 16);
        let mut out = Vec::with_capacity(self.before.len() + 16);
        for entry in fs::read_dir("/proc").into_iter().flatten().flatten() {
            let Some(pid) = entry.file_name().to_str().and_then(|s| s.parse::<i32>().ok()) else {
                continue;
            };
            let (Ok(text), Ok(meta)) = (fs::read_to_string(entry.path().join("stat")), entry.metadata())
            else {
                continue;
            };
            let Some(stat) = parse_stat(&text) else { continue };
            let raw = fs::read(entry.path().join("cmdline")).unwrap_or_default();
            if raw.is_empty() {
                continue; // Kernel threads have no command line.
            }
            let resident = fs::read_to_string(entry.path().join("statm"))
                .ok()
                .and_then(|s| s.split(' ').nth(1)?.parse::<u64>().ok())
                .unwrap_or(0);
            let uid = meta.uid();
            let mine = uid == self.uid;
            let io_now = if mine { io(pid) } else { None };
            let old = self.before.get(&pid).filter(|b| b.started == stat.started);
            let rate = |new: u64, old: u64| new.saturating_sub(old) as f64 / seconds;
            let (read, written) = match (io_now, old.and_then(|b| b.io)) {
                (Some(n), Some(o)) => (rate(n.0, o.0), rate(n.1, o.1)),
                _ => (0.0, 0.0),
            };
            let first = raw.split(|b| *b == 0).next().unwrap_or_default();
            let exe = String::from_utf8_lossy(first).into_owned();
            // The kernel cuts names at 15 characters; the command has the full one.
            let base = exe.rsplit('/').next().unwrap_or_default();
            let name = if stat.name.len() >= 15 && base.starts_with(&stat.name) {
                base.to_owned()
            } else {
                stat.name.clone()
            };
            out.push(Process {
                pid,
                name,
                command: String::from_utf8_lossy(&raw).replace('\0', " ").trim().to_owned(),
                user: self.users.get(&uid).cloned().unwrap_or_else(|| uid.to_string()),
                mine,
                cpu: old.map_or(0.0, |b| {
                    (rate(stat.ticks, b.ticks) / self.hertz / self.cpus * 100.0).min(100.0)
                }),
                memory: resident * self.page,
                threads: stat.threads,
                read,
                written,
                gpu_memory: gpu.get(&pid).copied().unwrap_or(0),
                started: stat.started,
            });
            next.insert(pid, Before { started: stat.started, ticks: stat.ticks, io: io_now });
        }
        self.before = next;
        self.at = now;
        out
    }
}

/// Asks (or forces) one exact process to stop. A PID that has been reused since the
/// list was read is refused.
pub fn stop(pid: i32, started: u64, force: bool) -> Result<(), String> {
    let gone = || "That program has already closed.".to_owned();
    if pid <= 1 {
        return Err("That process can't be stopped.".into());
    }
    // SAFETY: pidfd_open takes a PID and flags and returns a new descriptor or -1.
    let fd = unsafe { libc::syscall(libc::SYS_pidfd_open, pid, 0) } as i32;
    if fd < 0 {
        return Err(gone());
    }
    let text = fs::read_to_string(format!("/proc/{pid}/stat")).unwrap_or_default();
    let same = parse_stat(&text).is_some_and(|s| s.started == started);
    let signal = if force { libc::SIGKILL } else { libc::SIGTERM };
    let result = if !same {
        Err(gone())
    } else {
        // SAFETY: fd is the open descriptor from above; no siginfo is passed.
        let sent = unsafe {
            libc::syscall(libc::SYS_pidfd_send_signal, fd, signal, std::ptr::null::<libc::siginfo_t>(), 0)
        };
        if sent == 0 {
            Ok(())
        } else if std::io::Error::last_os_error().raw_os_error() == Some(libc::EPERM) {
            Err("That program belongs to the system or another user.".into())
        } else {
            Err(gone())
        }
    };
    // SAFETY: fd is open and closed once.
    unsafe { libc::close(fd) };
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names_may_contain_brackets() {
        let s = parse_stat(
            "42 (a) b (c)) S 1 1 1 0 -1 4 0 0 0 0 100 50 0 0 20 0 7 0 9999 1 2 3",
        )
        .unwrap();
        assert_eq!((s.name.as_str(), s.ticks, s.threads, s.started), ("a) b (c)", 150, 7, 9999));
        assert!(parse_stat("42 (x").is_none());
        assert!(parse_stat("").is_none());
    }

    #[test]
    fn finds_and_stops_a_child() {
        let mut child = std::process::Command::new("sleep").arg("60").spawn().unwrap();
        let pid = child.id() as i32;
        std::thread::sleep(std::time::Duration::from_millis(100));
        let list = Scanner::default().scan(&HashMap::new());
        let p = list.iter().find(|p| p.pid == pid).unwrap();
        assert!(p.mine && p.name == "sleep");
        assert!(stop(pid, p.started + 1, false).is_err());
        assert!(child.try_wait().unwrap().is_none());
        stop(pid, p.started, false).unwrap();
        assert!(!child.wait().unwrap().success());
        assert!(stop(1, 0, true).is_err());
    }
}
