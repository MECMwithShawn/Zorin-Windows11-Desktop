//! The pages made of cards: everything except the two big tables.
use crate::chart::*;
use crate::style::*;
use crate::{Now, Page};
use eframe::egui::{Color32, Rect, Sense, Ui, pos2, vec2};
use monitor::sampler::Ready;
use monitor::sources::GpuFacts;
use monitor::store::{Kind, Series, show};
use serde_json::Value;

const GAP: f32 = 12.0;

pub fn draw(ui: &mut Ui, page: Page, now: &Now) {
    match page {
        Page::Overview => overview(ui, now),
        Page::Processor => processor(ui, now),
        Page::Graphics => graphics(ui, now),
        Page::Memory => memory(ui, now),
        Page::Storage => storage(ui, now),
        Page::Network => network(ui, now),
        Page::Power => power(ui, now),
        Page::Sensors | Page::Programs => {}
    }
}

/// Side-by-side areas whose widths follow `weights`.
fn row(ui: &mut Ui, height: f32, weights: &[f32]) -> Vec<Rect> {
    let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), height), Sense::hover());
    ui.add_space(GAP);
    let room = r.width() - GAP * (weights.len() - 1) as f32;
    let total: f32 = weights.iter().sum();
    let mut x = r.left();
    weights
        .iter()
        .map(|w| {
            let cell = Rect::from_min_size(pos2(x, r.top()), vec2(room * w / total, height));
            x = cell.right() + GAP;
            cell
        })
        .collect()
}

/// Draws a card with a title and returns the space inside it.
fn card(ui: &Ui, r: Rect, title: &str, aside: &str) -> Rect {
    panel(ui, r);
    let line = Rect::from_min_size(r.min + vec2(14.0, 9.0), vec2(r.width() - 28.0, 20.0));
    let w = if aside.is_empty() { 0.0 } else { width(ui, aside, regular(11.5)) + 10.0 };
    right(ui, line.right_center(), aside, regular(11.5), MUTED);
    label(ui, line.with_max_x(line.right() - w), title, semibold(13.0), SOFT);
    Rect::from_min_max(pos2(r.left() + 14.0, line.bottom() + 6.0), r.max - vec2(14.0, 12.0))
}

/// A headline number over a small graph of the same reading.
#[allow(clippy::too_many_arguments)]
fn tile(ui: &mut Ui, r: Rect, title: &str, note: &str, now: &Now, series: Option<&Series>, color: Color32, scale: Scale) {
    let inner = card(ui, r, title, "");
    let value = series.and_then(|s| Some(show(s.kind, s.last?, now.view.fahrenheit)));
    text(ui, pos2(inner.left(), inner.top() + 10.0), value.as_deref().unwrap_or("–"), semibold(22.0), INK);
    if let Some(s) = series.filter(|s| s.kind == Kind::Temp)
        && let Some(v) = s.last
    {
        heat_mark(ui, pos2(inner.right(), inner.top() + 10.0), heat(v, s.limit));
    }
    label(ui, Rect::from_min_size(inner.min + vec2(0.0, 24.0), vec2(inner.width(), 16.0)), note, regular(11.5), MUTED);
    let plot = Rect::from_min_max(pos2(inner.left(), inner.top() + 46.0), inner.max);
    match series {
        Some(s) => graph(ui, title, plot, now.store, &[Line { series: s, name: title, color }], scale, now.view, false),
        None => {
            label(ui, plot, "Not reported", regular(11.5), DIM);
        }
    }
}

fn low_high(now: &Now, s: Option<&Series>) -> String {
    match s {
        Some(s) if s.average().is_some() => {
            let f = |v| show(s.kind, v, now.view.fahrenheit);
            format!("Low {}  ·  high {}", f(s.min), f(s.max))
        }
        _ => String::new(),
    }
}

/// Name and value lines.
fn lines(ui: &Ui, r: Rect, items: &[(String, String)]) {
    for (i, (name, value)) in items.iter().enumerate() {
        let y = r.top() + 10.0 + i as f32 * 22.0;
        if y + 8.0 > r.bottom() {
            break;
        }
        let w = width(ui, value, semibold(12.0)).min(r.width() * 0.68);
        label(ui, Rect::from_min_max(pos2(r.right() - w, y - 9.0), pos2(r.right() + 1.0, y + 9.0)), value, semibold(12.0), INK);
        label(ui, Rect::from_min_max(pos2(r.left(), y - 9.0), pos2(r.right() - w - 8.0, y + 9.0)), name, regular(12.0), MUTED);
    }
}

fn facts_height(n: usize) -> f32 {
    47.0 + n as f32 * 22.0
}

/// Readings as rows with a bar; temperatures are measured against their limit.
fn readings(ui: &Ui, r: Rect, now: &Now, items: &[(&str, &Series)], top: f64) {
    for (i, (name, s)) in items.iter().enumerate() {
        let y = r.top() + 10.0 + i as f32 * 25.0;
        let Some(v) = s.last else { continue };
        if y + 8.0 > r.bottom() {
            break;
        }
        let value = show(s.kind, v, now.view.fahrenheit);
        let state = if s.kind == Kind::Temp { heat(v, s.limit) } else { Heat::Fine };
        right(ui, pos2(r.right(), y), &value, semibold(12.0), INK);
        let value_w = 74.0;
        let mark = heat_mark(ui, pos2(r.right() - value_w, y), state);
        let bar = 70.0f32.min(r.width() * 0.22);
        let bar_right = r.right() - value_w - mark;
        meter(ui, Rect::from_min_size(pos2(bar_right - bar, y - 2.0), vec2(bar, 4.0)), v / s.limit.unwrap_or(top), match state {
            Heat::Fine => BLUE,
            Heat::Hot => WARNING,
            Heat::Critical => CRITICAL,
        });
        label(ui, Rect::from_min_max(pos2(r.left(), y - 9.0), pos2(bar_right - bar - 8.0, y + 9.0)), name, regular(12.0), SOFT);
    }
}

/// Explains, once per page that needs it, why some values are missing.
fn service_note(ui: &mut Ui, now: &Now, what: &str) {
    let why = match now.facts.sensors_ready {
        Ready::Live | Ready::Waiting => return,
        Ready::Missing => "come from the sensor service, which isn't set up yet. See Resource Monitor in INSTALL.md.",
        Ready::Refused => "come from the sensor service, which isn't answering. Only administrator accounts can use it.",
    };
    let r = row(ui, 38.0, &[1.0])[0];
    panel(ui, r);
    label(ui, r.shrink2(vec2(14.0, 0.0)), &format!("{what} {why}"), regular(12.0), SOFT);
}

fn overview(ui: &mut Ui, now: &Now) {
    let s = |id: &str| now.store.get(id);
    let gpu = now.facts.gpus.first().map(|g| g.id.clone()).unwrap_or_default();
    let g = |what: &str| format!("gpu/{gpu}/{what}");
    let join = |v: Vec<Option<String>>| v.into_iter().flatten().collect::<Vec<_>>().join("  ·  ");
    let temp = now.cpu_temp().and_then(|s| Some(show(s.kind, s.last?, now.view.fahrenheit)));

    let c = row(ui, 150.0, &[1.0, 1.0, 1.0]);
    let note = join(vec![temp, now.show("cpu/clock"), now.show("cpu/watts/package-0"), now.show("cpu/volts")]);
    tile(ui, c[0], "Processor", &note, now, s("cpu/load"), BLUE, Scale::Percent);
    let note = join(vec![now.show(&g("temp")), now.show(&g("clock")), now.show(&g("watts"))]);
    tile(ui, c[1], "Graphics", &note, now, s(&g("load")), ORANGE, Scale::Percent);
    let note = format!("{} of {} in use", now.show_or("mem/used"), now.show_or("mem/total"));
    tile(ui, c[2], "Memory", &note, now, s("mem/load"), AQUA, Scale::Percent);

    let c = row(ui, 166.0, &[1.0, 1.0]);
    pair(ui, c[0], "Storage", now, ("disk/read", "Reading"), ("disk/write", "Writing"), 1e6);
    pair(ui, c[1], "Network", now, ("net/down", "Down"), ("net/up", "Up"), 1e5);

    let c = row(ui, 150.0, &[1.0, 1.0]);
    let cpu_heat = now.cpu_temp().map(|s| s.id.clone()).unwrap_or_default();
    both(ui, c[0], "Heat", now, &cpu_heat, &g("temp"), Scale::Span(20.0, 100.0));
    both(ui, c[1], "Power draw", now, "cpu/watts/package-0", &g("watts"), Scale::Zero(20.0));

    let find = |group: &str, name: &str| now.store.series.iter().find(|s| s.group == group && s.name == name && s.last.is_some());
    let mut temps: Vec<(String, &Series)> = Vec::new();
    temps.extend(now.cpu_temp().map(|s| ("Processor".to_owned(), s)));
    temps.extend(s(&g("temp")).map(|s| ("Graphics".to_owned(), s)));
    for x in now.store.series.iter().filter(|s| s.kind == Kind::Temp && s.id.starts_with("hw/nvme/")) {
        temps.push((x.group.clone(), x));
    }
    for (name, group, sensor) in [
        ("Memory modules", "Dell board sensors", "Memory modules"),
        ("Laptop surface", "Laptop zones", "Laptop surface (TSKN)"),
        ("Wi-Fi card", "Wi-Fi card", "Temperature"),
        ("Battery", "Battery", "Battery temperature"),
    ] {
        temps.extend(find(group, sensor).map(|s| (name.to_owned(), s)));
    }
    let fans = main_fans(now);
    let count = temps.len().max(6);
    let c = row(ui, 47.0 + count as f32 * 25.0, &[1.15, 0.95, 1.1]);
    let r = card(ui, c[0], "Temperatures", "");
    readings(ui, r, now, &temps.iter().map(|(n, s)| (n.as_str(), *s)).collect::<Vec<_>>(), 100.0);
    let r = card(ui, c[1], if fans.is_empty() { "Voltages" } else { "Fans and voltages" }, "");
    let mut rows: Vec<(&str, &Series)> = fans.iter().map(|s| (s.name.as_str(), *s)).collect();
    readings(ui, r, now, &rows, 6000.0);
    let below = Rect::from_min_max(pos2(r.left(), r.top() + rows.len() as f32 * 25.0), r.max);
    rows.clear();
    rows.extend(s("cpu/volts").map(|s| ("Processor cores", s)));
    rows.extend(now.store.series.iter().find(|s| s.id.starts_with("bat/") && s.kind == Kind::Volt).map(|s| ("Battery", s)));
    let volts: Vec<_> = rows.iter().map(|(n, s)| ((*n).to_owned(), s.last.map_or("–".into(), |v| show(s.kind, v, false)))).collect();
    lines(ui, below, &volts);
    let r = card(ui, c[2], "Busiest programs", "Share of the processor");
    let mut busy: Vec<_> = now.processes.iter().collect();
    busy.sort_by(|a, b| b.cpu.total_cmp(&a.cpu));
    let top = busy.first().map_or(1.0, |p| p.cpu.max(1.0));
    for (i, p) in busy.iter().take(count).enumerate() {
        let y = r.top() + 10.0 + i as f32 * 25.0;
        right(ui, pos2(r.right(), y), &format!("{:.1}%", p.cpu), semibold(12.0), INK);
        let bar = Rect::from_min_size(pos2(r.right() - 130.0, y - 2.0), vec2(74.0, 4.0));
        meter(ui, bar, p.cpu / top, BLUE);
        label(ui, Rect::from_min_max(pos2(r.left(), y - 9.0), pos2(bar.left() - 8.0, y + 9.0)), &p.name, regular(12.0), SOFT);
    }
}

/// The processor and the graphics card on one graph.
fn both(ui: &mut Ui, r: Rect, title: &str, now: &Now, cpu: &str, gpu: &str, scale: Scale) {
    let inner = card(ui, r, title, "");
    let set: Vec<Line> = [(cpu, "Processor", BLUE), (gpu, "Graphics", ORANGE)]
        .into_iter()
        .filter_map(|(id, name, color)| Some(Line { series: now.store.get(id).filter(|s| s.average().is_some())?, name, color }))
        .collect();
    let names: Vec<_> = set.iter().map(|l| (l.name, l.color)).collect();
    legend(ui, Rect::from_min_size(pos2(inner.left(), r.top() + 9.0), vec2(inner.width(), 20.0)), &names);
    graph(ui, title, inner, now.store, &set, scale, now.view, true);
}

/// The fan list from one driver; laptops often report the same fans through several.
fn main_fans<'a>(now: &Now<'a>) -> Vec<&'a Series> {
    let fans = || now.store.series.iter().filter(|s| s.kind == Kind::Fan && s.last.is_some());
    let group = fans().find(|s| s.id.starts_with("hw/alienware_wmi/")).or_else(|| fans().next()).map(|s| &s.group);
    fans().filter(|s| Some(&s.group) == group).collect()
}

/// Two opposite flows on one graph with the same unit.
fn pair(ui: &mut Ui, r: Rect, title: &str, now: &Now, a: (&str, &str), b: (&str, &str), least: f64) {
    let inner = card(ui, r, title, "");
    legend(ui, Rect::from_min_size(pos2(inner.left(), r.top() + 9.0), vec2(inner.width(), 20.0)), &[(a.1, BLUE), (b.1, ORANGE)]);
    let half = inner.width() / 2.0;
    for (i, (id, name)) in [a, b].into_iter().enumerate() {
        let x = inner.left() + half * i as f32;
        let value = now.show_or(id);
        text(ui, pos2(x, inner.top() + 10.0), &value, semibold(20.0), INK);
        text(ui, pos2(x + width(ui, &value, semibold(20.0)) + 8.0, inner.top() + 12.0), name.to_lowercase(), regular(11.5), MUTED);
    }
    let set: Vec<Line> = [(a, BLUE), (b, ORANGE)]
        .into_iter()
        .filter_map(|((id, name), color)| Some(Line { series: now.store.get(id)?, name, color }))
        .collect();
    graph(ui, title, Rect::from_min_max(pos2(inner.left(), inner.top() + 32.0), inner.max), now.store, &set, Scale::Zero(least), now.view, true);
}

fn processor(ui: &mut Ui, now: &Now) {
    let s = |id: &str| now.store.get(id);
    let cpu = &now.facts.cpu;
    let r = row(ui, 230.0, &[1.0])[0];
    let inner = card(ui, r, "Load", "");
    legend(ui, Rect::from_min_size(pos2(inner.left(), r.top() + 9.0), vec2(inner.width(), 20.0)), &[("Everything", BLUE), ("System only", ORANGE)]);
    text(ui, pos2(inner.left(), inner.top() + 8.0), now.show_or("cpu/load"), semibold(24.0), INK);
    let set: Vec<Line> = [("cpu/load", "Everything", BLUE), ("cpu/system", "System only", ORANGE)]
        .into_iter()
        .filter_map(|(id, name, color)| Some(Line { series: s(id)?, name, color }))
        .collect();
    graph(ui, "cpu-load", Rect::from_min_max(pos2(inner.left(), inner.top() + 28.0), inner.max), now.store, &set, Scale::Percent, now.view, true);

    let c = row(ui, 142.0, &[1.0; 4]);
    tile(ui, c[0], "Temperature", &low_high(now, now.cpu_temp()), now, now.cpu_temp(), BLUE, Scale::Span(20.0, 105.0));
    tile(ui, c[1], "Average clock", &low_high(now, s("cpu/clock")), now, s("cpu/clock"), BLUE, Scale::Zero(cpu.max_mhz.max(1000.0)));
    tile(ui, c[2], "Core voltage", &low_high(now, s("cpu/volts")), now, s("cpu/volts"), BLUE, Scale::Fit(0.2));
    tile(ui, c[3], "Power draw", &low_high(now, s("cpu/watts/package-0")), now, s("cpu/watts/package-0"), BLUE, Scale::Zero(20.0));
    service_note(ui, now, "Core voltage and power draw");
    cores(ui, now);

    let mut about = vec![
        ("Cores and threads".to_owned(), format!("{} cores, {} threads", cpu.physical, cpu.cores.len())),
        ("Top clock allowed now".into(), show(Kind::Clock, cpu.max_mhz, false)),
        ("Clock control".into(), [&cpu.driver, &cpu.governor, &cpu.preference].map(|s| s.replace('_', " ")).into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(", ")),
        ("Cache".into(), cpu.caches.join(", ")),
    ];
    about.extend(cpu.power_limits.iter().map(|(n, w)| (format!("{n} power limit"), format!("{w:.0} W"))));
    let live = [
        ("Waiting for disk", "cpu/wait"),
        ("Queue, 1 minute average", "cpu/avg1"),
        ("Queue, 15 minute average", "cpu/avg15"),
        ("Time slowed by heat", "cpu/throttling"),
        ("Heat slowdowns since start", "cpu/throttles"),
        ("Context switches per second", "cpu/ctxt"),
        ("Interrupts per second", "cpu/intr"),
    ]
    .map(|(n, id)| (n.to_owned(), now.show_or(id)));
    let c = row(ui, facts_height(about.len().max(live.len())), &[1.0, 1.0]);
    lines(ui, card(ui, c[0], "About this processor", ""), &about);
    lines(ui, card(ui, c[1], "Activity", ""), &live);
}

fn cores(ui: &mut Ui, now: &Now) {
    let mut list: Vec<(usize, &str, Vec<usize>)> = Vec::new();
    for c in &now.facts.cpu.cores {
        match list.iter_mut().find(|x| x.0 == c.core) {
            Some(x) => x.2.push(c.cpu),
            None => list.push((c.core, c.kind, vec![c.cpu])),
        }
    }
    let across = ((ui.available_width() - 20.0) / 168.0).floor().max(1.0) as usize;
    let deep = list.len().div_ceil(across);
    let (cell_h, gap) = (72.0, 8.0);
    let r = row(ui, 47.0 + deep as f32 * (cell_h + gap) - gap, &[1.0])[0];
    let hybrid = list.iter().any(|c| c.1 == "E");
    let inner = card(ui, r, "Cores", if hybrid { "P = performance core, E = efficiency core. One bar per thread." } else { "One bar per thread" });
    let w = (inner.width() - gap * (across - 1) as f32) / across as f32;
    let mut counts = [0usize; 2];
    for (i, (core, kind, threads)) in list.iter().enumerate() {
        let at = pos2(inner.left() + (i % across) as f32 * (w + gap), inner.top() + (i / across) as f32 * (cell_h + gap));
        let cell = Rect::from_min_size(at, vec2(w, cell_h));
        ui.painter().rect_filled(cell, 6, Color32::from_rgb(35, 53, 72));
        let n = &mut counts[usize::from(*kind == "E")];
        *n += 1;
        let name = if kind.is_empty() { format!("Core {n}") } else { format!("{kind}{n}") };
        text(ui, cell.min + vec2(10.0, 13.0), name, semibold(12.0), SOFT);
        let get = |id: String| now.store.value(&id);
        let mean = |what: &str| {
            let v: Vec<f64> = threads.iter().filter_map(|t| get(format!("cpu/{t}/{what}"))).collect();
            (!v.is_empty()).then(|| v.iter().sum::<f64>() / v.len() as f64)
        };
        if let Some(t) = now.store.get(&format!("hw/coretemp/coretemp.0/temp{}", core + 2)).filter(|s| s.name == format!("Core {core}"))
            && let Some(v) = t.last
        {
            let value = show(Kind::Temp, v, now.view.fahrenheit);
            let x = cell.right() - 10.0;
            right(ui, pos2(x, cell.top() + 13.0), &value, semibold(12.0), INK);
            let state = heat(v, t.limit);
            if state != Heat::Fine {
                heat_mark(ui, pos2(x - width(ui, &value, semibold(12.0)) - 6.0, cell.top() + 13.0), state);
            }
        }
        let detail = [
            mean("load").map(|v| show(Kind::Load, v, false)),
            mean("clock").map(|v| show(Kind::Clock, v, false)),
            mean("volts").map(|v| format!("{v:.2} V")),
        ];
        label(ui, Rect::from_min_size(cell.min + vec2(10.0, 24.0), vec2(w - 16.0, 16.0)), &detail.into_iter().flatten().collect::<Vec<_>>().join("  ·  "), regular(11.0), MUTED);
        let tall = if threads.len() > 1 { 5.0 } else { 6.0 };
        for (j, t) in threads.iter().enumerate() {
            let bar = Rect::from_min_size(cell.min + vec2(10.0, 48.0 + j as f32 * 9.0), vec2(w - 20.0, tall));
            meter(ui, bar, get(format!("cpu/{t}/load")).unwrap_or(0.0) / 100.0, BLUE);
        }
    }
}

fn graphics(ui: &mut Ui, now: &Now) {
    if now.facts.gpus.is_empty() {
        ui.label("This computer doesn't report a graphics card.");
    }
    for gpu in &now.facts.gpus {
        ui.push_id(&gpu.id, |ui| one_gpu(ui, now, gpu));
    }
    let mut users: Vec<_> = now.processes.iter().filter(|p| p.gpu_memory > 0).collect();
    if !users.is_empty() {
        users.sort_by_key(|p| std::cmp::Reverse(p.gpu_memory));
        users.truncate(12);
        let r = row(ui, facts_height(users.len()), &[1.0])[0];
        let rows: Vec<_> = users.iter().map(|p| (p.name.clone(), show(Kind::Data, p.gpu_memory as f64, false))).collect();
        lines(ui, card(ui, r, "Programs using graphics memory", ""), &rows);
    }
}

fn one_gpu(ui: &mut Ui, now: &Now, gpu: &GpuFacts) {
    let id = |s: &str| format!("gpu/{}/{s}", gpu.id);
    let s = |what: &str| now.store.get(&id(what));
    let title = ui.allocate_exact_size(vec2(ui.available_width(), 24.0), Sense::hover()).0;
    let name = gpu.name.as_str();
    text(ui, pos2(title.left(), title.center().y - 2.0), name, semibold(14.0), INK);
    let state = if gpu.asleep {
        "Asleep to save power. It wakes when a program needs it.".into()
    } else if gpu.held_back.is_empty() {
        "Running without limits".into()
    } else if gpu.held_back == ["Idle"] {
        "Idle".into()
    } else {
        format!("Held back by: {}", gpu.held_back.iter().filter(|h| **h != "Idle").map(|h| h.to_lowercase()).collect::<Vec<_>>().join(", "))
    };
    text(ui, pos2(title.left() + width(ui, name, semibold(14.0)) + 12.0, title.center().y - 1.0), state, regular(12.0), MUTED);
    ui.add_space(4.0);
    if gpu.asleep {
        ui.add_space(GAP);
        return;
    }
    let total = now.store.value(&id("memory_total"));
    let wanted = [
        ("load", if gpu.id.starts_with("intel") { "Awake time" } else { "Load" }, Scale::Percent),
        ("temp", "Temperature", Scale::Span(20.0, 100.0)),
        ("watts", "Power draw", Scale::Zero(20.0)),
        ("memory", "Memory in use", Scale::Span(0.0, total.unwrap_or(1e9))),
        ("clock", "Core clock", Scale::Zero(1000.0)),
        ("memory_clock", "Memory clock", Scale::Zero(1000.0)),
        ("pcie_in", "Slot traffic, received", Scale::Zero(1e6)),
        ("pcie_out", "Slot traffic, sent", Scale::Zero(1e6)),
        ("decoder", "Video decoder", Scale::Percent),
    ];
    let have: Vec<_> = wanted.iter().filter(|(what, ..)| s(what).is_some()).collect();
    for chunk in have.chunks(3) {
        let c = row(ui, 142.0, &[1.0; 3]);
        for (r, (what, label, scale)) in c.into_iter().zip(chunk) {
            let mut note = low_high(now, s(what));
            if *what == "memory"
                && let Some(t) = total
            {
                note = format!("of {}", show(Kind::Data, t, false));
            }
            tile(ui, r, label, &note, now, s(what), ORANGE, *scale);
        }
    }
    if !gpu.details.is_empty() {
        let half = gpu.details.len().div_ceil(2);
        let r = row(ui, facts_height(half), &[1.0])[0];
        let inner = card(ui, r, "About this card", "");
        let (a, b) = inner.split_left_right_at_fraction(0.5);
        lines(ui, a.with_max_x(a.right() - 16.0), &gpu.details[..half]);
        lines(ui, b.with_min_x(b.left() + 16.0), &gpu.details[half..]);
    }
}

fn memory(ui: &mut Ui, now: &Now) {
    let v = |id: &str| now.store.value(&format!("mem/{id}")).unwrap_or(0.0);
    let data = |v: f64| show(Kind::Data, v, false);
    let r = row(ui, 220.0, &[1.0])[0];
    let inner = card(ui, r, "In use", "");
    text(ui, pos2(inner.left(), inner.top() + 8.0), now.show_or("mem/load"), semibold(24.0), INK);
    if let Some(series) = now.store.get("mem/load") {
        let plot = Rect::from_min_max(pos2(inner.left(), inner.top() + 28.0), inner.max);
        graph(ui, "mem", plot, now.store, &[Line { series, name: "In use", color: AQUA }], Scale::Percent, now.view, true);
    }
    // Used, cache and free add up to everything installed.
    let total = v("total").max(1.0);
    let free = v("free");
    let cache = (total - v("used") - free).max(0.0);
    let parts = [("In use", v("used"), AQUA), ("Files kept ready", cache, BLUE), ("Free", free, Color32::from_rgb(118, 138, 158))];
    let r = row(ui, 86.0, &[1.0])[0];
    let inner = card(ui, r, "How it is divided", "");
    let mut x = inner.left();
    for (_, size, color) in parts {
        let w = (inner.width() - 4.0) * (size / total) as f32;
        ui.painter().rect_filled(Rect::from_min_size(pos2(x, inner.top() + 2.0), vec2(w, 12.0)), 2, color);
        x += w + 2.0;
    }
    let mut x = inner.left();
    for (name, size, color) in parts {
        let words = format!("{name}  {}", data(size));
        ui.painter().circle_filled(pos2(x + 4.0, inner.top() + 29.0), 3.5, color);
        text(ui, pos2(x + 14.0, inner.top() + 29.0), &words, regular(12.0), SOFT);
        x += width(ui, &words, regular(12.0)) + 38.0;
    }
    let slots = &now.facts.memory_slots;
    let used: Vec<(String, String)> = ["available", "cached", "shared", "kernel", "dirty", "committed"]
        .iter()
        .filter_map(|id| now.store.get(&format!("mem/{id}")))
        .map(|s| (s.name.clone(), data(s.last.unwrap_or(0.0))))
        .collect();
    let mut swap = vec![
        ("Swap in use".to_owned(), format!("{} of {}", data(v("swap_used")), data(v("swap_total")))),
        ("Memory pressure, 10 seconds".into(), now.show_or("pressure/memory")),
    ];
    if v("zswap") > 0.0 {
        swap.push(("Compressed swap in memory".into(), data(v("zswap"))));
    }
    swap.extend(
        now.store
            .series
            .iter()
            .filter(|s| s.kind == Kind::Temp && s.last.is_some() && (s.name.starts_with("Memory slot") || s.name.starts_with("Memory modules")))
            .map(|s| (format!("{} temperature", s.name), show(s.kind, s.last.unwrap_or(0.0), now.view.fahrenheit))),
    );
    let c = row(ui, facts_height(used.len().max(swap.len())), &[1.0, 1.0]);
    lines(ui, card(ui, c[0], "Details", ""), &used);
    lines(ui, card(ui, c[1], "Swap, pressure and heat", ""), &swap);
    if !slots.is_empty() {
        for pair in slots.chunks(2) {
            let c = row(ui, facts_height(5), &[1.0, 1.0]);
            for (r, slot) in c.into_iter().zip(pair) {
                let word = |k: &str| slot[k].as_str().unwrap_or("Not reported").to_owned();
                let speed = |k: &str| slot[k].as_u64().map_or("Not reported".into(), |v| format!("{v} MT/s"));
                let rows = [
                    ("Size".to_owned(), format!("{} {}", data(slot["mib"].as_f64().unwrap_or(0.0) * 1048576.0), slot["type"].as_str().unwrap_or(""))),
                    ("Running speed".into(), speed("speed")),
                    ("Rated speed".into(), speed("rated")),
                    ("Voltage set".into(), slot["volts"].as_f64().map_or("Not reported".into(), |v| format!("{v:.2} V"))),
                    ("Maker and part".into(), format!("{} {}", word("maker"), word("part"))),
                ];
                lines(ui, card(ui, r, slot["slot"].as_str().unwrap_or("Memory module"), ""), &rows);
            }
        }
    }
    service_note(ui, now, "Memory module details");
}

fn storage(ui: &mut Ui, now: &Now) {
    let r = row(ui, facts_height(0) + now.facts.volumes.len() as f32 * 34.0, &[1.0])[0];
    let inner = card(ui, r, "Space", "");
    for (i, v) in now.facts.volumes.iter().enumerate() {
        let y = inner.top() + 10.0 + i as f32 * 34.0;
        let used = (v.total - v.free).max(0.0);
        text(ui, pos2(inner.left(), y), &v.mount, semibold(12.5), INK);
        let x = inner.left() + width(ui, &v.mount, semibold(12.5)) + 10.0;
        text(ui, pos2(x, y), format!("{}, {}", v.device, v.kind), regular(11.5), MUTED);
        let share = used / v.total.max(1.0);
        right(ui, pos2(inner.right(), y), &format!("{} free of {}  ·  {:.0}% full", show(Kind::Data, v.free, false), show(Kind::Data, v.total, false), share * 100.0), regular(12.0), SOFT);
        meter(ui, Rect::from_min_size(pos2(inner.left(), y + 12.0), vec2(inner.width(), 5.0)), share, if share > 0.92 { WARNING } else { BLUE });
    }
    for d in &now.facts.drives {
        let id = |s: &str| format!("disk/{}/{s}", d.name);
        let mut rows = vec![
            ("Size".to_owned(), show(Kind::Data, d.size, false)),
            ("Active time".into(), now.show_or(&id("busy"))),
            ("Requests per second".into(), now.show_or(&id("ops"))),
            ("Average wait".into(), now.store.value(&id("wait")).map_or("–".into(), |us| format!("{:.2} ms", us / 1000.0))),
        ];
        let temp = nvme_base(&d.name).and_then(|base| {
            let part = format!("/{base}/");
            now.store.series.iter().find(|s| s.kind == Kind::Temp && s.last.is_some() && s.id.contains(&part))
        });
        if let Some(t) = temp {
            rows.push(("Temperature".into(), format!("{} (limit {})", show(Kind::Temp, t.last.unwrap_or(0.0), now.view.fahrenheit), t.limit.map_or("not reported".into(), |l| show(Kind::Temp, l, now.view.fahrenheit)))));
        }
        rows.extend(health_rows(&now.facts.drive_health[&d.name]));
        let height = facts_height(rows.len()).max(210.0);
        let c = row(ui, height, &[1.35, 1.0]);
        pair(ui, c[0], &format!("{}  ({})", d.model, d.name), now, (&id("read"), "Reading"), (&id("write"), "Writing"), 1e6);
        lines(ui, card(ui, c[1], &d.kind, ""), &rows);
    }
    service_note(ui, now, "Drive health and lifetime figures");
}

/// "nvme0n1" belongs to the controller "nvme0", which has the thermometer.
fn nvme_base(name: &str) -> Option<&str> {
    let digits = name.strip_prefix("nvme")?;
    let n = digits.find('n')?;
    Some(&name[..4 + n])
}

fn health_rows(h: &Value) -> Vec<(String, String)> {
    let count = |k: &str| h[k].as_f64().map(|v| show(Kind::Count, v, false));
    // NVMe counts data in units of 512,000 bytes.
    let data = |k: &str| h[k].as_f64().map(|v| format!("{:.1} TB", v * 512_000.0 / 1e12));
    [
        ("Self-check", h["passed"].as_bool().map(|ok| if ok { "Passed" } else { "Failing. Back up now." }.to_owned())),
        ("Wear used up", h["used"].as_f64().map(|v| format!("{v:.0}%"))),
        ("Spare area left", h["spare"].as_f64().map(|v| format!("{v:.0}%"))),
        ("Written in its life", data("written_units")),
        ("Read in its life", data("read_units")),
        ("Hours powered on", count("hours")),
        ("Media errors", count("media_errors")),
        ("Sudden power losses", count("unsafe_shutdowns")),
        ("Firmware", h["firmware"].as_str().map(str::to_owned)),
    ]
    .into_iter()
    .filter_map(|(k, v)| Some((k.to_owned(), v?)))
    .collect()
}

fn network(ui: &mut Ui, now: &Now) {
    for l in now.facts.links.iter().filter(|l| l.kind != "Virtual") {
        let id = |s: &str| format!("net/{}/{s}", l.name);
        let title = format!("{}  ({})", l.kind, l.name);
        let mut rows = vec![("State".to_owned(), if l.up { "Connected" } else { "Not connected" }.to_owned())];
        if let Some(s) = l.speed {
            rows.push(("Link speed".into(), if s >= 1000.0 { format!("{} Gb/s", s / 1000.0) } else { format!("{s:.0} Mb/s") }));
        }
        if let Some(v) = now.store.value(&id("signal")) {
            rows.push(("Signal strength".into(), format!("{v:.0}%")));
        }
        rows.extend(l.addresses.iter().filter(|a| !a.starts_with("fe80")).take(3).map(|a| ("Address".to_owned(), a.clone())));
        rows.push(("Received since start".into(), now.show_or(&id("rx"))));
        rows.push(("Sent since start".into(), now.show_or(&id("tx"))));
        rows.push(("Errors and drops".into(), now.show_or(&id("bad"))));
        if l.up {
            let c = row(ui, facts_height(rows.len()).max(220.0), &[1.35, 1.0]);
            pair(ui, c[0], &title, now, (&id("down"), "Down"), (&id("up"), "Up"), 1e5);
            lines(ui, card(ui, c[1], "Connection", ""), &rows);
        } else {
            let r = row(ui, facts_height(1), &[1.0])[0];
            lines(ui, card(ui, r, &title, ""), &rows[..1]);
        }
    }
    let virtuals: Vec<_> = now
        .facts
        .links
        .iter()
        .filter(|l| l.kind == "Virtual")
        .map(|l| {
            let id = |s: &str| now.show_or(&format!("net/{}/{s}", l.name));
            let name = match l.addresses.iter().find(|a| !a.contains(':')) {
                Some(a) => format!("{}  ({a})", l.name),
                None => l.name.clone(),
            };
            (name, format!("down {}  ·  up {}", id("down"), id("up")))
        })
        .collect();
    if !virtuals.is_empty() {
        let r = row(ui, facts_height(virtuals.len()), &[1.0])[0];
        lines(ui, card(ui, r, "Virtual networks", "Used by virtual machines, containers and VPNs"), &virtuals);
    }
}

/// The BIOS settings in plain words. A value that differs from the factory's says so.
fn bios_rows(settings: &Value) -> Vec<(String, String)> {
    let raw = |name: &str, i: usize| settings[name][i].as_str().map(str::to_owned);
    let plain = |name: &str, v: String| -> String {
        let number = v.parse::<f64>().is_ok();
        match (name, v.as_str()) {
            ("PrimaryBattChargeCfg", "PrimAcUse") => "Mostly plugged in".into(),
            ("PrimaryBattChargeCfg", "Express") => "Fast".into(),
            ("TCCActOffset", "0") => "Normal".into(),
            ("TCCActOffset", _) if number => format!("{v} °C sooner"),
            ("MultipleAtomCores", "CoresAll") => "All".into(),
            ("CustomChargeStart" | "CustomChargeStop", _) if number => format!("{v}%"),
            ("OcLevel", _) if v.starts_with("OCLV") => v.replace("OCLV", "Level "),
            (_, "Enabled") => "On".into(),
            (_, "Disabled") => "Off".into(),
            _ => v,
        }
    };
    // The two charge levels only count in the custom mode.
    let custom = raw("PrimaryBattChargeCfg", 0).is_none_or(|v| v == "Custom");
    [
        ("PrimaryBattChargeCfg", "Battery charging"),
        ("CustomChargeStart", "Charging starts below"),
        ("CustomChargeStop", "Charging stops at"),
        ("AdvBatteryChargeCfg", "Daily charging schedule"),
        ("AWThermalManagement", "Thermal mode"),
        ("TCCActOffset", "Heat slowdown starts"),
        ("TurboMode", "Turbo Boost"),
        ("Itbm", "Turbo Boost Max 3.0"),
        ("OverClocking", "Overclocking"),
        ("OcLevel", "Overclocking level"),
        ("Speedstep", "SpeedStep"),
        ("SpeedShift", "Speed Shift"),
        ("CStatesCtrl", "Idle power saving (C-states)"),
        ("LogicProc", "Hyper-Threading"),
        ("MultipleAtomCores", "Efficiency cores in use"),
        ("UsbPowerShare", "USB charging while off"),
    ]
    .into_iter()
    .filter(|(name, _)| custom || !name.starts_with("CustomCharge"))
    .filter_map(|(name, title)| {
        let (value, factory) = (raw(name, 0)?, raw(name, 1));
        let changed = factory.filter(|f| *f != value && !name.starts_with("CustomCharge")).map(|f| format!("  (factory: {})", plain(name, f)));
        Some((title.to_owned(), plain(name, value) + &changed.unwrap_or_default()))
    })
    .collect()
}

/// What holds the hardware back right now, whoever set it.
fn limit_rows(now: &Now) -> Vec<(String, String)> {
    let cpu = &now.facts.cpu;
    let mut out: Vec<(String, String)> =
        cpu.power_limits.iter().map(|(n, w)| (format!("Processor, {}", n.to_lowercase()), format!("{w:.0} W"))).collect();
    if cpu.max_mhz > 0.0 {
        out.push(("Processor, top clock".into(), show(Kind::Clock, cpu.max_mhz, false)));
    }
    if let Some(on) = cpu.turbo {
        out.push(("Turbo in Linux".into(), if on { "On" } else { "Off" }.into()));
    }
    for gpu in &now.facts.gpus {
        out.extend(gpu.details.iter().filter(|(k, _)| k == "Power limit").map(|(_, v)| ("Graphics".to_owned(), v.clone())));
    }
    for b in &now.facts.batteries {
        out.extend(b.starts_at.map(|v| ("Battery starts charging below".to_owned(), format!("{v:.0}%"))));
        out.extend(b.stops_at.map(|v| ("Battery stops charging at".to_owned(), format!("{v:.0}%"))));
    }
    out
}

fn power(ui: &mut Ui, now: &Now) {
    let gpu = now.facts.gpus.first().map(|g| format!("gpu/{}/watts", g.id)).unwrap_or_default();
    let c = row(ui, 142.0, &[1.0; 4]);
    for (r, (title, id, color, scale)) in c.into_iter().zip([
        ("Processor power", "cpu/watts/package-0", BLUE, Scale::Zero(20.0)),
        ("Graphics power", gpu.as_str(), ORANGE, Scale::Zero(20.0)),
        ("Whole platform power", "cpu/watts/psys", BLUE, Scale::Zero(20.0)),
        ("Core voltage", "cpu/volts", BLUE, Scale::Fit(0.2)),
    ]) {
        tile(ui, r, title, &low_high(now, now.store.get(id)), now, now.store.get(id), color, scale);
    }

    for b in &now.facts.batteries {
        let id = |s: &str| format!("bat/{}/{s}", b.name);
        let wh = |v: Option<f64>| v.map_or("Not reported".into(), |v| format!("{v:.1} Wh"));
        let rows = [
            ("State", format!("{}{}", b.status, if b.plugged { ", plugged in" } else { "" })),
            ("Charge", now.show_or(&id("level"))),
            ("Current", now.show_or(&id("amps"))),
            ("Power in or out", now.show_or(&id("watts"))),
            ("Temperature", now.show_or(&id("temp"))),
            ("Health compared with new", b.health.map_or("Not reported".into(), |h| format!("{h:.0}%"))),
            ("Holds now, when full", wh(b.full_wh)),
            ("Held when new", wh(b.design_wh)),
            ("Charge cycles", b.cycles.map_or("Not reported".into(), |c| format!("{c:.0}"))),
            ("Made", b.made.clone().unwrap_or_else(|| "Not reported".into())),
        ]
        .map(|(k, v)| (k.to_owned(), v));
        let c = row(ui, facts_height(rows.len()), &[1.2, 1.0]);
        let inner = card(ui, c[0], "Battery voltage", &low_high(now, now.store.get(&id("volts"))));
        text(ui, pos2(inner.left(), inner.top() + 8.0), now.show_or(&id("volts")), semibold(24.0), INK);
        if let Some(series) = now.store.get(&id("volts")) {
            let plot = Rect::from_min_max(pos2(inner.left(), inner.top() + 28.0), inner.max);
            graph(ui, "bat", plot, now.store, &[Line { series, name: "Battery voltage", color: BLUE }], Scale::Fit(0.5), now.view, true);
        }
        lines(ui, card(ui, c[1], "Battery", &b.model), &rows);
    }
    let (limits, bios) = (limit_rows(now), bios_rows(&now.facts.bios_settings));
    let cards: Vec<_> = [("Limits in force now", "", limits), ("Set in the BIOS", "Read from the firmware", bios)]
        .into_iter()
        .filter(|(_, _, rows)| !rows.is_empty())
        .collect();
    if !cards.is_empty() {
        let tallest = cards.iter().map(|c| c.2.len()).max().unwrap_or(0);
        let c = row(ui, facts_height(tallest), &vec![1.0; cards.len()]);
        for (r, (title, note, rows)) in c.into_iter().zip(&cards) {
            lines(ui, card(ui, r, title, note), rows);
        }
    }
    let of = |f: &dyn Fn(&&Series) -> bool| -> Vec<(String, String)> {
        now.store
            .series
            .iter()
            .filter(|s| s.last.is_some())
            .filter(|s| f(s))
            .map(|s| {
                let name = if s.group == "Processor" || s.group == "USB-C ports" { s.name.clone() } else { format!("{}: {}", s.group, s.name) };
                (name, show(s.kind, s.last.unwrap_or(0.0), false))
            })
            .collect()
    };
    let mut volts = of(&|s| s.kind == Kind::Volt && s.group != "Processor threads");
    volts.extend(now.facts.memory_slots.iter().filter_map(|m| {
        Some((format!("Memory {} (set value)", m["slot"].as_str().unwrap_or("module")), format!("{:.2} V", m["volts"].as_f64()?)))
    }));
    let watts = of(&|s| s.kind == Kind::Power);
    let c = row(ui, facts_height(volts.len().max(watts.len()).max(1)), &[1.0, 1.0]);
    lines(ui, card(ui, c[0], "Every voltage", ""), &volts);
    lines(ui, card(ui, c[1], "Every power reading", ""), &watts);
    service_note(ui, now, "Processor voltage, watts and BIOS settings");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bios_settings_in_plain_words() {
        let rows = |v| bios_rows(&v).into_iter().map(|(a, b)| format!("{a}: {b}")).collect::<Vec<_>>();
        let set = serde_json::json!({"PrimaryBattChargeCfg": ["Custom", "Adaptive"], "CustomChargeStop": ["80", "90"],
            "TurboMode": ["Disabled", "Enabled"], "TCCActOffset": ["5", "0"], "OcLevel": ["OCLV1", null]});
        assert_eq!(
            rows(set),
            [
                "Battery charging: Custom  (factory: Adaptive)",
                "Charging stops at: 80%",
                "Heat slowdown starts: 5 °C sooner  (factory: Normal)",
                "Turbo Boost: Off  (factory: On)",
                "Overclocking level: Level 1",
            ]
        );
        // The levels are ignored by the firmware in every other mode.
        assert_eq!(rows(serde_json::json!({"PrimaryBattChargeCfg": ["Express", "Express"], "CustomChargeStop": ["80", "90"]})), ["Battery charging: Fast"]);
        assert!(bios_rows(&Value::Null).is_empty());
    }

    #[test]
    fn drive_belongs_to_its_controller() {
        assert_eq!(nvme_base("nvme0n1"), Some("nvme0"));
        assert_eq!(nvme_base("nvme12n1"), Some("nvme12"));
        assert_eq!(nvme_base("sda"), None);
    }
}
