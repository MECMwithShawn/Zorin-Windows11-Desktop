//! The two long lists: every sensor, and every running program.
use crate::chart::*;
use crate::style::*;
use crate::{App, Now};
use eframe::egui::{self, Align2, Color32, CursorIcon, Key, Rect, Sense, Stroke, Ui, pos2, vec2};
use monitor::procs::{self, Process};
use monitor::store::{Kind, Series, show};
use std::collections::HashSet;
use std::time::Instant;

const ROW: f32 = 27.0;

#[derive(Default)]
pub struct SensorTable {
    search: String,
    kind: Option<Kind>,
    closed: HashSet<String>,
    /// The sensor shown in the large graph.
    picked: Option<String>,
    pub reset: bool,
    pub export: bool,
}

#[derive(Clone, Copy, PartialEq, Eq, Default)]
enum Sort {
    Name,
    Pid,
    User,
    #[default]
    Cpu,
    Memory,
    Threads,
    Read,
    Write,
    Gpu,
}

#[derive(Default)]
pub struct ProgramTable {
    search: String,
    sort: Sort,
    upward: bool,
    picked: Option<(i32, u64)>,
    pub asking: Option<Process>,
}

fn matches(search: &str, parts: &[&str]) -> bool {
    let all = parts.join(" ").to_lowercase();
    search.to_lowercase().split_whitespace().all(|w| all.contains(w))
}

fn search_box(ui: &mut Ui, r: Rect, text: &mut String, hint: &str, focus: &mut bool) {
    let edit = egui::TextEdit::singleline(text)
        .hint_text(egui::RichText::new(hint).color(DIM))
        .font(regular(13.0))
        .margin(vec2(10.0, 6.0))
        .desired_width(r.width() - 20.0);
    let resp = ui.put(r, edit);
    ui.painter().rect_stroke(r, 5, Stroke::new(1.0, if resp.has_focus() { ACCENT } else { LINE }), egui::StrokeKind::Inside);
    if std::mem::take(focus) {
        resp.request_focus();
    }
    if resp.has_focus() && ui.input(|i| i.key_pressed(Key::Escape)) {
        text.clear();
    }
}

fn stripe(ui: &Ui, r: Rect, on: bool, hot: bool) {
    if on || hot {
        ui.painter().rect_filled(r, 4, if on { TINT } else { SURFACE_HOVER });
    }
}

enum Item<'a> {
    Group(&'a str, usize, bool),
    Sensor(&'a Series),
}

impl App {
    pub fn sensor_page(&mut self, ui: &mut Ui, r: Rect, now: &Now) {
        let table = &mut self.sensors;
        let live = |s: &&Series| s.average().is_some();
        // Tools: search at the left, actions at the right, kinds below.
        let search = Rect::from_min_size(r.min, vec2(260.0f32.min(r.width() * 0.4), 30.0));
        search_box(ui, search, &mut table.search, "Search sensors", &mut self.focus_search);
        let mut x = r.right() - 4.0;
        for (label, wide) in [("Save readings", 112.0), ("Reset low and high", 138.0)] {
            let b = Rect::from_min_size(pos2(x - wide, r.top()), vec2(wide, 30.0));
            x -= wide + 8.0;
            if button(ui, b, label, Skin::Plain, true).clicked() {
                if label == "Save readings" { table.export = true } else { table.reset = true }
            }
        }
        let mut at = pos2(r.left(), r.top() + 40.0);
        let kinds = std::iter::once((None, "Everything")).chain(Kind::ALL.map(|(k, n)| (Some(k), n)));
        for (kind, name) in kinds {
            let n = now.store.series.iter().filter(live).filter(|s| kind.is_none_or(|k| s.kind == k)).count();
            if n == 0 {
                continue;
            }
            let words = format!("{name}  {n}");
            let w = width(ui, &words, semibold(11.5)) + 20.0;
            if at.x + w > r.right() && at.x > r.left() {
                at = pos2(r.left(), at.y + 32.0);
            }
            let chip = Rect::from_min_size(at, vec2(w, 26.0));
            at.x += w + 6.0;
            let on = table.kind == kind;
            let resp = ui.interact(chip, ui.make_persistent_id(("kind", name)), Sense::click());
            resp.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::RadioButton, true, on, name));
            let edge = if on || resp.has_focus() { ACCENT } else { LINE };
            let fill = if on { TINT } else if resp.hovered() { SURFACE_HOVER } else { SURFACE };
            ui.painter().rect(chip, 13, fill, Stroke::new(1.0, edge), egui::StrokeKind::Inside);
            ui.painter().text(chip.center(), Align2::CENTER_CENTER, words, semibold(11.5), if on { INK } else { SOFT });
            if resp.clicked() {
                table.kind = kind;
            }
        }
        let mut top = at.y + 36.0;
        if let Some(series) = table.picked.as_deref().and_then(|id| now.store.get(id)) {
            let box_ = Rect::from_min_size(pos2(r.left(), top), vec2(r.width() - 4.0, 170.0));
            top = box_.bottom() + 10.0;
            panel(ui, box_);
            let head = Rect::from_min_size(box_.min + vec2(14.0, 8.0), vec2(box_.width() - 90.0, 20.0));
            let value = series.last.map_or("No reading now".into(), |v| show(series.kind, v, now.view.fahrenheit));
            label(ui, head, &format!("{}, {}:  {value}", series.group, series.name), semibold(13.0), INK);
            let close = Rect::from_min_size(pos2(box_.right() - 66.0, box_.top() + 7.0), vec2(56.0, 22.0));
            let scale = match series.kind {
                Kind::Load => Scale::Percent,
                Kind::Volt => Scale::Fit(0.1),
                Kind::Temp => Scale::Fit(10.0),
                Kind::Data | Kind::Count => Scale::Fit(1.0),
                _ => Scale::Zero(1.0),
            };
            let plot = Rect::from_min_max(box_.min + vec2(14.0, 34.0), box_.max - vec2(14.0, 10.0));
            graph(ui, "picked", plot, now.store, &[Line { series, name: &series.name, color: BLUE }], scale, now.view, true);
            if button(ui, close, "Close", Skin::Plain, true).clicked() {
                table.picked = None;
            }
        }

        let list = Rect::from_min_max(pos2(r.left(), top), pos2(r.right() - 4.0, r.bottom()));
        panel(ui, list);
        // Columns, from the right: highest, average, lowest, now, graph.
        let edge = list.right() - 24.0;
        let col = |n: usize| edge - 92.0 * n as f32;
        let head_y = list.top() + 17.0;
        text(ui, pos2(list.left() + 34.0, head_y), "Sensor", semibold(11.5), MUTED);
        for (n, name) in ["Highest", "Average", "Lowest", "Now"].into_iter().enumerate() {
            right(ui, pos2(col(n), head_y), name, semibold(11.5), MUTED);
        }
        let mut groups: Vec<(&str, Vec<&Series>)> = Vec::new();
        for s in now.store.series.iter().filter(live) {
            if table.kind.is_some_and(|k| s.kind != k) || !matches(&table.search, &[&s.group, &s.name]) {
                continue;
            }
            match groups.iter_mut().find(|g| g.0 == s.group) {
                Some(g) => g.1.push(s),
                None => groups.push((&s.group, vec![s])),
            }
        }
        groups.sort_by_key(|g| place(g.0));
        // A search should never hide what it found inside a closed group.
        let searching = !table.search.trim().is_empty();
        let mut items = Vec::new();
        for (name, list) in &groups {
            let open = searching || !table.closed.contains(*name);
            items.push(Item::Group(name, list.len(), open));
            if open {
                items.extend(list.iter().map(|s| Item::Sensor(s)));
            }
        }
        let inside = Rect::from_min_max(pos2(list.left() + 6.0, list.top() + 32.0), list.max - vec2(4.0, 6.0));
        if items.is_empty() {
            text(ui, inside.min + vec2(28.0, 20.0), "No sensor matches", regular(13.0), MUTED);
            return;
        }
        let mut area = child(ui, "sensor-list", inside);
        egui::ScrollArea::vertical().auto_shrink(false).show_rows(&mut area, ROW, items.len(), |ui, range| {
            for i in range {
                let (row, resp) = ui.allocate_exact_size(vec2(ui.available_width(), ROW), Sense::click());
                let y = row.center().y;
                match &items[i] {
                    Item::Group(name, n, open) => {
                        stripe(ui, row, false, resp.hovered());
                        resp.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::CollapsingHeader, true, *open, *name));
                        let c = pos2(row.left() + 13.0, y);
                        let ink = Stroke::new(1.4, MUTED);
                        let tip = if *open { [vec2(-3.5, -1.5), vec2(0.0, 2.0), vec2(3.5, -1.5)] } else { [vec2(-1.5, -3.5), vec2(2.0, 0.0), vec2(-1.5, 3.5)] };
                        ui.painter().line(tip.map(|v| c + v).to_vec(), ink);
                        text(ui, pos2(row.left() + 28.0, y), name, semibold(12.5), INK);
                        text(ui, pos2(row.left() + 38.0 + width(ui, name, semibold(12.5)), y), n, regular(11.5), DIM);
                        if resp.clicked() && !table.closed.remove(*name) {
                            table.closed.insert((*name).to_owned());
                        }
                    }
                    Item::Sensor(s) => {
                        let on = table.picked.as_deref() == Some(&s.id);
                        stripe(ui, row, on, resp.hovered());
                        resp.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::SelectableLabel, true, on, &s.name));
                        let f = |v: f64| show(s.kind, v, now.view.fahrenheit);
                        let state = match (s.kind, s.last) {
                            (Kind::Temp, Some(v)) => heat(v, s.limit),
                            _ => Heat::Fine,
                        };
                        right(ui, pos2(col(3), y), &s.last.map_or("–".into(), f), semibold(12.0), INK);
                        right(ui, pos2(col(2), y), &f(s.min), regular(12.0), SOFT);
                        right(ui, pos2(col(1), y), &s.average().map_or("–".into(), f), regular(12.0), SOFT);
                        right(ui, pos2(col(0), y), &f(s.max), regular(12.0), SOFT);
                        let spot = Rect::from_min_size(pos2(col(3) - 188.0, y - 9.0), vec2(92.0, 18.0));
                        let scale = match s.kind {
                            Kind::Load => Scale::Percent,
                            Kind::Temp => Scale::Span(20.0, 100.0),
                            Kind::Volt => Scale::Fit(0.1),
                            Kind::Data | Kind::Count => Scale::Fit(1.0),
                            _ => Scale::Zero(1.0),
                        };
                        spark(ui, spot, now, s, scale);
                        let mark = heat_mark(ui, pos2(spot.left() - 10.0, y), state);
                        label(ui, Rect::from_min_max(pos2(row.left() + 28.0, row.top()), pos2(spot.left() - 12.0 - mark, row.bottom())), &s.name, regular(12.5), SOFT);
                        if resp.on_hover_cursor(CursorIcon::PointingHand).clicked() {
                            table.picked = (!on).then(|| s.id.clone());
                        }
                    }
                }
            }
        });
    }

    pub fn program_page(&mut self, ui: &mut Ui, r: Rect, now: &Now) {
        let table = &mut self.programs;
        search_box(ui, Rect::from_min_size(r.min, vec2(260.0, 30.0)), &mut table.search, "Search programs", &mut self.focus_search);
        let mut list: Vec<&Process> = now
            .processes
            .iter()
            .filter(|p| matches(&table.search, &[&p.name, &p.command, &p.user, &p.pid.to_string()]))
            .collect();
        list.sort_by(|a, b| {
            let order = match table.sort {
                Sort::Name => b.name.to_lowercase().cmp(&a.name.to_lowercase()),
                Sort::Pid => a.pid.cmp(&b.pid),
                Sort::User => b.user.cmp(&a.user),
                Sort::Cpu => a.cpu.total_cmp(&b.cpu),
                Sort::Memory => a.memory.cmp(&b.memory),
                Sort::Threads => a.threads.cmp(&b.threads),
                Sort::Read => a.read.total_cmp(&b.read),
                Sort::Write => a.written.total_cmp(&b.written),
                Sort::Gpu => a.gpu_memory.cmp(&b.gpu_memory),
            }
            .then(a.memory.cmp(&b.memory))
            .then(a.pid.cmp(&b.pid));
            if table.upward { order } else { order.reverse() }
        });
        let picked = table.picked.and_then(|(pid, started)| now.processes.iter().find(|p| p.pid == pid && p.started == started));
        let end = Rect::from_min_size(pos2(r.right() - 104.0, r.top()), vec2(100.0, 30.0));
        if button(ui, end, "End program…", Skin::Danger, picked.is_some_and(|p| p.mine)).clicked() {
            table.asking = picked.cloned();
        }
        let words = match picked {
            Some(p) if p.mine => p.command.clone(),
            Some(p) => format!("{} belongs to {} and can't be ended here", p.name, p.user),
            None => format!("{} programs", list.len()),
        };
        label(ui, Rect::from_min_max(pos2(r.left() + 274.0, r.top()), pos2(end.left() - 12.0, r.top() + 30.0)), &words, regular(12.0), MUTED);

        let box_ = Rect::from_min_max(pos2(r.left(), r.top() + 42.0), pos2(r.right() - 4.0, r.bottom()));
        panel(ui, box_);
        let columns = [
            ("Graphics memory", Sort::Gpu, 122.0),
            ("Writing", Sort::Write, 84.0),
            ("Reading", Sort::Read, 84.0),
            ("Threads", Sort::Threads, 70.0),
            ("Memory", Sort::Memory, 84.0),
            ("Processor", Sort::Cpu, 84.0),
            ("ID", Sort::Pid, 78.0),
            ("User", Sort::User, 100.0),
        ];
        let mut x = box_.right() - 24.0;
        let mut spots = Vec::new();
        for (_, _, w) in &columns {
            spots.push(x);
            x -= w;
        }
        let name_right = x;
        let y = box_.top() + 17.0;
        let mut head = |ui: &mut Ui, name: &str, sort: Sort, cell: Rect, from_right: bool| {
            let resp = ui.interact(cell, ui.make_persistent_id(("sort", name)), Sense::click());
            resp.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, format!("Sort by {name}")));
            let on = table.sort == sort;
            let ink = if on || resp.hovered() || resp.has_focus() { INK } else { MUTED };
            let w = width(ui, name, semibold(11.5));
            let left = if from_right { cell.right() - w } else { cell.left() };
            text(ui, pos2(left, y), name, semibold(11.5), ink);
            if on {
                let c = pos2(if from_right { left - 9.0 } else { left + w + 9.0 }, y);
                let d = if table.upward { -1.0 } else { 1.0 };
                ui.painter().line(vec![c + vec2(-3.0, -1.5 * d), c + vec2(0.0, 1.5 * d), c + vec2(3.0, -1.5 * d)], Stroke::new(1.3, ACCENT));
            }
            if resp.clicked() {
                table.upward = on && !table.upward;
                table.sort = sort;
            }
        };
        head(ui, "Program", Sort::Name, Rect::from_min_max(pos2(box_.left() + 20.0, box_.top() + 4.0), pos2(name_right - 10.0, box_.top() + 30.0)), false);
        for ((name, sort, w), right_x) in columns.iter().zip(&spots) {
            head(ui, name, *sort, Rect::from_min_max(pos2(right_x - w + 14.0, box_.top() + 4.0), pos2(*right_x, box_.top() + 30.0)), true);
        }
        let inside = Rect::from_min_max(pos2(box_.left() + 6.0, box_.top() + 32.0), box_.max - vec2(4.0, 6.0));
        let mut area = child(ui, "program-list", inside);
        egui::ScrollArea::vertical().auto_shrink(false).show_rows(&mut area, ROW, list.len(), |ui, range| {
            for p in &list[range] {
                let (row, resp) = ui.allocate_exact_size(vec2(ui.available_width(), ROW), Sense::click());
                let on = table.picked == Some((p.pid, p.started));
                stripe(ui, row, on, resp.hovered());
                resp.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::SelectableLabel, true, on, &p.name));
                let y = row.center().y;
                label(ui, Rect::from_min_max(pos2(row.left() + 14.0, row.top()), pos2(name_right - 6.0, row.bottom())), &p.name, regular(12.5), INK);
                let rate = |v: f64| if v >= 1.0 { show(Kind::Rate, v, false) } else { "–".into() };
                let data = |v: u64| if v > 0 { show(Kind::Data, v as f64, false) } else { "–".into() };
                let values = [data(p.gpu_memory), rate(p.written), rate(p.read), p.threads.to_string(), data(p.memory), format!("{:.1}%", p.cpu), p.pid.to_string(), p.user.clone()];
                for ((value, x), (_, sort, _)) in values.iter().zip(&spots).zip(&columns) {
                    right(ui, pos2(*x, y), value, regular(12.0), if *sort == table.sort { INK } else { SOFT });
                }
                if resp.clicked() {
                    table.picked = (!on).then_some((p.pid, p.started));
                }
            }
        });
        if let Some(p) = table.asking.clone() {
            let mut answer = None;
            let modal = egui::Modal::new(egui::Id::new("end-program")).frame(egui::Frame::popup(ui.style()).inner_margin(20)).show(ui.ctx(), |ui| {
                ui.set_width(400.0);
                ui.label(egui::RichText::new(format!("End {}?", p.name)).font(semibold(17.0)).color(INK));
                ui.add_space(8.0);
                ui.label(egui::RichText::new("Anything it hasn't saved will be lost. \"Force\" stops it at once and is meant for a program that has frozen.").font(regular(13.0)).color(SOFT));
                ui.add_space(16.0);
                let (line, _) = ui.allocate_exact_size(vec2(400.0, 32.0), Sense::hover());
                let spot = |n: f32| Rect::from_min_size(pos2(line.right() - 96.0 - n * 104.0, line.top()), vec2(96.0, 32.0));
                if button(ui, spot(2.0), "Cancel", Skin::Plain, true).clicked() {
                    answer = Some(None);
                }
                if button(ui, spot(1.0), "Force", Skin::Danger, true).clicked() {
                    answer = Some(Some(true));
                }
                if button(ui, spot(0.0), "End", Skin::Accent, true).clicked() {
                    answer = Some(Some(false));
                }
            });
            if modal.should_close() {
                answer = Some(None);
            }
            if let Some(choice) = answer {
                table.asking = None;
                if let Some(force) = choice {
                    let said = match procs::stop(p.pid, p.started, force) {
                        Ok(()) if force => format!("{} was stopped", p.name),
                        Ok(()) => format!("Asked {} to close", p.name),
                        Err(e) => e,
                    };
                    self.notice = Some((said, Instant::now()));
                }
            }
        }
    }
}

/// Groups in the order people look for them.
fn place(group: &str) -> usize {
    const ORDER: [&str; 12] = [
        "Processor", "Processor temperature", "GeForce", "Alienware", "Dell board sensors", "Laptop zones", "Battery", "USB-C", "Memory", "SSD", "All drives", "Drive",
    ];
    if group.contains("older driver") {
        return 99;
    }
    match group {
        "Processor" => 0,
        "Processor threads" => 90,
        g if g.starts_with("Virtual") => 80,
        g => ORDER.iter().skip(1).position(|o| g.starts_with(o)).map_or(50, |i| i + 1),
    }
}

/// A plain little line, light enough to draw for every row on screen.
fn spark(ui: &Ui, r: Rect, now: &Now, s: &Series, scale: Scale) {
    let count = (now.view.seconds.min(120.0) as usize).min(now.store.times.len());
    let values: Vec<Option<f64>> = (0..count).rev().map(|i| s.at(i).map(f64::from)).collect();
    let (low, high) = match scale {
        Scale::Percent => (0.0, 100.0),
        Scale::Span(a, b) => (a, b),
        Scale::Zero(least) => (0.0, values.iter().flatten().copied().fold(least, f64::max)),
        Scale::Fit(least) => {
            let (lo, hi) = values.iter().flatten().fold((f64::MAX, f64::MIN), |(a, b), v| (a.min(*v), b.max(*v)));
            let pad = ((least - (hi - lo)) / 2.0).max(0.0);
            (lo - pad, hi + pad)
        }
    };
    let step = r.width() / count.max(2) as f32;
    let mut run = Vec::new();
    let flush = |run: &mut Vec<egui::Pos2>| {
        if run.len() > 1 {
            ui.painter().line(std::mem::take(run), Stroke::new(1.3, Color32::from_rgb(0x51, 0x9C, 0xED)));
        }
        run.clear();
    };
    for (i, v) in values.into_iter().enumerate() {
        match v {
            Some(v) => {
                let share = ((v - low) / (high - low).max(1e-9)).clamp(0.0, 1.0) as f32;
                run.push(pos2(r.right() - (count - 1 - i) as f32 * step, r.bottom() - share * r.height()));
            }
            None => flush(&mut run),
        }
    }
    flush(&mut run);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn search_needs_every_word() {
        assert!(matches("core temp", &["Processor temperature", "Core 4"]));
        assert!(!matches("core fan", &["Processor temperature", "Core 4"]));
        assert!(matches("  ", &["x"]));
    }

    #[test]
    fn main_groups_come_first() {
        assert!(place("Processor") < place("GeForce RTX 4090 Laptop GPU"));
        assert!(place("Wi-Fi card") < place("Processor threads"));
        assert!(place("Dell board sensors") < place("Dell board sensors (older driver, same parts)"));
    }
}
