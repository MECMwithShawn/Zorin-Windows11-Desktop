use gdk::prelude::*;
use gdk_pixbuf::Pixbuf;
use glib::variant::ToVariant;
use std::{
    collections::HashMap,
    path::PathBuf,
    time::{Duration, SystemTime},
};
use x11rb::{
    connection::Connection,
    protocol::xproto::{AtomEnum, ConnectionExt, MapState},
};

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Mode {
    Rectangle,
    Freeform,
    Window,
    Fullscreen,
}
#[derive(Clone, Copy, Debug)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}
impl Rect {
    pub fn contains(&self, x: f64, y: f64) -> bool {
        x >= self.x as f64
            && y >= self.y as f64
            && x < (self.x + self.w) as f64
            && y < (self.y + self.h) as f64
    }
}
pub fn desktop() -> Result<Pixbuf, String> {
    let root = gdk::Window::default_root_window();
    let (_, _, w, h) = root.geometry();
    if w as i64 * h as i64 > 40_000_000 {
        return Err("Desktop exceeds the 40 megapixel capture limit.".into());
    }
    root.pixbuf(0, 0, w, h)
        .ok_or("The desktop could not be captured.".into())
}
pub fn windows() -> Vec<Rect> {
    windows_inner().unwrap_or_default()
}
fn windows_inner() -> Result<Vec<Rect>, Box<dyn std::error::Error>> {
    let (c, screen) = x11rb::connect(None)?;
    let root = c.setup().roots[screen].root;
    let atom = |name: &[u8]| -> Result<u32, Box<dyn std::error::Error>> {
        Ok(c.intern_atom(false, name)?.reply()?.atom)
    };
    let stack = atom(b"_NET_CLIENT_LIST_STACKING")?;
    let ext = atom(b"_NET_FRAME_EXTENTS")?;
    let kind = atom(b"_NET_WM_WINDOW_TYPE")?;
    let desktop = atom(b"_NET_WM_WINDOW_TYPE_DESKTOP")?;
    let dock = atom(b"_NET_WM_WINDOW_TYPE_DOCK")?;
    let ids = c
        .get_property(false, root, stack, AtomEnum::WINDOW, 0, 4096)?
        .reply()?;
    let ids = ids
        .value32()
        .map(|v| v.collect::<Vec<_>>())
        .unwrap_or_default();
    let ids = if ids.is_empty() {
        c.query_tree(root)?.reply()?.children
    } else {
        ids
    };
    let mut result = vec![];
    for id in ids.into_iter().rev() {
        let Ok(attrs) = c.get_window_attributes(id)?.reply() else {
            continue;
        };
        if attrs.map_state != MapState::VIEWABLE {
            continue;
        }
        let Ok(geom) = c.get_geometry(id)?.reply() else {
            continue;
        };
        let Ok(pos) = c.translate_coordinates(id, root, 0, 0)?.reply() else {
            continue;
        };
        let types = c
            .get_property(false, id, kind, AtomEnum::ATOM, 0, 16)?
            .reply()?;
        if types
            .value32()
            .is_some_and(|mut v| v.any(|t| t == desktop || t == dock))
        {
            continue;
        }
        let e = c
            .get_property(false, id, ext, AtomEnum::CARDINAL, 0, 4)?
            .reply()?;
        let e = e
            .value32()
            .map(|v| v.collect::<Vec<_>>())
            .unwrap_or_default();
        let e = if e.len() == 4 { e } else { vec![0; 4] };
        result.push(Rect {
            x: pos.dst_x as i32 - e[0] as i32,
            y: pos.dst_y as i32 - e[2] as i32,
            w: geom.width as i32 + (e[0] + e[1]) as i32,
            h: geom.height as i32 + (e[2] + e[3]) as i32,
        });
    }
    Ok(result)
}
// Wayland capture is mediated by the desktop portal, including user consent.
// GNOME's picker also saves the snip itself; that file comes back with the picture.
pub fn portal(
    done: impl FnOnce(Result<(Pixbuf, Option<PathBuf>), String>) + 'static,
) -> Result<(), String> {
    // Some file systems keep times to two seconds.
    let asked = SystemTime::now() - Duration::from_secs(2);
    portal_request("Screenshot", move |r| {
        done(r.and_then(|results| {
            let uri = results
                .get("uri")
                .and_then(|v| v.get::<String>())
                .ok_or("No screenshot returned")?;
            let (file, _) = glib::filename_from_uri(&uri).map_err(|e| e.to_string())?;
            let image = crate::load_image(&file)?;
            // Only a file made for this request is ours to keep, move or remove.
            let made = std::fs::symlink_metadata(&file)
                .is_ok_and(|m| m.is_file() && m.modified().is_ok_and(|t| t >= asked));
            Ok((image, made.then_some(file)))
        }))
    })
}
pub fn pick_color(
    done: impl FnOnce(Result<(f64, f64, f64), String>) + 'static,
) -> Result<(), String> {
    portal_request("PickColor", move |r| {
        done(r.and_then(|v| {
            v.get("color")
                .and_then(|v| v.get::<(f64, f64, f64)>())
                .filter(|(r, g, b)| {
                    [*r, *g, *b]
                        .iter()
                        .all(|v| v.is_finite() && (0. ..=1.).contains(v))
                })
                .ok_or("No valid color returned".into())
        }))
    })
}
fn portal_request(
    method: &'static str,
    done: impl FnOnce(Result<HashMap<String, glib::Variant>, String>) + 'static,
) -> Result<(), String> {
    let bus = gio::bus_get_sync(gio::BusType::Session, gio::Cancellable::NONE)
        .map_err(|e| e.to_string())?;
    let token = format!("snip{}_{}", std::process::id(), glib::monotonic_time());
    let sender = bus
        .unique_name()
        .ok_or("No session bus identity")?
        .trim_start_matches(':')
        .replace('.', "_");
    let request = format!("/org/freedesktop/portal/desktop/request/{sender}/{token}");
    let cb = std::rc::Rc::new(std::cell::RefCell::new(Some(done)));
    let cb2 = cb.clone();
    let watch = std::rc::Rc::new(std::cell::RefCell::new(None));
    let watch2 = watch.clone();
    let id = bus.signal_subscribe(
        Some("org.freedesktop.portal.Desktop"),
        Some("org.freedesktop.portal.Request"),
        Some("Response"),
        Some(&request),
        None,
        gio::DBusSignalFlags::NONE,
        move |b, _, _, _, _, p| {
            if let Some(id) = watch2.borrow_mut().take() {
                b.signal_unsubscribe(id)
            }
            if let Some(cb) = cb2.borrow_mut().take() {
                cb((|| {
                    let (code, results) = p
                        .get::<(u32, HashMap<String, glib::Variant>)>()
                        .ok_or("Invalid screenshot response")?;
                    if code != 0 {
                        return Err("Capture cancelled.".into());
                    }
                    Ok(results)
                })());
            }
        },
    );
    *watch.borrow_mut() = Some(id);
    let opts = HashMap::from([
        ("handle_token", token.to_variant()),
        ("interactive", true.to_variant()),
    ]);
    let failure_cb = cb.clone();
    let failure_watch = watch.clone();
    let failure_bus = bus.clone();
    bus.call(
        Some("org.freedesktop.portal.Desktop"),
        "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Screenshot",
        method,
        Some(&("", opts).to_variant()),
        None,
        gio::DBusCallFlags::NONE,
        5000,
        gio::Cancellable::NONE,
        move |result| {
            if let Err(e) = result {
                if let Some(id) = failure_watch.borrow_mut().take() {
                    failure_bus.signal_unsubscribe(id);
                }
                if let Some(cb) = failure_cb.borrow_mut().take() {
                    cb(Err(e.to_string()));
                }
            }
        },
    );
    // A vanished portal must not leave the editor hidden indefinitely.
    glib::timeout_add_local_once(std::time::Duration::from_secs(120), move || {
        if let Some(id) = watch.borrow_mut().take() {
            bus.signal_unsubscribe(id);
            let _ = bus.call_sync(
                Some("org.freedesktop.portal.Desktop"),
                &request,
                "org.freedesktop.portal.Request",
                "Close",
                None,
                None,
                gio::DBusCallFlags::NONE,
                2000,
                gio::Cancellable::NONE,
            );
        }
        if let Some(cb) = cb.borrow_mut().take() {
            cb(Err("Screen capture timed out.".into()))
        }
    });
    Ok(())
}
