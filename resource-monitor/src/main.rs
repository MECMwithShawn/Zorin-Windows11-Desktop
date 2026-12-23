//! Resource Monitor for the Windows 11 theme: system resources and every sensor.
mod chart;
mod pages;
mod settings;
mod style;
mod tables;

use chart::*;
use eframe::egui::{self, Align2, Key, Modifiers, Rect, Sense, Stroke, TextureHandle, Ui, pos2, vec2};
use monitor::procs::Process;
use monitor::sampler::{self, Facts, Shared, lock};
use monitor::store::{Kind, Store, show};
use settings::Settings;
use std::sync::Arc;
use std::sync::atomic::Ordering::Relaxed;
use std::time::Instant;
use style::*;

const SIDEBAR: f32 = 218.0;
const RANGES: [(&str, f64); 4] = [("1 min", 60.0), ("5 min", 300.0), ("15 min", 900.0), ("1 hour", 3600.0)];
const SPEEDS: [(&str, u64); 4] = [("0.5 s", 500), ("1 s", 1000), ("2 s", 2000), ("5 s", 5000)];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Page {
    Overview,
    Processor,
    Graphics,
    Memory,
    Storage,
    Network,
    Power,
    Sensors,
    Programs,
}

impl Page {
    const ALL: [(Page, &'static str, &'static str, Glyph); 9] = [
        (Page::Overview, "overview", "Overview", Glyph::Overview),
        (Page::Processor, "cpu", "Processor", Glyph::Chip),
        (Page::Graphics, "gpu", "Graphics", Glyph::Card),
        (Page::Memory, "memory", "Memory", Glyph::Memory),
        (Page::Storage, "storage", "Storage", Glyph::Drive),
        (Page::Network, "network", "Network", Glyph::Network),
        (Page::Power, "power", "Power and battery", Glyph::Power),
        (Page::Sensors, "sensors", "All sensors", Glyph::Gauge),
        (Page::Programs, "programs", "Programs", Glyph::Programs),
    ];

    fn from_word(word: &str) -> Option<Page> {
        Self::ALL.iter().find(|p| p.1 == word.trim_start_matches('-')).map(|p| p.0)
    }

    fn title(self) -> &'static str {
        Self::ALL.iter().find(|p| p.0 == self).map_or("", |p| p.2)
    }
}

/// What a page can see while it is drawn.
pub struct Now<'a> {
    pub store: &'a Store,
    pub facts: &'a Facts,
    pub processes: &'a [Process],
    pub view: View,
}

impl Now<'_> {
    pub fn show(&self, id: &str) -> Option<String> {
        let s = self.store.get(id)?;
        Some(show(s.kind, s.last?, self.view.fahrenheit))
    }

    pub fn show_or(&self, id: &str) -> String {
        self.show(id).unwrap_or_else(|| "–".into())
    }

    /// The processor's own whole-chip temperature, whichever driver has it.
    pub fn cpu_temp(&self) -> Option<&monitor::store::Series> {
        let on = |s: &&monitor::store::Series| s.kind == Kind::Temp && s.last.is_some();
        let find = |f: &dyn Fn(&str, &str) -> bool| self.store.series.iter().filter(on).find(|s| f(&s.id, &s.name));
        find(&|id, name| id.starts_with("hw/coretemp/") && name == "Whole package")
            .or_else(|| find(&|id, name| id.starts_with("hw/k10temp/") && (name == "Tctl" || name == "Tdie")))
            .or_else(|| find(&|id, _| id.starts_with("zone/")))
    }
}

pub struct App {
    mark: TextureHandle,
    shared: Arc<Shared>,
    settings: Settings,
    pub page: Page,
    pub sensors: tables::SensorTable,
    pub programs: tables::ProgramTable,
    pub notice: Option<(String, Instant)>,
    pub focus_search: bool,
    #[cfg(feature = "shots")]
    shots: Option<(std::path::PathBuf, usize, Instant, bool)>,
}

impl App {
    fn new(page: Page, ctx: &egui::Context, icon: &egui::IconData) -> Self {
        configure(ctx);
        let mark = ctx.load_texture(
            "zorin11-resource-monitor-mark",
            egui::ColorImage::from_rgba_unmultiplied([icon.width as usize, icon.height as usize], &icon.rgba),
            egui::TextureOptions::LINEAR,
        );
        let settings = Settings::load();
        let wake = ctx.clone();
        let shared = sampler::start(settings.interval_ms, move || wake.request_repaint());
        Self {
            mark,
            shared,
            settings,
            page,
            sensors: Default::default(),
            programs: Default::default(),
            notice: None,
            focus_search: false,
            #[cfg(feature = "shots")]
            shots: std::env::var_os("RESOURCE_MONITOR_SHOTS").map(|d| (d.into(), 0, Instant::now(), false)),
        }
    }

    fn sidebar(&mut self, ui: &mut Ui, r: Rect, now: &Now) {
        let gpu = now.facts.gpus.first().map(|g| g.id.clone()).unwrap_or_default();
        let level = now.facts.batteries.first().map(|b| format!("bat/{}/level", b.name));
        let height = ((r.height() - 16.0) / Page::ALL.len() as f32).clamp(38.0, 58.0);
        for (i, (page, _, title, icon)) in Page::ALL.into_iter().enumerate() {
            let cell = Rect::from_min_size(
                pos2(r.left() + 8.0, r.top() + 8.0 + i as f32 * height),
                vec2(r.width() - 16.0, height - 4.0),
            );
            let resp = ui.interact(cell, ui.make_persistent_id(("page", i)), Sense::click());
            let on = self.page == page;
            resp.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::SelectableLabel, true, on, title));
            if on || resp.hovered() || resp.has_focus() {
                ui.painter().rect_filled(cell, 6, if on { TINT } else { SURFACE_HOVER });
            }
            if on {
                let bar = Rect::from_center_size(pos2(cell.left() + 1.5, cell.center().y), vec2(3.0, 18.0));
                ui.painter().rect_filled(bar, 1, ACCENT);
            }
            glyph(ui, icon, pos2(cell.left() + 21.0, cell.center().y), if on { ACCENT } else { MUTED });
            let (graph, detail): (Option<(String, egui::Color32, Scale)>, String) = match page {
                Page::Overview => (None, now.facts.computer.clone()),
                Page::Processor => {
                    let temp = now.cpu_temp().and_then(|s| Some(show(s.kind, s.last?, now.view.fahrenheit)));
                    let load = now.show_or("cpu/load");
                    (Some(("cpu/load".into(), BLUE, Scale::Percent)), [Some(load), temp].into_iter().flatten().collect::<Vec<_>>().join("  ·  "))
                }
                Page::Graphics => {
                    let id = |s: &str| format!("gpu/{gpu}/{s}");
                    let parts = [now.show(&id("load")), now.show(&id("temp"))];
                    let text = parts.into_iter().flatten().collect::<Vec<_>>().join("  ·  ");
                    let asleep = now.facts.gpus.first().is_some_and(|g| g.asleep);
                    (Some((id("load"), ORANGE, Scale::Percent)), if asleep { "Asleep".into() } else { text })
                }
                Page::Memory => (Some(("mem/load".into(), AQUA, Scale::Percent)), format!("{}  ·  {}", now.show_or("mem/load"), now.show_or("mem/used"))),
                Page::Storage => (Some(("disk/write".into(), ORANGE, Scale::Zero(1e6))), format!("Writing {}", now.show_or("disk/write"))),
                Page::Network => (Some(("net/down".into(), BLUE, Scale::Zero(1e5))), format!("Down {}", now.show_or("net/down"))),
                Page::Power => match now.facts.batteries.first() {
                    Some(b) => {
                        let state = if b.plugged { "Plugged in" } else { "On battery" };
                        (None, format!("{}  ·  {state}", level.as_deref().map_or("–".into(), |l| now.show_or(l))))
                    }
                    None => (None, now.show("cpu/watts/package-0").unwrap_or_else(|| "Voltages and watts".into())),
                },
                Page::Sensors => (None, format!("{} live", now.store.series.iter().filter(|s| s.last.is_some()).count())),
                Page::Programs => (None, if now.processes.is_empty() { "See what is running".into() } else { format!("{} running", now.processes.len()) }),
            };
            let words = Rect::from_min_max(pos2(cell.left() + 40.0, cell.top()), pos2(cell.right() - if graph.is_some() { 54.0 } else { 6.0 }, cell.bottom()));
            label(ui, words.translate(vec2(0.0, -8.0)), title, semibold(12.5), if on { INK } else { SOFT });
            label(ui, words.translate(vec2(0.0, 8.5)), &detail, regular(11.0), MUTED);
            if let Some((id, color, scale)) = graph
                && let Some(series) = now.store.get(&id)
            {
                let spot = Rect::from_center_size(pos2(cell.right() - 29.0, cell.center().y), vec2(46.0, 24.0));
                let view = View { seconds: 60.0, ..now.view };
                chart::graph(ui, &format!("side{i}"), spot, now.store, &[Line { series, name: title, color }], scale, view, false);
            }
            if resp.clicked() {
                self.page = page;
            }
        }
    }

    fn header(&mut self, ui: &mut Ui, r: Rect, now: &Now) {
        text(ui, pos2(r.left(), r.center().y - 8.0), self.page.title(), semibold(20.0), INK);
        let up = now.facts.uptime as u64;
        let sub = match self.page {
            Page::Overview => format!("{}  ·  BIOS {}  ·  on for {} d {} h {} min", now.facts.computer, now.facts.bios, up / 86400, up / 3600 % 24, up / 60 % 60),
            Page::Processor => now.facts.cpu.model.clone(),
            Page::Graphics => now.facts.gpus.iter().map(|g| g.name.as_str()).collect::<Vec<_>>().join("  ·  "),
            Page::Memory => format!("{} usable", now.show_or("mem/total")),
            Page::Storage => format!("{} drives, {} volumes", now.facts.drives.iter().filter(|d| !d.name.starts_with("md")).count(), now.facts.volumes.len()),
            Page::Network => format!("{} connected", now.facts.links.iter().filter(|l| l.up && l.kind != "Virtual").count()),
            Page::Power => "Voltages, watts and battery health".into(),
            Page::Sensors => "Every reading this computer reports, with its lowest, average and highest".into(),
            Page::Programs => "Click a program to select it".into(),
        };
        let y = r.top() + 20.0;
        let temp = usize::from(self.settings.fahrenheit);
        let (w, pick) = segments(ui, "unit", pos2(r.right(), y), &["°C", "°F"], temp);
        let mut edge = r.right() - w - 10.0;
        let mut changed = pick.is_some();
        if let Some(i) = pick {
            self.settings.fahrenheit = i == 1;
        }
        let names = SPEEDS.map(|s| s.0);
        let at = SPEEDS.iter().position(|s| s.1 == self.settings.interval_ms).unwrap_or(1);
        let (w, pick) = segments(ui, "speed", pos2(edge, y), &names, at);
        if let Some(i) = pick {
            self.settings.interval_ms = SPEEDS[i].1;
            self.shared.interval_ms.store(SPEEDS[i].1, Relaxed);
            changed = true;
        }
        right(ui, pos2(edge, y - 9.0), "Update every", regular(10.5), DIM);
        edge -= w + 10.0;
        let names = RANGES.map(|s| s.0);
        let at = RANGES.iter().position(|s| s.1 == self.settings.range).unwrap_or(0);
        let (w, pick) = segments(ui, "range", pos2(edge, y), &names, at);
        if let Some(i) = pick {
            self.settings.range = RANGES[i].1;
            changed = true;
        }
        right(ui, pos2(edge, y - 9.0), "Graphs show", regular(10.5), DIM);
        edge -= w + 12.0;
        label(ui, Rect::from_min_max(pos2(r.left(), r.center().y + 4.0), pos2(edge.max(r.left() + 60.0), r.center().y + 22.0)), &sub, regular(12.0), MUTED);
        if changed {
            self.settings.save();
        }
    }

    fn keys(&mut self, ctx: &egui::Context) {
        const NUMBERS: [Key; 9] = [Key::Num1, Key::Num2, Key::Num3, Key::Num4, Key::Num5, Key::Num6, Key::Num7, Key::Num8, Key::Num9];
        for (key, page) in NUMBERS.into_iter().zip(Page::ALL) {
            if ctx.input_mut(|i| i.consume_key(Modifiers::COMMAND, key)) {
                self.page = page.0;
            }
        }
        if ctx.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::F)) {
            if !matches!(self.page, Page::Sensors | Page::Programs) {
                self.page = Page::Sensors;
            }
            self.focus_search = true;
        }
    }

    #[cfg(feature = "shots")]
    fn take_shots(&mut self, ctx: &egui::Context) {
        let Some((dir, n, since, asked)) = &mut self.shots else { return };
        ctx.request_repaint();
        let image = ctx.input(|i| i.events.iter().find_map(|e| match e {
            egui::Event::Screenshot { image, .. } => Some(Arc::clone(image)),
            _ => None,
        }));
        if let Some(image) = image {
            let mut data = format!("P6\n{} {}\n255\n", image.size[0], image.size[1]).into_bytes();
            image.pixels.iter().for_each(|p| data.extend([p.r(), p.g(), p.b()]));
            let _ = std::fs::write(dir.join(format!("{}-{}.ppm", *n + 1, Page::ALL[*n].1)), data);
            (*n, *since, *asked) = (*n + 1, Instant::now(), false);
            if *n == Page::ALL.len() {
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                self.shots = None;
                return;
            }
        }
        self.page = Page::ALL[*n].0;
        let wait = if *n == 0 { 12.0 } else { 1.6 };
        if !*asked && since.elapsed().as_secs_f32() > wait {
            *asked = true;
            ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default()));
        }
    }
}

impl eframe::App for App {
    fn clear_color(&self, _visuals: &egui::Visuals) -> [f32; 4] {
        // The rounded corners show what is behind the window.
        [0.0; 4]
    }

    fn ui(&mut self, ui: &mut Ui, _frame: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        #[cfg(feature = "shots")]
        self.take_shots(&ctx);
        self.keys(&ctx);
        let window = ui.max_rect();
        let maximized = ctx.input(|i| i.viewport().maximized.unwrap_or(false));
        backdrop(ui, window, maximized);
        title_bar(ui, &self.mark, maximized);
        let top = ui.cursor().min.y;

        let shared = Arc::clone(&self.shared);
        let listing = matches!(self.page, Page::Overview | Page::Programs | Page::Graphics);
        shared.want_processes.store(listing, Relaxed);
        shared.want_repeats.store(self.page == Page::Sensors, Relaxed);
        let facts = lock(&shared.facts).clone();
        let processes = lock(&shared.processes).clone();
        let mut store = lock(&shared.store);
        let now = Now {
            store: &store,
            facts: &facts,
            processes: &processes,
            view: View { seconds: self.settings.range, fahrenheit: self.settings.fahrenheit },
        };
        let side = Rect::from_min_max(pos2(window.left(), top), pos2(window.left() + SIDEBAR, window.bottom()));
        self.sidebar(ui, side, &now);
        let area = Rect::from_min_max(pos2(side.right() + 14.0, top), pos2(window.right() - 14.0, window.bottom() - 10.0));
        let head = Rect::from_min_size(area.min, vec2(area.width() - 4.0, 62.0));
        self.header(ui, head, &now);
        let body = Rect::from_min_max(pos2(area.left(), head.bottom() + 4.0), area.max);
        let mut inner = child(ui, "body", body);
        if store.times.len() < 2 {
            text(&inner, pos2(body.left(), body.top() + 20.0), "Taking the first readings…", regular(13.0), MUTED);
        } else {
            match self.page {
                Page::Sensors => self.sensor_page(&mut inner, body, &now),
                Page::Programs => self.program_page(&mut inner, body, &now),
                page => {
                    egui::ScrollArea::vertical().id_salt(page.title()).auto_shrink(false).show(&mut inner, |ui| {
                        ui.set_max_width(body.width() - 14.0);
                        pages::draw(ui, page, &now);
                        ui.add_space(8.0);
                    });
                }
            }
        }
        if std::mem::take(&mut self.sensors.reset) {
            store.reset();
        }
        if std::mem::take(&mut self.sensors.export) {
            let when = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64());
            let csv = store.csv(when);
            self.notice = Some((settings::export(&csv), Instant::now()));
        }
        drop(store);
        if let Some((words, at)) = &self.notice {
            if at.elapsed().as_secs() < 8 {
                let w = width(ui, words, regular(12.5)) + 32.0;
                let r = Rect::from_min_size(pos2(area.center().x - w / 2.0, window.bottom() - 52.0), vec2(w, 34.0));
                let p = ctx.layer_painter(egui::LayerId::new(egui::Order::Tooltip, egui::Id::new("notice")));
                p.rect(r, 7, SURFACE_HOVER, Stroke::new(1.0, ACCENT), egui::StrokeKind::Inside);
                p.text(r.center(), Align2::CENTER_CENTER, words, regular(12.5), INK);
            } else {
                self.notice = None;
            }
        }
        window_frame(&ctx, window, maximized);
    }
}

fn main() -> eframe::Result {
    let word = std::env::args().nth(1).unwrap_or_default();
    if matches!(word.as_str(), "--help" | "-h" | "--version") {
        println!("Resource Monitor {}\n\nUsage: zorin11-resource-monitor [PAGE]\nPages: {}", env!("CARGO_PKG_VERSION"), Page::ALL.map(|p| p.1).join(", "));
        return Ok(());
    }
    let page = Page::from_word(&word).unwrap_or(Page::Overview);
    let icon = Arc::new(eframe::icon_data::from_png_bytes(include_bytes!("../icon.png")).expect("bundled icon"));
    eframe::run_native(
        "Resource Monitor",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_app_id("zorin11-resource-monitor")
                .with_decorations(false)
                .with_transparent(true)
                .with_icon(Arc::clone(&icon))
                .with_inner_size([1280.0, 940.0])
                .with_min_inner_size([980.0, 560.0]),
            renderer: eframe::Renderer::Glow,
            ..Default::default()
        },
        Box::new(move |cc| Ok(Box::new(App::new(page, &cc.egui_ctx, &icon)))),
    )
}
