//! Replay panel coordinates belong to both the input owner and the two renderers.
//! Pointer motion within one control never invalidates the RGBA surface.
use crate::{REPLAY_MENU_VARIABLE_FPS, ReplayMenuStatus, ReplayMenuTelemetry, ReplayShortcutLabel};
pub const WIDTH: u32 = 528;
pub const HEIGHT: u32 = 348;
// Preserve input geometry and rasterize once at the largest presentation size.
pub const MAX_SCALE: u8 = 160;
pub const RASTER_WIDTH: u32 = WIDTH * MAX_SCALE as u32 / 100;
pub const RASTER_HEIGHT: u32 = HEIGHT * MAX_SCALE as u32 / 100;
pub const BYTES: usize = RASTER_WIDTH as usize * RASTER_HEIGHT as usize * 4;
const fn pixel(value: u32) -> u32 {
    value * MAX_SCALE as u32 / 100
}
fn raster_rect((x, y, w, h): Rect) -> Rect {
    (
        pixel(x),
        pixel(y),
        pixel(x + w) - pixel(x),
        pixel(y + h) - pixel(y),
    )
}
pub const SAVE: u8 = 9;
pub const MKV: u8 = 10;
pub const MP4: u8 = 11;
pub const DURATIONS: [&str; 8] = [
    "15 sec", "30 sec", "1 min", "2 min", "3 min", "5 min", "10 min", "15 min",
];
// The middle half of each axis is the menu. The outer quarters map to
// the backdrop on that side, even on ultrawide or small game viewports.
const START: i32 = 2500;
const END: i32 = 7500;

#[must_use]
pub fn pointer(x: u16, y: u16) -> (i32, i32) {
    let coordinate = |value: u16, extent: u32| {
        ((i32::from(value) - START) * extent.cast_signed()).div_euclid(END - START)
    };
    (coordinate(x, WIDTH), coordinate(y, HEIGHT))
}

/// Position the tip in display pixels without first rounding to logical pixels.
#[must_use]
pub fn pointer_axis(value: u16, origin: i32, panel: i32, viewport: i32, cursor: i32) -> i32 {
    let limit = viewport.saturating_sub(cursor).max(0);
    let value = i32::from(value.min(10_000));
    let end = origin.saturating_add(panel);
    let fraction = |span: i32, position: i32, total: i32| {
        i32::try_from(i64::from(span) * i64::from(position) / i64::from(total)).unwrap_or_default()
    };
    if value < START {
        fraction(origin, value, START)
    } else if value < END {
        origin.saturating_add(fraction(panel, value - START, END - START))
    } else {
        end.saturating_add(fraction(
            limit.saturating_sub(end).max(0),
            value - END,
            START,
        ))
    }
    .clamp(0, limit)
}

type Rect = (u32, u32, u32, u32);
#[must_use]
pub fn bounds(code: u8, shortcut: ReplayShortcutLabel) -> Rect {
    match code {
        1..=8 => {
            let i = u32::from(code - 1);
            (23 + i % 4 * 123, 167 + i / 4 * 52, 113, 42)
        }
        SAVE => {
            let width = 171 + badge_width(shortcut).saturating_sub(50);
            (505 - width, 292, width, 42)
        }
        MKV => (371, 18, 62, 36),
        MP4 => (443, 18, 62, 36),
        _ => (0, 0, 0, 0),
    }
}
#[must_use]
pub fn hit(x: u32, y: u32, shortcut: ReplayShortcutLabel) -> u8 {
    (1..=MP4)
        .find(|&code| {
            let (left, top, w, h) = bounds(code, shortcut);
            x >= left && x < left + w && y >= top && y < top + h
        })
        .unwrap_or(0)
}
#[must_use]
pub fn key(mut m: ReplayMenuTelemetry) -> ReplayMenuTelemetry {
    m.revision = 0;
    m.cursor_x = 0;
    m.cursor_y = 0;
    m.click_revision = 0;
    m.visible = true;
    m
}
/// Byte ranges for a complete row upload. Compare against the destination
/// slot's contents, since other frames can still be reading newer slots.
#[must_use]
pub fn upload_ranges(
    previous: Option<ReplayMenuTelemetry>,
    next: ReplayMenuTelemetry,
) -> [std::ops::Range<usize>; 2] {
    if let Some(mut old) = previous {
        let before = old.hover_target;
        old.hover_target = next.hover_target;
        if old == next {
            let rows = |code| {
                let (_, y, _, h) = raster_rect(bounds(code, next.save_shortcut));
                let stride = RASTER_WIDTH as usize * 4;
                y as usize * stride..(y + h) as usize * stride
            };
            let first = rows(before);
            let second = rows(next.hover_target);
            return if first == second {
                [first, 0..0]
            } else {
                [first, second]
            };
        }
    }
    [0..BYTES, 0..0]
}

const DATA: &[u8] = include_bytes!("menu.rgba");
const MASK: usize = 2 + 32 * 38;
const FACE: usize = 95 * MASK;
const RADIUS: usize = 12;
const SPANS: usize = 3 * FACE + RADIUS * RADIUS * 2;
type Color = [u8; 3];
const WHITE: Color = [238; 3];
const MUTED: Color = [167; 3];
struct Canvas<'a>(&'a mut [u8]);
fn mask(face: usize, byte: u8) -> &'static [u8] {
    let code = byte.clamp(32, 126);
    let at = face * FACE + usize::from(code - 32) * MASK;
    &DATA[at..at + MASK]
}
fn length(face: usize, text: &[u8]) -> usize {
    text.iter().map(|&b| usize::from(mask(face, b)[0])).sum()
}
fn badge_width(shortcut: ReplayShortcutLabel) -> u32 {
    let label = shortcut.as_bytes();
    let logical: usize = label.iter().map(|&b| usize::from(mask(2, b)[1])).sum();
    let actual = (length(2, label) * 100).div_ceil(usize::from(MAX_SCALE));
    // Reserve room for the duration even for malformed telemetry.
    u32::try_from(logical.max(actual.saturating_sub(1)).min(212)).unwrap_or(212) + 12
}

impl Canvas<'_> {
    fn text(&mut self, x: u32, y: u32, face: usize, text: &[u8], color: Color) {
        self.raster_text(pixel(x) as usize, pixel(y) as usize, face, text, color);
    }
    fn raster_text(&mut self, mut x: usize, y: usize, face: usize, text: &[u8], color: Color) {
        for &b in text {
            let glyph = mask(face, b);
            for (j, &alpha) in glyph[2..].iter().enumerate() {
                if alpha == 0 {
                    continue;
                }
                let index = ((y - 19 + j / 32) * RASTER_WIDTH as usize + x - 2 + j % 32) * 4;
                let a = u16::from(alpha);
                for (p, fg) in self.0[index..index + 3].iter_mut().zip(color) {
                    *p = u8::try_from((u16::from(fg) * a + u16::from(*p) * (255 - a)) / 255)
                        .unwrap_or_default();
                }
            }
            x += usize::from(glyph[0]);
        }
    }
    fn draw_text_centered(&mut self, rect: Rect, face: usize, text: &[u8], color: Color) {
        let (x, y, w, h) = raster_rect(rect);
        self.raster_text(
            x as usize + (w as usize).saturating_sub(length(face, text)) / 2,
            (y + h / 2) as usize,
            face,
            text,
            color,
        );
    }
    fn draw_shortcut(&mut self, cap: Rect, label: &[u8], color: Color) {
        let available = (pixel(cap.2) - 8) as usize;
        if length(2, label) <= available {
            self.draw_text_centered(cap, 2, label, color);
        } else {
            // Keep the final key visible even for an oversized incoming label.
            let mut start = 0;
            while length(2, &label[start..]) + length(2, b"...") > available {
                start += 1;
            }
            self.text(cap.0 + 3, 313, 2, b"...", MUTED);
            self.raster_text(
                pixel(cap.0 + cap.2 - 3) as usize - length(2, &label[start..]),
                pixel(313) as usize,
                2,
                &label[start..],
                color,
            );
        }
    }
    fn draw_outline(&mut self, rect: Rect, fill: Color, edge: Color) {
        let (x, y, width, height) = raster_rect(rect);
        for row in 0..height {
            let d = row.min(height - 1 - row) as usize;
            let start = ((y + row) * RASTER_WIDTH + x) as usize * 4;
            let count = width as usize;
            for (col, pixel) in self.0[start..start + count * 4]
                .chunks_exact_mut(4)
                .enumerate()
            {
                let side = col.min(count - 1 - col);
                if d < RADIUS && side < RADIUS {
                    let at = 3 * FACE + (d * RADIUS + side) * 2;
                    let border = u16::from(DATA[at]);
                    let inside = u16::from(DATA[at + 1]);
                    for ((channel, line), body) in pixel[..3].iter_mut().zip(edge).zip(fill) {
                        let value = u16::from(*channel) * (255 - border - inside)
                            + u16::from(line) * border
                            + u16::from(body) * inside;
                        *channel = u8::try_from(value / 255).unwrap_or_default();
                    }
                } else {
                    pixel[..3].copy_from_slice(if d == 0 || side == 0 { &edge } else { &fill });
                }
            }
        }
    }
    fn button(&mut self, m: ReplayMenuTelemetry, code: u8, text: &[u8], selected: bool) {
        let hovered = m.hover_target == code;
        let pressed = hovered && m.pressed_target == code && m.pointer_pressed;
        let (fill, edge, color) = match (selected, hovered, pressed) {
            (_, _, true) => ([65, 31, 35], [173, 72, 82], WHITE),
            (true, _, _) => ([42, 21, 24], [116, 51, 61], [255; 3]),
            (_, true, _) => ([36; 3], [66; 3], WHITE),
            _ => ([23; 3], [51; 3], [221; 3]),
        };
        let rect = bounds(code, m.save_shortcut);
        self.draw_outline(rect, fill, edge);
        self.draw_text_centered(rect, 0, text, color);
    }
    fn save(&mut self, m: ReplayMenuTelemetry) {
        let text = DURATIONS[usize::from(m.selected_duration_index.min(7))];
        self.text(88, 313, 0, text.as_bytes(), WHITE);
        let (fill, edge, color) = if !m.save_enabled {
            ([65, 31, 35], [91, 41, 46], [133; 3])
        } else if m.hover_target == SAVE && m.pressed_target == SAVE {
            ([101, 39, 46], [169, 67, 78], WHITE)
        } else if m.hover_target == SAVE {
            ([141, 52, 62], [209, 90, 101], WHITE)
        } else {
            ([122, 48, 56], [173, 72, 82], [255, 241, 242])
        };
        let rect = bounds(SAVE, m.save_shortcut);
        self.draw_outline(rect, fill, edge);
        let label = m.save_shortcut.as_bytes();
        if label.is_empty() {
            self.draw_text_centered(rect, 0, b"+   Save replay", color);
        } else {
            self.text(rect.0 + 11, 313, 1, b"+", color);
            self.text(rect.0 + 31, 313, 0, b"Save replay", color);
            let width = badge_width(m.save_shortcut);
            let cap = (493 - width, 302, width, 22);
            self.draw_outline(cap, [102, 41, 49], [140, 72, 78]);
            self.draw_shortcut(cap, label, color);
        }
    }
    fn facts(&mut self, m: ReplayMenuTelemetry) {
        self.text(
            23,
            119,
            1,
            if m.frame_rate == REPLAY_MENU_VARIABLE_FPS {
                b"Variable"
            } else if m.frame_rate == 60 {
                b"60 FPS"
            } else {
                b"-- FPS"
            },
            WHITE,
        );
        self.text(
            196,
            119,
            1,
            match m.quality {
                0 => b"Efficient",
                1 => b"Balanced",
                _ => b"High",
            },
            WHITE,
        );
        let mut time = [0; 12];
        let value: &[u8] = match m.status {
            ReplayMenuStatus::Unavailable => b"Unavailable",
            ReplayMenuStatus::Inactive => b"Off",
            ReplayMenuStatus::Saving => b"Saving",
            ReplayMenuStatus::Failed => b"Error",
            ReplayMenuStatus::Buffering => available(m.available_seconds, &mut time),
        };
        self.text(369, 119, 1, value, WHITE);
    }
}

fn available(seconds: u16, buf: &mut [u8; 12]) -> &[u8] {
    use std::io::Write;
    let mut dst = &mut buf[..];
    if seconds >= 60 && seconds.is_multiple_of(60) {
        let _ = write!(dst, "{} min", seconds / 60);
    } else {
        let _ = write!(dst, "{seconds} sec");
    }
    let len = 12 - dst.len();
    &buf[..len]
}
/// Paint a single state. The embedded spans come from generate-replay-menu.py.
pub fn paint(pixels: &mut [u8], m: ReplayMenuTelemetry) {
    if pixels.len() != BYTES {
        return;
    }
    let mut start = 0;
    for run in DATA[SPANS..].chunks_exact(6) {
        let count = usize::from(u16::from_le_bytes([run[0], run[1]]));
        let end = start + count * 4;
        for pixel in pixels[start..end].chunks_exact_mut(4) {
            pixel.copy_from_slice(&run[2..]);
        }
        start = end;
    }
    debug_assert_eq!(start, BYTES);
    let mut c = Canvas(pixels);
    c.button(m, MKV, b"MKV", m.output_format == 0);
    c.button(m, MP4, b"MP4", m.output_format == 1);
    c.facts(m);
    for (i, duration) in DURATIONS.iter().enumerate() {
        c.button(
            m,
            u8::try_from(i + 1).unwrap_or_default(),
            duration.as_bytes(),
            i == usize::from(m.selected_duration_index),
        );
    }
    c.save(m);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ReplayShortcutLabel;
    fn sample() -> ReplayMenuTelemetry {
        ReplayMenuTelemetry {
            revision: 2,
            visible: true,
            pointer_pressed: false,
            cursor_x: 5000,
            cursor_y: 5000,
            hover_target: 0,
            pressed_target: 0,
            selected_duration_index: 1,
            status: ReplayMenuStatus::Buffering,
            available_seconds: 900,
            click_revision: 0,
            frame_rate: 60,
            quality: 1,
            output_format: 1,
            save_enabled: true,
            overlay_shortcut: ReplayShortcutLabel::EMPTY,
            save_shortcut: ReplayShortcutLabel::from_shortcut("F8"),
        }
    }
    #[test]
    fn hover_uploads_match_full_paints_across_all_controls() {
        let mut m = key(sample());
        let mut slot = vec![0; BYTES];
        let mut scratch = vec![0; BYTES];
        paint(&mut slot, m);
        for code in [MKV, MP4, 1, 5, 2, 6, 3, 7, 4, 8, SAVE, 0] {
            let old = m;
            m.hover_target = code;
            paint(&mut scratch, m);
            let ranges = upload_ranges(Some(old), m);
            assert!(ranges.iter().map(std::ops::Range::len).sum::<usize>() < BYTES / 4);
            for range in ranges {
                slot[range.clone()].copy_from_slice(&scratch[range]);
            }
            assert_eq!(slot.iter().zip(&scratch).position(|(a, b)| a != b), None);
        }
        let old = m;
        m.available_seconds -= 1;
        assert_eq!(upload_ranges(Some(old), m)[0], 0..BYTES);
        assert_eq!(upload_ranges(None, m)[0], 0..BYTES);
    }

    #[test]
    fn cursor_motion_reuses_pixels_and_selection_invalidates_them() {
        let mut m = sample();
        let start = key(m);
        m.cursor_x = 888;
        m.cursor_y = 999;
        m.revision += 2;
        assert_eq!(key(m), start);
        m.output_format = 0;
        assert_ne!(key(m), start);
        m.output_format = 1;
        m.hover_target = MKV;
        assert_ne!(key(m), start);
    }
    #[test]
    fn extended_button_and_pointer_share_the_backdrop_and_hit_area() {
        for (origin, width, viewport, cursor) in [
            (538, 844, 1920, 14),
            (35, 570, 640, 9),
            (1298, 844, 3440, 14),
        ] {
            let axis = |v| pointer_axis(v, origin, width, viewport, cursor);
            assert_eq!(axis(0), 0);
            assert_eq!(axis(2500), origin);
            assert_eq!(axis(7500), origin + width);
            assert_eq!(axis(10000), viewport - cursor);
            assert!((1..=10000).all(|v| axis(v) >= axis(v - 1)));
        }
        let mut m = sample();
        let mut pixels = vec![0; BYTES];
        for chord in [
            "Ctrl+Alt+G",
            "Ctrl+Shift+Alt+Super+Space",
            "WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW",
        ] {
            m.save_shortcut = ReplayShortcutLabel::from_shortcut(chord);
            let (left, _, width, _) = bounds(SAVE, m.save_shortcut);
            assert!((160..334).contains(&left));
            assert_eq!(left + width, 505);
            assert_eq!(hit(left + 2, 313, m.save_shortcut), SAVE);
            assert_eq!(hit(left - 1, 313, m.save_shortcut), 0);
            paint(&mut pixels, m);
        }
    }
    #[test]
    fn boundary_shortcuts_stay_inside_the_save_button() {
        let mut pixels = vec![0; BYTES];
        let mut m = sample();
        for shortcut in ["Ctrl+S", "Ctrl+Z", "Alt+Z"] {
            m.save_shortcut = ReplayShortcutLabel::from_shortcut(shortcut);
            paint(&mut pixels, m);
            let at = ((pixel(313) * RASTER_WIDTH + pixel(491)) * 4) as usize;
            assert_eq!(&pixels[at..at + 4], &[102, 41, 49, 255]);
        }
    }

    #[test]
    fn raster_matches_maximum_viewport_and_preserves_button_edges() {
        assert_eq!((RASTER_WIDTH, RASTER_HEIGHT), (844, 556));
        let mut pixels = vec![0; BYTES];
        paint(&mut pixels, sample());
        let color = |x: u32| {
            let at = ((pixel(36) * RASTER_WIDTH + x) * 4) as usize;
            &pixels[at..at + 4]
        };
        assert_eq!(color(pixel(433) - 1), [51, 51, 51, 255]);
        for x in pixel(433)..pixel(443) {
            assert_eq!(color(x), [20, 20, 20, 255]);
        }
        assert_eq!(color(pixel(443)), [116, 51, 61, 255]);
    }
    #[test]
    fn separate_format_buttons_and_render_states() {
        let mut pixels = vec![0; BYTES];
        let mut m = sample();
        for (name, fmt, hover) in [
            ("MKV", 0, 0),
            ("MP4", 1, 0),
            ("MKV-hover", 0, MP4),
            ("MP4-hover", 1, MKV),
            ("disabled", 1, 0),
        ] {
            m.output_format = fmt;
            m.hover_target = hover;
            if name == "disabled" {
                m.save_enabled = false;
                m.status = ReplayMenuStatus::Unavailable;
                m.available_seconds = 0;
                m.save_shortcut = ReplayShortcutLabel::EMPTY;
            }
            paint(&mut pixels, m);
            for x in 433..443 {
                assert_eq!(hit(x, 36, m.save_shortcut), 0);
                let i = ((pixel(36) * RASTER_WIDTH + pixel(x)) * 4) as usize;
                assert_eq!(&pixels[i..i + 4], &[20, 20, 20, 255]);
            }
            if let Some(dir) = std::env::var_os("REDUNAR_MENU_RGBA_DIR") {
                std::fs::write(
                    std::path::PathBuf::from(dir).join(format!("{name}.rgba")),
                    &pixels,
                )
                .unwrap();
            }
        }
    }
}
