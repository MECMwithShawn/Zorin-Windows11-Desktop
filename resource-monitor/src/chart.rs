//! Time graphs, meters and the small pieces the pages are built from.
use crate::style::*;
use eframe::egui::{self, Align2, Color32, FontId, Rect, Sense, Shape, Stroke, StrokeKind, Ui, pos2, vec2};
use monitor::store::{Kind, Series, Store, show};

pub const BLUE: Color32 = Color32::from_rgb(0x4A, 0x9F, 0xF0);
pub const ORANGE: Color32 = Color32::from_rgb(0xE6, 0x74, 0x2F);
pub const AQUA: Color32 = Color32::from_rgb(0x12, 0xB8, 0x98);
pub const WARNING: Color32 = Color32::from_rgb(0xFB, 0xB3, 0x15);
pub const CRITICAL: Color32 = Color32::from_rgb(0xFF, 0x8A, 0x86);
const GRID: Color32 = Color32::from_rgb(60, 80, 100);

#[derive(Clone, Copy)]
pub enum Scale {
    /// 0 to 100.
    Percent,
    /// From zero to a round number above the highest value, at least this much.
    Zero(f64),
    /// Always this range.
    Span(f64, f64),
    /// Around the values, at least this tall. For readings far from zero.
    Fit(f64),
}

#[derive(Clone, Copy)]
pub struct View {
    pub seconds: f64,
    pub fahrenheit: bool,
}

/// A round number at or above `v`: 1, 2 or 5 times a power of ten (or of two for bytes).
pub fn round_up(v: f64, kind: Kind) -> f64 {
    if v <= 0.0 {
        return 1.0;
    }
    if kind == Kind::Data {
        return 2f64.powf(v.log2().ceil());
    }
    let base = 10f64.powf(v.log10().floor());
    [1.0, 2.0, 5.0, 10.0].into_iter().map(|m| m * base).find(|m| *m >= v * 0.9999).unwrap_or(base * 10.0)
}

/// (seconds ago, value) from oldest to newest; a gap ends one run and starts another.
fn runs(store: &Store, s: &Series, seconds: f64, columns: usize) -> Vec<Vec<(f64, f64)>> {
    let now = store.times.back().copied().unwrap_or(0.0);
    let mut out: Vec<Vec<(f64, f64)>> = Vec::new();
    let mut open = false;
    let step = seconds / columns.max(1) as f64;
    for back in 0..store.times.len() {
        let age = now - store.time(back).unwrap_or(now);
        if age > seconds {
            break;
        }
        let Some(v) = s.at(back).map(f64::from) else {
            open = false;
            continue;
        };
        if !open {
            out.push(Vec::new());
            open = true;
        }
        let run = out.last_mut().expect("a run was just opened");
        match run.last_mut() {
            // Several samples in one pixel column: keep the highest so spikes stay visible.
            Some(last) if age - last.0 < step => last.1 = last.1.max(v),
            _ => run.push((age, v)),
        }
    }
    out
}

pub struct Line<'a> {
    pub series: &'a Series,
    pub name: &'a str,
    pub color: Color32,
}

fn limits(scale: Scale, points: &[Vec<Vec<(f64, f64)>>], kind: Kind) -> (f64, f64) {
    let values = || points.iter().flatten().flatten().map(|p| p.1);
    let top = values().fold(f64::NEG_INFINITY, f64::max);
    let low = values().fold(f64::INFINITY, f64::min);
    match scale {
        Scale::Percent => (0.0, 100.0),
        Scale::Span(a, b) => (a, b.max(if top.is_finite() { top } else { b })),
        Scale::Zero(least) => (0.0, round_up(top.max(least), kind)),
        Scale::Fit(least) if top.is_finite() => {
            // Four equal steps of a round size, so every label is a round number too.
            let room = ((least - (top - low)) / 2.0).max(0.0);
            let (low, top) = ((low - room).max(0.0), top + room);
            let mut step = round_up((top - low) / 4.0, Kind::Power);
            if (low / step).floor() * step + 4.0 * step < top {
                step = round_up(step * 1.01, Kind::Power);
            }
            let start = (low / step).floor() * step;
            (start, start + 4.0 * step)
        }
        Scale::Fit(least) => (0.0, least),
    }
}

fn ago(seconds: f64) -> String {
    match seconds.round() as i64 {
        0..=1 => "now".into(),
        s @ 2..=90 => format!("{s} s ago"),
        s @ 91..=5400 => format!("{} min ago", (s as f64 / 60.0).round()),
        s => format!("{:.1} h ago", s as f64 / 3600.0),
    }
}

/// Draws lines over time in `rect`. With `axes`, the scale and the time range are written
/// beside the plot. Pointing at it shows the exact values either way.
#[allow(clippy::too_many_arguments)]
pub fn graph(ui: &mut Ui, id: &str, rect: Rect, store: &Store, lines: &[Line], scale: Scale, view: View, axes: bool) {
    let plot = if axes {
        Rect::from_min_max(rect.min + vec2(58.0, 6.0), rect.max - vec2(4.0, 18.0))
    } else {
        rect
    };
    if plot.width() < 10.0 || plot.height() < 8.0 {
        return;
    }
    let Some(kind) = lines.first().map(|l| l.series.kind) else {
        ui.painter().text(rect.center(), Align2::CENTER_CENTER, "Not reported by this computer", regular(12.0), DIM);
        return;
    };
    let columns = (plot.width() * ui.ctx().pixels_per_point()) as usize;
    let points: Vec<_> = lines.iter().map(|l| runs(store, l.series, view.seconds, columns)).collect();
    let (low, high) = limits(scale, &points, kind);
    let x = |age: f64| plot.right() - (age / view.seconds) as f32 * plot.width();
    let y = |v: f64| plot.bottom() - (((v - low) / (high - low).max(1e-9)) as f32).clamp(0.0, 1.0) * plot.height();
    let p = ui.painter().clone();
    if axes {
        for i in 0..=4 {
            let at = plot.bottom() - plot.height() * i as f32 / 4.0;
            p.hline(plot.x_range(), at, Stroke::new(1.0, GRID));
            if i % 2 == 0 {
                let v = low + (high - low) * i as f64 / 4.0;
                p.text(pos2(plot.left() - 8.0, at), Align2::RIGHT_CENTER, show(kind, v, view.fahrenheit), regular(10.5), DIM);
            }
        }
        p.text(pos2(plot.left(), rect.bottom()), Align2::LEFT_BOTTOM, ago(view.seconds), regular(10.5), DIM);
        p.text(pos2(plot.right(), rect.bottom()), Align2::RIGHT_BOTTOM, "now", regular(10.5), DIM);
    } else {
        p.hline(plot.x_range(), plot.bottom() - 0.5, Stroke::new(1.0, GRID));
    }
    let clip = p.with_clip_rect(plot.expand2(vec2(0.0, 1.5)).intersect(ui.clip_rect()));
    for (line, runs) in lines.iter().zip(&points) {
        for run in runs {
            let shape: Vec<_> = run.iter().map(|(age, v)| pos2(x(*age), y(*v))).collect();
            if lines.len() == 1 && shape.len() > 1 {
                // One strip per step: a filled polygon would have to be convex.
                let mut mesh = egui::Mesh::default();
                let wash = line.color.gamma_multiply(0.14);
                for (i, at) in shape.iter().enumerate() {
                    mesh.colored_vertex(*at, wash);
                    mesh.colored_vertex(pos2(at.x, plot.bottom()), wash);
                    if i > 0 {
                        let n = i as u32 * 2;
                        mesh.add_triangle(n - 2, n - 1, n);
                        mesh.add_triangle(n - 1, n, n + 1);
                    }
                }
                clip.add(Shape::mesh(mesh));
            }
            match shape.as_slice() {
                [one] => {
                    clip.circle_filled(*one, 2.0, line.color);
                }
                _ => {
                    clip.add(Shape::line(shape, Stroke::new(if axes { 2.0 } else { 1.6 }, line.color)));
                }
            }
        }
    }
    let hover = ui.interact(plot, ui.make_persistent_id(("graph", id)), Sense::hover());
    let Some(pointer) = hover.hover_pos() else { return };
    let age = ((plot.right() - pointer.x) / plot.width()) as f64 * view.seconds;
    let now = store.times.back().copied().unwrap_or(0.0);
    let Some(back) = (0..store.times.len()).min_by(|a, b| {
        let off = |i: usize| (now - store.time(i).unwrap_or(0.0) - age).abs();
        off(*a).total_cmp(&off(*b))
    }) else {
        return;
    };
    let real = now - store.time(back).unwrap_or(now);
    if real > view.seconds || (real - age).abs() > view.seconds / 20.0 {
        return;
    }
    if lines.iter().all(|l| l.series.at(back).is_none()) {
        return;
    }
    p.vline(x(real), plot.y_range(), Stroke::new(1.0, DIM));
    let mut rows = Vec::new();
    for line in lines {
        if let Some(v) = line.series.at(back) {
            let at = pos2(x(real), y(v as f64));
            p.circle_filled(at, 5.0, SURFACE);
            p.circle_filled(at, 3.5, line.color);
            rows.push((line.name.to_owned(), show(kind, v as f64, view.fahrenheit), line.color));
        }
    }
    hover.on_hover_ui_at_pointer(|ui| {
        ui.spacing_mut().item_spacing = vec2(8.0, 3.0);
        ui.style_mut().wrap_mode = Some(egui::TextWrapMode::Extend);
        ui.label(egui::RichText::new(ago(real)).font(regular(11.0)).color(MUTED));
        for (name, value, color) in rows {
            ui.horizontal(|ui| {
                let (dot, _) = ui.allocate_exact_size(vec2(8.0, 12.0), Sense::hover());
                ui.painter().circle_filled(dot.center(), 3.5, color);
                ui.label(egui::RichText::new(name).font(regular(12.0)).color(SOFT));
                ui.label(egui::RichText::new(value).font(semibold(12.0)).color(INK));
            });
        }
    });
}

/// A line of colored dots with names, right-aligned in `r`.
pub fn legend(ui: &Ui, r: Rect, items: &[(&str, Color32)]) {
    let mut right = r.right();
    for (name, color) in items.iter().rev() {
        let w = width(ui, name, regular(11.5));
        text(ui, pos2(right - w, r.center().y), name, regular(11.5), SOFT);
        ui.painter().circle_filled(pos2(right - w - 8.0, r.center().y), 3.5, *color);
        right -= w + 24.0;
    }
}

pub fn width(ui: &Ui, s: &str, font: FontId) -> f32 {
    ui.painter().layout_no_wrap(s.to_owned(), font, INK).size().x
}

pub fn right(ui: &Ui, at: egui::Pos2, s: &str, font: FontId, ink: Color32) {
    ui.painter().text(at, Align2::RIGHT_CENTER, s, font, ink);
}

pub fn meter(ui: &Ui, r: Rect, share: f64, color: Color32) {
    let p = ui.painter();
    p.rect_filled(r, 2, CANVAS);
    let w = r.width() * share.clamp(0.0, 1.0) as f32;
    if w >= 1.0 {
        p.rect_filled(Rect::from_min_size(r.min, vec2(w, r.height())), 2, color);
    }
}

/// How close a temperature is to what its maker calls critical.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Heat {
    Fine,
    Hot,
    Critical,
}

pub fn heat(value: f64, limit: Option<f64>) -> Heat {
    match limit {
        Some(l) if value >= l - 1.0 => Heat::Critical,
        Some(l) if value >= l - 10.0 => Heat::Hot,
        _ => Heat::Fine,
    }
}

/// A warning sign with its word, so the state never depends on color alone.
/// Returns the space it took.
pub fn heat_mark(ui: &Ui, right_center: egui::Pos2, state: Heat) -> f32 {
    let (word, color) = match state {
        Heat::Fine => return 0.0,
        Heat::Hot => ("Hot", WARNING),
        Heat::Critical => ("At limit", CRITICAL),
    };
    let w = width(ui, word, semibold(11.0));
    right(ui, right_center, word, semibold(11.0), SOFT);
    let c = right_center - vec2(w + 10.0, 0.0);
    let p = ui.painter();
    p.add(Shape::convex_polygon(vec![c + vec2(0.0, -5.0), c + vec2(5.5, 4.5), c + vec2(-5.5, 4.5)], color, Stroke::NONE));
    p.vline(c.x, c.y - 2.0..=c.y + 1.5, Stroke::new(1.3, CANVAS));
    p.circle_filled(c + vec2(0.0, 3.1), 0.8, CANVAS);
    w + 24.0
}

/// One choice out of a few, side by side. Returns the new choice when it changes.
pub fn segments(ui: &mut Ui, id: &str, right_top: egui::Pos2, items: &[&str], current: usize) -> (f32, Option<usize>) {
    let widths: Vec<f32> = items.iter().map(|s| width(ui, s, semibold(11.5)) + 18.0).collect();
    let total: f32 = widths.iter().sum();
    let r = Rect::from_min_size(right_top - vec2(total, 0.0), vec2(total, 26.0));
    ui.painter().rect(r, 5, SURFACE, Stroke::new(1.0, LINE), StrokeKind::Inside);
    let (mut x, mut picked) = (r.left(), None);
    for (i, (item, w)) in items.iter().zip(widths).enumerate() {
        let cell = Rect::from_min_size(pos2(x, r.top()), vec2(w, r.height()));
        x += w;
        let resp = ui.interact(cell, ui.make_persistent_id((id, i)), Sense::click());
        let on = i == current;
        resp.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::RadioButton, true, on, *item));
        if on || resp.hovered() || resp.has_focus() {
            let edge = if resp.has_focus() { ACCENT } else { Color32::TRANSPARENT };
            ui.painter().rect(cell.shrink(2.0), 4, if on { TINT } else { SURFACE_HOVER }, Stroke::new(1.0, edge), StrokeKind::Inside);
        }
        ui.painter().text(cell.center(), Align2::CENTER_CENTER, item, semibold(11.5), if on { INK } else { MUTED });
        if resp.clicked() && !on {
            picked = Some(i);
        }
    }
    (total, picked)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scales_end_on_round_numbers() {
        assert_eq!(round_up(37.0, Kind::Power), 50.0);
        assert_eq!(round_up(100.0, Kind::Power), 100.0);
        assert_eq!(round_up(0.0, Kind::Rate), 1.0);
        assert_eq!(round_up(1500.0, Kind::Data), 2048.0);
    }

    #[test]
    fn close_ranges_hold_their_values() {
        for (a, b, least) in [(11.748, 11.755, 0.5), (71.0, 75.0, 10.0), (0.0, 0.0, 1.0), (1.05, 1.14, 0.2), (3.0, 997.0, 1.0)] {
            let (low, high) = limits(Scale::Fit(least), &[vec![vec![(1.0, a), (0.0, b)]]], Kind::Volt);
            assert!(low <= a && high >= b && high > low, "{a} {b}: {low} {high}");
        }
        assert_eq!(limits(Scale::Fit(10.0), &[vec![vec![(1.0, 71.0), (0.0, 75.0)]]], Kind::Temp), (65.0, 85.0));
    }

    #[test]
    fn heat_follows_the_makers_limit() {
        assert_eq!(heat(85.0, Some(100.0)), Heat::Fine);
        assert_eq!(heat(92.0, Some(100.0)), Heat::Hot);
        assert_eq!(heat(100.0, Some(100.0)), Heat::Critical);
        assert_eq!(heat(140.0, None), Heat::Fine);
    }
}
