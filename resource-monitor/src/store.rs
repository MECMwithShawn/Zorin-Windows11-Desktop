//! Every reading, with its history and its lowest, average and highest value.
use std::collections::{HashMap, VecDeque};

/// One hour at one sample a second.
pub const KEEP: usize = 3600;

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Kind {
    Temp,
    Volt,
    Fan,
    Power,
    Clock,
    Load,
    Current,
    Rate,
    Data,
    Count,
}

impl Kind {
    pub const ALL: [(Kind, &'static str); 10] = [
        (Kind::Temp, "Temperature"),
        (Kind::Volt, "Voltage"),
        (Kind::Fan, "Fans"),
        (Kind::Power, "Power"),
        (Kind::Clock, "Clocks"),
        (Kind::Load, "Load"),
        (Kind::Current, "Current"),
        (Kind::Rate, "Speed"),
        (Kind::Data, "Data"),
        (Kind::Count, "Counters"),
    ];
}

#[derive(Clone, Debug)]
pub struct Reading {
    pub id: String,
    pub group: String,
    pub name: String,
    pub kind: Kind,
    pub value: f64,
    /// The level the hardware itself calls critical, when it reports one.
    pub limit: Option<f64>,
}

impl Reading {
    pub fn new(
        id: impl Into<String>,
        group: &str,
        name: impl Into<String>,
        kind: Kind,
        value: f64,
    ) -> Self {
        Self { id: id.into(), group: group.into(), name: name.into(), kind, value, limit: None }
    }

    pub fn limit(mut self, limit: Option<f64>) -> Self {
        self.limit = limit;
        self
    }
}

pub struct Series {
    pub id: String,
    pub group: String,
    pub name: String,
    pub kind: Kind,
    pub limit: Option<f64>,
    pub last: Option<f64>,
    pub min: f64,
    pub max: f64,
    sum: f64,
    count: u64,
    /// Newest at the back; missing samples are NaN so graphs show a gap.
    ring: VecDeque<f32>,
}

impl Series {
    pub fn average(&self) -> Option<f64> {
        (self.count > 0).then(|| self.sum / self.count as f64)
    }

    /// The sample `back` steps before the newest one.
    pub fn at(&self, back: usize) -> Option<f32> {
        let index = self.ring.len().checked_sub(back + 1)?;
        self.ring.get(index).copied().filter(|v| v.is_finite())
    }

    fn push(&mut self, value: Option<f64>) {
        let value = value.filter(|v| v.is_finite());
        if self.ring.len() == KEEP {
            self.ring.pop_front();
        }
        self.ring.push_back(value.map_or(f32::NAN, |v| v as f32));
        self.last = value;
        if let Some(v) = value {
            self.min = if self.count == 0 { v } else { self.min.min(v) };
            self.max = if self.count == 0 { v } else { self.max.max(v) };
            self.sum += v;
            self.count += 1;
        }
    }

    fn reset(&mut self) {
        (self.sum, self.count) = (0.0, 0);
        if let Some(v) = self.last {
            (self.min, self.max, self.sum, self.count) = (v, v, v, 1);
        }
    }
}

#[derive(Default)]
pub struct Store {
    /// Seconds since the monitor started, one per sample.
    pub times: VecDeque<f64>,
    pub series: Vec<Series>,
    index: HashMap<String, usize>,
}

impl Store {
    pub fn get(&self, id: &str) -> Option<&Series> {
        self.index.get(id).map(|i| &self.series[*i])
    }

    pub fn value(&self, id: &str) -> Option<f64> {
        self.get(id)?.last
    }

    /// The time of the sample `back` steps before the newest one.
    pub fn time(&self, back: usize) -> Option<f64> {
        self.times.len().checked_sub(back + 1).map(|i| self.times[i])
    }

    pub fn commit(&mut self, time: f64, readings: Vec<Reading>) {
        if self.times.len() == KEEP {
            self.times.pop_front();
        }
        self.times.push_back(time);
        let mut fresh = vec![false; self.series.len()];
        for r in readings {
            let i = match self.index.get(&r.id) {
                Some(i) => *i,
                None => {
                    self.index.insert(r.id.clone(), self.series.len());
                    fresh.push(false);
                    self.series.push(Series {
                        id: r.id,
                        group: r.group.clone(),
                        name: r.name.clone(),
                        kind: r.kind,
                        limit: None,
                        last: None,
                        min: 0.0,
                        max: 0.0,
                        sum: 0.0,
                        count: 0,
                        ring: VecDeque::new(),
                    });
                    self.series.len() - 1
                }
            };
            // The first reading of an id wins if a source repeats one.
            if !std::mem::replace(&mut fresh[i], true) {
                let s = &mut self.series[i];
                s.limit = r.limit;
                s.push(Some(r.value));
            }
        }
        for (s, seen) in self.series.iter_mut().zip(fresh) {
            if !seen {
                s.push(None);
            }
        }
    }

    pub fn reset(&mut self) {
        self.series.iter_mut().for_each(Series::reset);
    }

    /// Everything kept in memory, one row per sample and one column per sensor.
    pub fn csv(&self, now: f64) -> String {
        let quote = |s: &str| format!("\"{}\"", s.replace('"', "\"\""));
        let mut out = String::from("unix_time");
        for s in &self.series {
            out.push(',');
            out.push_str(&quote(&format!("{} / {} ({})", s.group, s.name, unit(s.kind))));
        }
        out.push('\n');
        let newest = self.times.back().copied().unwrap_or(0.0);
        for back in (0..self.times.len()).rev() {
            let age = newest - self.time(back).unwrap_or(newest);
            out.push_str(&format!("{:.1}", now - age));
            for s in &self.series {
                out.push(',');
                if let Some(v) = s.at(back) {
                    out.push_str(&format!("{v}"));
                }
            }
            out.push('\n');
        }
        out
    }
}

/// The plain unit each kind is stored in, for exports.
pub fn unit(kind: Kind) -> &'static str {
    match kind {
        Kind::Temp => "C",
        Kind::Volt => "V",
        Kind::Fan => "RPM",
        Kind::Power => "W",
        Kind::Clock => "MHz",
        Kind::Load => "%",
        Kind::Current => "A",
        Kind::Rate => "B/s",
        Kind::Data => "B",
        Kind::Count => "count",
    }
}

fn scaled(value: f64, step: f64, units: &[&str]) -> String {
    let (mut v, mut u) = (value, 0);
    while v.abs() >= step && u + 1 < units.len() {
        v /= step;
        u += 1;
    }
    let digits = if u == 0 || v.abs() >= 100.0 { 0 } else { 1 };
    format!("{v:.digits$} {}", units[u])
}

pub fn show(kind: Kind, v: f64, fahrenheit: bool) -> String {
    match kind {
        Kind::Temp if fahrenheit => format!("{:.0} °F", v * 1.8 + 32.0),
        Kind::Temp => format!("{v:.0} °C"),
        Kind::Volt => format!("{v:.3} V"),
        Kind::Fan => format!("{v:.0} RPM"),
        Kind::Power => format!("{v:.1} W"),
        Kind::Clock if v >= 1000.0 => format!("{:.2} GHz", v / 1000.0),
        Kind::Clock => format!("{v:.0} MHz"),
        Kind::Load => format!("{v:.0}%"),
        Kind::Current => format!("{v:.2} A"),
        Kind::Rate => scaled(v, 1000.0, &["B/s", "KB/s", "MB/s", "GB/s"]),
        Kind::Data => scaled(v, 1024.0, &["B", "KiB", "MiB", "GiB", "TiB"]),
        Kind::Count => {
            let digits = format!("{v:.0}");
            let mut out = String::new();
            for (i, c) in digits.chars().enumerate() {
                if i > 0 && (digits.len() - i).is_multiple_of(3) && !out.ends_with('-') {
                    out.push(',');
                }
                out.push(c);
            }
            out
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn r(id: &str, v: f64) -> Reading {
        Reading::new(id, "G", id, Kind::Temp, v)
    }

    #[test]
    fn keeps_gaps_and_statistics() {
        let mut s = Store::default();
        s.commit(0.0, vec![r("a", 10.0)]);
        s.commit(1.0, vec![r("a", 30.0), r("b", 5.0)]);
        s.commit(2.0, vec![r("b", 7.0), r("b", 99.0)]);
        let a = s.get("a").unwrap();
        assert_eq!((a.min, a.max, a.average(), a.last), (10.0, 30.0, Some(20.0), None));
        assert_eq!((a.at(0), a.at(1), a.at(2), a.at(3)), (None, Some(30.0), Some(10.0), None));
        let b = s.get("b").unwrap();
        assert_eq!((b.last, b.max, b.at(1), b.at(2)), (Some(7.0), 7.0, Some(5.0), None));
        s.reset();
        assert_eq!(s.get("b").unwrap().min, 7.0);
        assert_eq!(s.get("a").unwrap().average(), None);
    }

    #[test]
    fn negative_first_value_sets_the_range() {
        let mut s = Store::default();
        s.commit(0.0, vec![r("a", -12.0)]);
        assert_eq!(s.get("a").unwrap().max, -12.0);
    }

    #[test]
    fn history_is_bounded() {
        let mut s = Store::default();
        for i in 0..KEEP + 50 {
            s.commit(i as f64, vec![r("a", i as f64)]);
        }
        assert_eq!(s.times.len(), KEEP);
        assert_eq!(s.get("a").unwrap().at(KEEP - 1), Some(50.0));
        assert_eq!(s.time(KEEP - 1), Some(50.0));
    }

    #[test]
    fn csv_has_every_sample() {
        let mut s = Store::default();
        s.commit(0.0, vec![r("a", 1.0)]);
        s.commit(1.0, vec![r("b", 2.0)]);
        let csv = s.csv(100.0);
        let lines: Vec<_> = csv.lines().collect();
        assert_eq!(lines[0], "unix_time,\"G / a (C)\",\"G / b (C)\"");
        assert_eq!(&lines[1..], ["99.0,1,", "100.0,,2"]);
    }

    #[test]
    fn formats_values() {
        assert_eq!(show(Kind::Temp, 100.0, true), "212 °F");
        assert_eq!(show(Kind::Rate, 1_500_000.0, false), "1.5 MB/s");
        assert_eq!(show(Kind::Data, 1536.0, false), "1.5 KiB");
        assert_eq!(show(Kind::Count, 1234567.0, false), "1,234,567");
        assert_eq!(show(Kind::Count, -123.0, false), "-123");
        assert_eq!(show(Kind::Volt, 1.23456, false), "1.235 V");
    }
}
