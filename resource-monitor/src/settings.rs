//! The few choices that are remembered, and the saved-readings file.
use serde_json::{Value, json};
use std::path::PathBuf;

pub struct Settings {
    pub range: f64,
    pub interval_ms: u64,
    pub fahrenheit: bool,
}

fn home() -> PathBuf {
    std::env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| "/".into())
}

fn path() -> PathBuf {
    let base = std::env::var_os("XDG_CONFIG_HOME").map(PathBuf::from).filter(|p| p.is_absolute());
    base.unwrap_or_else(|| home().join(".config")).join("zorin11-resource-monitor/settings.json")
}

impl Settings {
    pub fn load() -> Self {
        let v: Value = std::fs::read(path()).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        Self {
            range: v["range"].as_f64().filter(|r| (60.0..=3600.0).contains(r)).unwrap_or(60.0),
            interval_ms: v["interval_ms"].as_u64().filter(|i| (500..=5000).contains(i)).unwrap_or(1000),
            fahrenheit: v["fahrenheit"].as_bool().unwrap_or(false),
        }
    }

    pub fn save(&self) {
        let v = json!({"range": self.range, "interval_ms": self.interval_ms, "fahrenheit": self.fahrenheit});
        let path = path();
        // Losing a preference isn't worth interrupting anyone for.
        let _ = path.parent().map(std::fs::create_dir_all);
        let _ = std::fs::write(path, format!("{v:#}\n"));
    }
}

/// Saves the readings under Documents without replacing an earlier file.
pub fn export(csv: &str) -> String {
    let documents = home().join("Documents");
    let dir = if documents.is_dir() { documents } else { home() };
    let stamp = std::process::Command::new("date").arg("+%Y-%m-%d %H.%M.%S").output();
    let stamp = stamp.map(|o| String::from_utf8_lossy(&o.stdout).trim().to_owned()).unwrap_or_default();
    let file = dir.join(format!("Sensor readings {stamp}.csv"));
    let done = std::fs::File::create_new(&file).and_then(|mut f| std::io::Write::write_all(&mut f, csv.as_bytes()));
    match done {
        Ok(()) => format!("Saved to {}", file.display()),
        Err(e) => format!("Couldn't save the readings: {e}"),
    }
}
