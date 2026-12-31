//! A fixed-size save confirmation, independent of metric layout and visibility.
use super::{OverlayCorner, OverlayPlacement, OverlayPlan, push_ui_text, push_ui_text_scaled};

/// Keep the fallback neutral on both attachment types. The common UNORM
/// color path expects squared channels. sRGB attachments expect linear values.
pub(super) fn gray(byte: u8, srgb: bool) -> [f32; 4] {
    let s = f32::from(byte) / 255.;
    let channel = if !srgb {
        s * s
    } else if s <= 0.04045 {
        s / 12.92
    } else {
        ((s + 0.055) / 1.055).powf(2.4)
    };
    [channel, channel, channel, 1.]
}

pub(super) fn plan(warning: bool, receipt: redunar_capture::notice::Receipt) -> OverlayPlan {
    let mut plan = OverlayPlan::hidden();
    plan.width = if warning {
        340
    } else {
        u32::try_from(redunar_capture::notice::WIDTH).unwrap()
    };
    plan.height = 88;
    plan.corner = OverlayCorner::BottomLeft;
    plan.opacity_percent = 100;
    plan.scale_percent = 100;
    plan.placement = OverlayPlacement::SavedNotice;
    plan.animation_progress = u16::MAX;

    // Ten-pixel corners built once from bounded horizontal spans; no texture,
    // allocation, or new graphics pipeline on the game's presentation path.
    let right = i32::try_from(plan.width).unwrap() - 1;
    for y in 0_i32..10 {
        let dy = 9 - y;
        let mut inset = 0;
        while (10 - inset) * (10 - inset) + dy * dy > 100 {
            inset += 1;
        }
        let width = u32::try_from(right + 1 - inset * 2).unwrap_or(0);
        for row in [y, 87 - y] {
            plan.logo_base.push(inset, row, width, 1);
            if y == 0 {
                plan.dividers.push(inset, row, width, 1);
            } else {
                plan.dividers.push(inset, row, 1, 1);
                plan.dividers.push(right - inset, row, 1, 1);
            }
        }
    }
    plan.logo_base.push(0, 10, plan.width, 68);
    plan.dividers.push(0, 10, 1, 68);
    plan.dividers.push(right, 10, 1, 68);
    if warning {
        plan.placement = OverlayPlacement::StorageWarning;
        push_ui_text_scaled(&mut plan.text_glyphs, b"Storage full", 24, 17, 2);
        push_ui_text(
            &mut plan.muted_glyphs,
            b"Free space to resume saving",
            24,
            54,
        );
        return plan;
    }
    // The fallback requires no descriptor allocation or host-visible GPU memory.
    push_ui_text_scaled(&mut plan.text_glyphs, b"Replay saved", 24, 18, 2);
    let mut line = super::FixedText::<40>::default();
    // The fallback font contains only the menu's ASCII subset.
    receipt.label(|ch| match ch {
        '·' => line.push(b'-'),
        '<' => line.push_bytes(b"under "),
        _ => line.push(u8::try_from(ch).unwrap_or(b' ')),
    });
    push_ui_text(&mut plan.muted_glyphs, line.as_bytes(), 24, 53);
    plan
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ffi::VkExtent2d;
    use crate::overlay::{effective_scale_percent, overlay_origin};

    #[test]
    fn live_visibility_preserves_the_save_notice_and_metric_configuration() {
        use crate::overlay::{OverlayConfig, OverlayPreset, RendererState};
        let mut state = RendererState {
            metrics_visible: true,
            ..Default::default()
        };
        let mut telemetry = redunar_capture::OverlayHardwareTelemetry {
            details: redunar_core::overlay_metrics::HardwareDetails::default(),
            revision: 2,
            corner: 3,
            preset: 1,
            layout: 0,
            palette: 0,
            metrics: 3,
            opacity_percent: 70,
            scale_percent: 125,
            edge_spacing_px: Some(96),
            receipt: redunar_capture::notice::Receipt::default(),
            replay_saved_revision: 1,
            metrics_visible: Some(false),
            branding_visible: true,
            cpu_utilization_tenths: Some(750),
            cpu_temperature_tenths_celsius: None,
            gpu_utilization_tenths: None,
            gpu_temperature_tenths_celsius: None,
        };
        state.update_presentation(Some(telemetry), None, 1_000_000);
        assert!(state.plan.is_empty());
        assert!(!state.saved_notice.is_empty());
        assert_eq!(state.history.snapshot.cpu_percent, Some(75));
        telemetry.metrics_visible = Some(true);
        telemetry.revision = 4;
        state.update_presentation(Some(telemetry), None, 2_000_000);
        assert!(!state.plan.is_empty());
        assert!(!state.saved_notice.is_empty());
        assert_eq!(state.plan.corner, OverlayCorner::BottomRight);
        assert_eq!(state.plan.scale_percent, 125);
        assert_eq!(state.plan.opacity_percent, 70);
        assert_eq!(
            state.config,
            OverlayConfig {
                corner: OverlayCorner::BottomRight,
                preset: OverlayPreset::Detailed,
                layout: crate::overlay::OverlayLayout::default(),
                palette: crate::overlay::OverlayPalette::Redunar,
                branding_visible: true,
                metrics: 3,
                opacity_percent: 70,
                scale_percent: 125,
                edge_spacing: redunar_core::OverlayEdgeSpacing::new(96).unwrap(),
            }
        );
        telemetry.metrics_visible = Some(false);
        state.update_presentation(Some(telemetry), None, 3_000_000);
        state.update_presentation(None, None, 4_000_000_000);
        assert!(state.plan.is_empty());
        assert!(state.saved_notice.is_empty());
        assert!(
            state.history.length > 0,
            "hidden overlay still measures frames"
        );
    }

    #[test]
    fn notice_lifetime_is_independent_of_metrics_and_expires_after_last_save() {
        let mut state = crate::overlay::RendererState {
            metrics_visible: false,
            plan: OverlayPlan::hidden(),
            ..Default::default()
        };
        assert!(!state.update_saved_notice(Some(0), 0));
        assert!(state.saved_notice.is_empty());
        assert!(state.update_saved_notice(Some(1), 10));
        assert!(state.plan.is_empty());
        assert!(!state.saved_notice.is_empty());
        assert!(!state.update_saved_notice(Some(1), 1_000_000_010));
        assert_eq!(state.replay_saved_until_ns, 3_000_000_010);
        assert!(!state.update_saved_notice(Some(2), 2_000_000_010));
        assert_eq!(state.replay_saved_until_ns, 5_000_000_010);
        assert!(!state.update_saved_notice(None, 5_000_000_009));
        assert!(state.update_saved_notice(None, 5_000_000_010));
        assert!(state.saved_notice.is_empty());
        assert!(!state.update_saved_notice(Some(2), 6_000_000_010));
        assert!(state.update_saved_notice(Some(3), 7_000_000_010));
        assert!(state.update_saved_notice(Some(0x8003), 7_000_000_011));
        assert_eq!(state.saved_notice.cursor.length, 0);
        assert!(state.update_saved_notice(Some(0), 7_000_000_012));
        assert!(state.saved_notice.is_empty());
    }

    #[test]
    fn fallback_matches_neutral_palette_and_keeps_warnings_separate() {
        let target = crate::overlay::RenderTarget::default();
        for byte in [20, 48, 167, 238] {
            let color = crate::overlay::color_for_target(target, gray(byte, false));
            assert_eq!(color[0].to_bits(), color[1].to_bits());
            assert_eq!(color[0].to_bits(), color[2].to_bits());
            assert!((color[0] * 255. - f32::from(byte)).abs() < 0.01);
            let linear = gray(byte, true)[0];
            assert!(
                ((1.055 * linear.powf(1. / 2.4) - 0.055) * 255. - f32::from(byte)).abs() < 0.01
            );
        }
        assert_eq!(
            plan(true, redunar_capture::notice::Receipt::default()).placement,
            OverlayPlacement::StorageWarning
        );
    }

    #[test]
    fn pill_is_bounded_and_anchored_bottom_left() {
        let plan = plan(
            false,
            redunar_capture::notice::Receipt::new(Some(30_000_000_000), 48_000_000),
        );
        assert!(!plan.is_empty());
        assert_eq!(plan.corner, OverlayCorner::BottomLeft);
        assert_eq!(plan.logo_base.length, 21);
        let text: Vec<_> = plan
            .muted_glyphs
            .as_slice()
            .iter()
            .map(|glyph| glyph.byte)
            .collect();
        assert_eq!(text, b"30sec-48MB");
        assert!(plan.dividers.length <= 48);
        for extent in [
            VkExtent2d {
                width: 1920,
                height: 1080,
            },
            VkExtent2d {
                width: 640,
                height: 480,
            },
        ] {
            let scale = effective_scale_percent(extent, &plan);
            let (x, y) = overlay_origin(extent, &plan, scale);
            assert_eq!(x, 12);
            assert_eq!(
                y + i32::try_from(plan.height).unwrap(),
                i32::try_from(extent.height).unwrap() - 12
            );
        }
        for batch in [&plan.text_glyphs, &plan.muted_glyphs] {
            for glyph in batch.as_slice() {
                assert!(glyph.x >= 0 && glyph.y >= 0);
                assert!(glyph.x + 9 * i32::from(glyph.scale) <= 340);
                assert!(glyph.y + 12 * i32::from(glyph.scale) <= 88);
            }
        }
    }
}

#[cfg(test)]
#[test]
fn render_saved_pill_reference() {
    use redunar_core::overlay_font;
    use std::fmt::Write as _;
    let Ok(path) = std::env::var("REDUNAR_SAVED_PILL_REFERENCE") else {
        return;
    };
    let plan = plan(
        false,
        redunar_capture::notice::Receipt::new(Some(30_000_000_000), 48_000_000),
    );
    let mut svg = String::from(
        "<svg xmlns='http://www.w3.org/2000/svg' width='448' height='176' viewBox='0 0 224 88'>",
    );
    for (batch, color) in [
        (&plan.logo_base, "#141414"),
        (&plan.dividers, "#303030"),
        (&plan.accent, "#eb2933"),
        (&plan.cursor, "#a1c2b3"),
    ] {
        for rect in batch.as_slice() {
            let r = rect.rect;
            write!(
                svg,
                "<rect x='{}' y='{}' width='{}' height='{}' fill='{color}'/>",
                r.offset.x, r.offset.y, r.extent.width, r.extent.height
            )
            .unwrap();
        }
    }
    for (batch, color) in [
        (&plan.text_glyphs, "#eeeeee"),
        (&plan.muted_glyphs, "#a7a7a7"),
    ] {
        for glyph in batch.as_slice() {
            let raster = overlay_font::ui_coverage_raster(glyph.byte);
            for y in 0..24_u32 {
                for x in 0..18_u32 {
                    let coverage = overlay_font::coverage_pixel(raster, x, y);
                    if coverage == 0 {
                        continue;
                    }
                    let step = f64::from(glyph.scale) / 2.0;
                    write!(svg,"<rect x='{}' y='{}' width='{step}' height='{step}' fill='{color}' opacity='{}'/>",f64::from(glyph.x)+f64::from(x)*step,f64::from(glyph.y)+f64::from(y)*step,f64::from(coverage)/3.0).unwrap();
                }
            }
        }
    }
    svg.push_str("</svg>");
    std::fs::write(path, svg).unwrap();
}
