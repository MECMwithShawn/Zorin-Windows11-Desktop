//! The Windows 11 theme's type, colors and window controls, matching its Settings app.
use eframe::egui::{
    self, Align, Align2, Color32, Context, CursorIcon, FontData, FontDefinitions, FontFamily,
    FontId, Id, LayerId, Order, PointerButton, Pos2, Rect, ResizeDirection, Response, Sense,
    Stroke, StrokeKind, TextureHandle, Ui, Vec2, ViewportCommand, WidgetInfo, WidgetType, pos2,
    vec2,
};
use std::sync::Arc;

/// The theme's accent, for anything selected.
pub const ACCENT: Color32 = Color32::from_rgb(0x60, 0xCD, 0xFF);
/// The darkest tone: meter tracks, fields and text on the accent color.
pub const CANVAS: Color32 = Color32::from_rgb(22, 35, 50);
/// A card as it looks over the window's blue.
pub const SURFACE: Color32 = Color32::from_rgb(43, 62, 81);
pub const SURFACE_HOVER: Color32 = Color32::from_rgb(54, 74, 94);
pub const LINE: Color32 = Color32::from_rgb(66, 88, 109);
pub const INK: Color32 = Color32::from_rgb(255, 255, 255);
pub const SOFT: Color32 = Color32::from_rgb(214, 224, 234);
pub const MUTED: Color32 = Color32::from_rgb(193, 205, 217);
pub const DIM: Color32 = Color32::from_rgb(165, 181, 197);

pub const TINT: Color32 = Color32::from_rgb(58, 82, 105);
pub const RED: Color32 = Color32::from_rgb(248, 157, 150);
const CLOSE_HOVER: Color32 = Color32::from_rgb(196, 43, 28);
pub const ROUND: u8 = 9;
const TITLE_HEIGHT: f32 = 40.0;
const CONTROL_WIDTH: f32 = 46.0;
const APP_ICON_SIZE: f32 = 20.0;
const RESIZE_MARGIN: f32 = 4.0;
const SEMIBOLD: &str = "semibold";

fn white(alpha: f32) -> Color32 {
    Color32::from_white_alpha((alpha * 255.0).round() as u8)
}

pub fn regular(size: f32) -> FontId {
    FontId::proportional(size)
}

pub fn semibold(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name(SEMIBOLD.into()))
}

/// Inter is the desktop's UI font. It is read from the system at start; egui's bundled
/// font is the fallback.
fn install_fonts(ctx: &Context) {
    const FOLDERS: [&str; 4] = [
        "/usr/share/fonts/truetype/inter-zorin-os",
        "/usr/share/fonts/truetype/inter",
        "/usr/share/fonts/opentype/inter",
        "/usr/share/fonts/inter",
    ];
    let read = |stem: &str| {
        FOLDERS.iter().find_map(|folder| {
            ["ttf", "otf"]
                .iter()
                .find_map(|kind| std::fs::read(format!("{folder}/{stem}.{kind}")).ok())
        })
    };
    let mut fonts = FontDefinitions::default();
    let mut strong = fonts
        .families
        .get(&FontFamily::Proportional)
        .cloned()
        .unwrap_or_default();
    if let Some(bytes) = read("Inter-Regular") {
        fonts
            .font_data
            .insert("inter".to_owned(), Arc::new(FontData::from_owned(bytes)));
        fonts
            .families
            .entry(FontFamily::Proportional)
            .or_default()
            .insert(0, "inter".to_owned());
        strong.insert(0, "inter".to_owned());
    }
    if let Some(bytes) = read("Inter-SemiBold") {
        fonts.font_data.insert(
            "inter-semibold".to_owned(),
            Arc::new(FontData::from_owned(bytes)),
        );
        strong.insert(0, "inter-semibold".to_owned());
    }
    fonts
        .families
        .insert(FontFamily::Name(SEMIBOLD.into()), strong);
    ctx.set_fonts(fonts);
}

pub fn configure(ctx: &Context) {
    install_fonts(ctx);
    ctx.set_theme(egui::Theme::Dark);
    ctx.global_style_mut(|style| {
        let mut visuals = egui::Visuals::dark();
        visuals.panel_fill = CANVAS;
        visuals.window_fill = Color32::from_rgb(35, 54, 74);
        visuals.window_stroke = Stroke::new(1.0, white(0.08));
        visuals.window_corner_radius = 8.into();
        visuals.extreme_bg_color = CANVAS;
        visuals.override_text_color = Some(INK);
        visuals.weak_text_color = Some(MUTED);
        visuals.selection.bg_fill = TINT;
        visuals.selection.stroke = Stroke::new(1.0, ACCENT);
        visuals.widgets.inactive.bg_fill = SURFACE_HOVER;
        visuals.widgets.inactive.bg_stroke = Stroke::new(1.0, LINE);
        visuals.widgets.hovered.bg_fill = TINT;
        visuals.widgets.hovered.bg_stroke = Stroke::new(1.0, ACCENT);
        visuals.text_edit_bg_color = Some(CANVAS);
        style.visuals = visuals;
        style.interaction.selectable_labels = false;
        style.spacing.item_spacing = Vec2::ZERO;
        style
            .text_styles
            .insert(egui::TextStyle::Body, regular(13.0));
    });
}

#[derive(Clone, Copy)]
enum Control {
    Minimize,
    Maximize,
    Close,
}

/// The app draws its own title strip (the window has no system header): identity at
/// the left, window controls at the right, and the rest moves the window.
pub fn title_bar(ui: &mut Ui, mark_texture: &TextureHandle, maximized: bool) {
    let ctx = ui.ctx().clone();
    let (bar, _) = ui.allocate_exact_size(vec2(ui.available_width(), TITLE_HEIGHT), Sense::hover());
    let painter = ui.painter().clone();

    let mut right = bar.right();
    for control in [Control::Close, Control::Maximize, Control::Minimize] {
        let rect = Rect::from_min_max(
            pos2(right - CONTROL_WIDTH, bar.top()),
            pos2(right, bar.bottom() - 1.0),
        );
        right -= CONTROL_WIDTH;
        let (name, id) = match control {
            Control::Minimize => ("Minimize", "window-minimize"),
            Control::Maximize if maximized => ("Restore", "window-maximize"),
            Control::Maximize => ("Maximize", "window-maximize"),
            Control::Close => ("Close", "window-close"),
        };
        // Clickable, but left out of the Tab order: the desktop's own shortcuts cover these.
        let response = ui.interact(rect, Id::new(id), Sense::CLICK);
        response.widget_info(|| WidgetInfo::labeled(WidgetType::Button, true, name));
        let hot = response.hovered();
        if hot {
            let fill = match control {
                Control::Close => CLOSE_HOVER,
                _ => white(0.08),
            };
            let corner = if matches!(control, Control::Close) && !maximized { ROUND } else { 0 };
            painter.rect_filled(rect, egui::CornerRadius { ne: corner, ..Default::default() }, fill);
        }
        let ink = Stroke::new(1.0, if hot { Color32::WHITE } else { SOFT });
        let c = rect.center();
        match control {
            Control::Minimize => {
                painter.hline(c.x - 5.0..=c.x + 5.0, c.y + 0.5, ink);
            }
            Control::Maximize if maximized => {
                let back = Rect::from_min_size(pos2(c.x - 2.5, c.y - 5.5), Vec2::splat(8.0));
                let front = Rect::from_min_size(pos2(c.x - 5.5, c.y - 2.5), Vec2::splat(8.0));
                painter.rect_stroke(back, 1, ink, StrokeKind::Inside);
                let cover = if hot { TINT } else { CANVAS };
                painter.rect(front, 1, cover, ink, StrokeKind::Inside);
            }
            Control::Maximize => {
                let square = Rect::from_center_size(c, Vec2::splat(10.0));
                painter.rect_stroke(square, 1, ink, StrokeKind::Inside);
            }
            Control::Close => {
                painter.line_segment([c + vec2(-5.0, -5.0), c + vec2(5.0, 5.0)], ink);
                painter.line_segment([c + vec2(5.0, -5.0), c + vec2(-5.0, 5.0)], ink);
            }
        }
        if response.clicked() {
            ctx.send_viewport_cmd(match control {
                Control::Minimize => ViewportCommand::Minimized(true),
                Control::Maximize => ViewportCommand::Maximized(!maximized),
                Control::Close => ViewportCommand::Close,
            });
        }
    }

    let handle = Rect::from_min_max(bar.min, pos2(right, bar.bottom()));
    let drag = ui.interact(handle, Id::new("window-move"), Sense::CLICK | Sense::DRAG);
    if drag.double_clicked() {
        ctx.send_viewport_cmd(ViewportCommand::Maximized(!maximized));
    } else if drag.drag_started_by(PointerButton::Primary) {
        ctx.send_viewport_cmd(ViewportCommand::StartDrag);
    }

    let mark = Rect::from_center_size(
        pos2(bar.left() + 10.0 + APP_ICON_SIZE / 2.0, bar.center().y),
        Vec2::splat(APP_ICON_SIZE),
    );
    egui::Image::from_texture(mark_texture).paint_at(ui, mark);

    painter.text(
        pos2(mark.right() + 10.0, bar.center().y),
        Align2::LEFT_CENTER,
        "Resource Monitor",
        regular(12.5),
        INK,
    );
}

/// The theme's blue, lightest at the top left, inside rounded corners.
pub fn backdrop(ui: &Ui, window: Rect, maximized: bool) {
    const STOPS: [(f32, [f32; 3]); 3] = [(0.0, [35.0, 60.0, 83.0]), (0.48, [32.0, 52.0, 72.0]), (1.0, [25.0, 42.0, 59.0])];
    let tone = |p: Pos2| {
        let t = (0.35 * (p.x - window.left()) / window.width() + 0.65 * (p.y - window.top()) / window.height()).clamp(0.0, 1.0);
        let (a, b) = if t < STOPS[1].0 { (STOPS[0], STOPS[1]) } else { (STOPS[1], STOPS[2]) };
        let f = (t - a.0) / (b.0 - a.0);
        let mix = |i: usize| (a.1[i] + (b.1[i] - a.1[i]) * f).round() as u8;
        Color32::from_rgb(mix(0), mix(1), mix(2))
    };
    let radius = if maximized { 0.0 } else { ROUND as f32 };
    let mut mesh = egui::Mesh::default();
    // Bands follow the rounded corners; a few columns carry the slant of the shading.
    let mut heights: Vec<f32> = (0..=9).map(|i| radius * i as f32 / 9.0).collect();
    heights.extend((1..8).map(|i| radius + (window.height() - 2.0 * radius) * i as f32 / 8.0));
    heights.extend((0..=9).map(|i| window.height() - radius + radius * i as f32 / 9.0));
    const COLUMNS: u32 = 8;
    for (row, h) in heights.iter().enumerate() {
        let from_edge = h.min(window.height() - h).min(radius);
        let inset = radius - (radius * radius - (radius - from_edge).powi(2)).max(0.0).sqrt();
        for c in 0..=COLUMNS {
            let x = window.left() + inset + (window.width() - 2.0 * inset) * c as f32 / COLUMNS as f32;
            let at = pos2(x, window.top() + h);
            mesh.colored_vertex(at, tone(at));
            if row > 0 && c > 0 {
                let n = row as u32 * (COLUMNS + 1) + c;
                mesh.add_triangle(n, n - 1, n - COLUMNS - 1);
                mesh.add_triangle(n - 1, n - COLUMNS - 2, n - COLUMNS - 1);
            }
        }
    }
    ui.painter().add(egui::Shape::mesh(mesh));
}

/// A thin outline, plus edges and corners that resize the undecorated window.
pub fn window_frame(ctx: &Context, window: Rect, maximized: bool) {
    if maximized {
        return;
    }
    ctx.layer_painter(LayerId::new(Order::Foreground, Id::new("window-outline")))
        .rect_stroke(window, ROUND, Stroke::new(1.0, LINE), StrokeKind::Inside);

    let (pointer, pressed) = ctx.input(|input| {
        let p = &input.pointer;
        let pressed = p.primary_pressed();
        // Motion and the initial press can arrive in the same Wayland frame.
        let position = if pressed {
            p.press_origin()
        } else {
            p.hover_pos()
        };
        (position, pressed)
    });
    let Some(pointer) = pointer else { return };
    let near = |edge: f32, at: f32| (edge - at).abs() <= RESIZE_MARGIN;
    let (west, east) = (
        near(window.left(), pointer.x),
        near(window.right(), pointer.x),
    );
    let (north, south) = (
        near(window.top(), pointer.y),
        near(window.bottom(), pointer.y),
    );
    let (direction, cursor) = match (north, south, west, east) {
        (true, _, true, _) => (ResizeDirection::NorthWest, CursorIcon::ResizeNorthWest),
        (true, _, _, true) => (ResizeDirection::NorthEast, CursorIcon::ResizeNorthEast),
        (_, true, true, _) => (ResizeDirection::SouthWest, CursorIcon::ResizeSouthWest),
        (_, true, _, true) => (ResizeDirection::SouthEast, CursorIcon::ResizeSouthEast),
        (true, ..) => (ResizeDirection::North, CursorIcon::ResizeNorth),
        (_, true, ..) => (ResizeDirection::South, CursorIcon::ResizeSouth),
        (_, _, true, _) => (ResizeDirection::West, CursorIcon::ResizeWest),
        (_, _, _, true) => (ResizeDirection::East, CursorIcon::ResizeEast),
        _ => return,
    };
    ctx.set_cursor_icon(cursor);
    if pressed {
        ctx.send_viewport_cmd(ViewportCommand::BeginResize(direction));
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Glyph {
    Overview,
    Chip,
    Card,
    Memory,
    Drive,
    Network,
    Power,
    Gauge,
    Programs,
}

pub fn glyph(ui: &Ui, icon: Glyph, c: Pos2, ink: Color32) {
    let p = ui.painter();
    let line = Stroke::new(1.4, ink);
    let box_at = |x, y, w, h| Rect::from_min_size(c + vec2(x, y), vec2(w, h));
    let seg = |a: (f32, f32), b: (f32, f32)| {
        p.line_segment([c + vec2(a.0, a.1), c + vec2(b.0, b.1)], line);
    };
    match icon {
        Glyph::Overview => {
            for (x, y) in [(-6.5, -6.5), (1.0, -6.5), (-6.5, 1.0), (1.0, 1.0)] {
                p.rect_stroke(box_at(x, y, 5.5, 5.5), 1, line, StrokeKind::Inside);
            }
        }
        Glyph::Chip => {
            p.rect_stroke(box_at(-4.5, -4.5, 9.0, 9.0), 1, line, StrokeKind::Inside);
            p.rect_filled(box_at(-1.8, -1.8, 3.6, 3.6), 0, ink);
            for at in [-2.3, 2.3] {
                seg((at, -7.0), (at, -4.5));
                seg((at, 4.5), (at, 7.0));
                seg((-7.0, at), (-4.5, at));
                seg((4.5, at), (7.0, at));
            }
        }
        Glyph::Card => {
            p.rect_stroke(box_at(-6.0, -4.5, 13.0, 8.0), 1, line, StrokeKind::Inside);
            p.circle_stroke(c + vec2(0.8, -0.5), 2.3, line);
            seg((-7.5, -6.5), (-7.5, 6.0));
        }
        Glyph::Memory => {
            p.rect_stroke(box_at(-7.0, -4.0, 14.0, 7.0), 1, line, StrokeKind::Inside);
            for x in [-4.0, 0.0, 4.0] {
                seg((x, -1.8), (x, 0.8));
                seg((x, 3.0), (x, 5.5));
            }
        }
        Glyph::Drive => {
            p.rect_stroke(box_at(-7.0, -4.8, 14.0, 9.6), 2, line, StrokeKind::Inside);
            p.circle_filled(c + vec2(3.8, 1.3), 1.0, ink);
        }
        Glyph::Network => {
            seg((-3.0, 6.0), (-3.0, -5.0));
            seg((-6.0, -2.0), (-3.0, -5.5));
            seg((0.0, -2.0), (-3.0, -5.5));
            seg((3.5, -6.0), (3.5, 5.0));
            seg((0.5, 2.0), (3.5, 5.5));
            seg((6.5, 2.0), (3.5, 5.5));
        }
        Glyph::Power => {
            p.rect_stroke(box_at(-7.0, -4.0, 12.5, 8.0), 2, line, StrokeKind::Inside);
            p.rect_filled(box_at(6.0, -1.7, 1.8, 3.4), 0, ink);
            p.rect_filled(box_at(-5.0, -2.0, 6.0, 4.0), 0, ink);
        }
        Glyph::Gauge => {
            let arc = (0..=20)
                .map(|i| {
                    let a = std::f32::consts::PI * (0.85 + 1.3 * i as f32 / 20.0);
                    c + vec2(a.cos() * 6.8, 1.5 + a.sin() * 6.8)
                })
                .collect();
            p.add(egui::Shape::line(arc, line));
            seg((0.0, 1.5), (3.2, -2.5));
            p.circle_filled(c + vec2(0.0, 1.5), 1.6, ink);
        }
        Glyph::Programs => {
            for y in [-4.5, 0.0, 4.5] {
                p.circle_filled(c + vec2(-6.0, y), 1.2, ink);
                seg((-3.0, y), (7.0, y));
            }
        }
    }
}

pub fn panel(ui: &Ui, r: Rect) {
    ui.painter()
        .rect(r, 9, SURFACE, Stroke::new(1.0, LINE), StrokeKind::Inside);
    ui.painter().hline(
        r.left() + 9.0..=r.right() - 9.0,
        r.top() + 1.5,
        Stroke::new(1.0, white(0.035)),
    );
}

#[derive(Clone, Copy)]
pub enum Skin {
    Plain,
    Accent,
    Danger,
}

pub fn button(ui: &mut Ui, rect: Rect, label: &str, skin: Skin, enabled: bool) -> Response {
    let sense = if enabled {
        Sense::click()
    } else {
        Sense::hover()
    };
    let resp = ui.interact(rect, ui.make_persistent_id(label), sense);
    resp.widget_info(|| WidgetInfo::labeled(WidgetType::Button, enabled, label));
    let hot = enabled && (resp.hovered() || resp.has_focus());
    let (fill, border, ink) = match skin {
        Skin::Plain if hot => (SURFACE_HOVER, DIM, INK),
        Skin::Plain => (SURFACE, LINE, SOFT),
        Skin::Accent if hot => (Color32::from_rgb(140, 219, 255), ACCENT, CANVAS),
        Skin::Accent => (ACCENT, ACCENT, CANVAS),
        Skin::Danger if hot => (Color32::from_rgb(85, 47, 53), RED, RED),
        Skin::Danger => (
            Color32::from_rgb(49, 34, 42),
            Color32::from_rgb(93, 59, 67),
            RED,
        ),
    };
    let (fill, border, ink) = if enabled {
        (fill, border, ink)
    } else {
        (SURFACE, LINE, Color32::from_rgb(128, 146, 164))
    };
    ui.painter().rect(
        rect,
        5,
        fill,
        Stroke::new(1.0, if resp.has_focus() { ACCENT } else { border }),
        StrokeKind::Inside,
    );
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        label,
        semibold(12.0),
        ink,
    );
    if enabled {
        resp.on_hover_cursor(CursorIcon::PointingHand)
    } else {
        resp
    }
}

pub fn text(ui: &Ui, pos: Pos2, value: impl ToString, font: FontId, ink: Color32) {
    ui.painter()
        .text(pos, Align2::LEFT_CENTER, value, font, ink);
}

pub fn label(ui: &Ui, r: Rect, value: &str, font: FontId, ink: Color32) {
    let mut job = egui::text::LayoutJob::simple_singleline(value.to_owned(), font, ink);
    job.wrap.max_width = r.width().max(1.0);
    job.wrap.max_rows = 1;
    let galley = ui.painter().layout_job(job);
    ui.painter()
        .with_clip_rect(r.intersect(ui.clip_rect()))
        .galley(
            pos2(r.left(), r.center().y - galley.size().y * 0.5),
            galley,
            ink,
        );
}

pub fn child(ui: &mut Ui, id: &str, rect: Rect) -> Ui {
    let mut child = ui.new_child(
        egui::UiBuilder::new()
            .id_salt(id)
            .max_rect(rect)
            .layout(egui::Layout::top_down(Align::Min)),
    );
    child.set_clip_rect(rect.intersect(ui.clip_rect()));
    child
}
