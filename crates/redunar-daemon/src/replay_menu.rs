use crate::{ReplayOutputFormat, ReplayPhase, ReplayPreferences, ReplayRuntimeStatus};
use redunar_capture::menu;
use redunar_capture::{
    REPLAY_MENU_VARIABLE_FPS, ReplayMenuStatus, ReplayMenuTelemetry, ReplayShortcutLabel,
};
#[cfg(test)]
use redunar_core::ReplaySettings;
use redunar_core::{ReplayDuration, ReplayFrameRate, ReplayQuality};
use std::time::{Duration, Instant};

// Preserve the helper's panel-relative motion gain while allowing another
// half-panel of travel on each side before reaching the viewport edge.
fn normalized(value: i32) -> u16 {
    u16::try_from(i32::midpoint(value.clamp(-5000, 15000), 5000)).unwrap_or_default()
}
const WATCHDOG_TIMEOUT: Duration = Duration::from_secs(2);
const DURATIONS: [ReplayDuration; 8] = [
    ReplayDuration::Seconds15,
    ReplayDuration::Seconds30,
    ReplayDuration::Seconds60,
    ReplayDuration::Seconds120,
    ReplayDuration::Seconds180,
    ReplayDuration::Seconds300,
    ReplayDuration::Seconds600,
    ReplayDuration::Seconds900,
];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Target {
    None,
    Gap,
    Duration(u8),
    Save,
    Format(ReplayOutputFormat),
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum ReplayMenuAction {
    Save(ReplayDuration),
    SetOutputFormat(ReplayOutputFormat),
}

pub(crate) struct ReplayMenuState {
    visible: bool,
    cursor_x: i32,
    cursor_y: i32,
    pressed: bool,
    pressed_target: Target,
    selected: u8,
    click_revision: u16,
    last_input: Option<Instant>,
    published: Option<ReplayMenuTelemetry>,
}

impl Default for ReplayMenuState {
    fn default() -> Self {
        Self {
            visible: false,
            cursor_x: 5_000,
            cursor_y: 5_000,
            pressed: false,
            pressed_target: Target::None,
            selected: 1,
            click_revision: 0,
            last_input: None,
            published: None,
        }
    }
}

impl ReplayMenuState {
    pub(crate) fn toggle(&mut self, now: Instant) -> bool {
        self.published = None;
        self.visible = !self.visible;
        self.pressed = false;
        self.pressed_target = Target::None;
        self.last_input = self.visible.then_some(now);
        self.visible
    }

    pub(crate) fn close(&mut self) {
        self.published = None;
        self.visible = false;
        self.pressed = false;
        self.pressed_target = Target::None;
        self.last_input = None;
    }

    pub(crate) fn move_cursor(&mut self, dx: i32, dy: i32, now: Instant) {
        if self.visible {
            self.cursor_x = (self.cursor_x + dx).clamp(-5000, 15000);
            self.cursor_y = (self.cursor_y + dy).clamp(-5000, 15000);
            self.last_input = Some(now);
        }
    }

    pub(crate) fn button(
        &mut self,
        pressed: bool,
        replay_ready: bool,
        preferences: &ReplayPreferences,
        now: Instant,
    ) -> Option<ReplayMenuAction> {
        if !self.visible {
            return None;
        }
        self.last_input = Some(now);
        self.published = None;
        let target = hit_test(self.cursor_x, self.cursor_y, self.shortcut(preferences));
        if pressed {
            self.pressed = true;
            self.pressed_target = target;
            return None;
        }
        let activated = self.pressed && self.pressed_target == target;
        self.pressed = false;
        self.pressed_target = Target::None;
        if !activated {
            return None;
        }
        match target {
            Target::Duration(index) => self.selected = index,
            Target::Save if replay_ready => {
                self.click_revision = self.click_revision.wrapping_add(1).max(1);
                let duration = DURATIONS.get(usize::from(self.selected)).copied();
                self.close();
                return duration.map(ReplayMenuAction::Save);
            }
            Target::Format(format) => return Some(ReplayMenuAction::SetOutputFormat(format)),
            Target::None if preferences.close_overlay_on_outside_click => self.close(),
            Target::None | Target::Save | Target::Gap => {}
        }
        None
    }

    pub(crate) const fn is_visible(&self) -> bool {
        self.visible
    }

    pub(crate) fn heartbeat(&mut self, now: Instant) {
        if self.visible {
            self.last_input = Some(now);
        }
    }

    pub(crate) fn close_if_stale(&mut self, now: Instant) -> bool {
        if self.visible
            && self
                .last_input
                .is_some_and(|last| now.saturating_duration_since(last) > WATCHDOG_TIMEOUT)
        {
            self.close();
            return true;
        }
        false
    }

    fn shortcut(&self, preferences: &ReplayPreferences) -> ReplayShortcutLabel {
        let selected_duration = DURATIONS
            .get(usize::from(self.selected))
            .copied()
            .unwrap_or(ReplayDuration::Seconds30);
        preferences
            .save_shortcuts
            .iter()
            .find(|binding| binding.duration == selected_duration)
            .map_or(ReplayShortcutLabel::EMPTY, |binding| {
                ReplayShortcutLabel::from_shortcut(&binding.shortcut)
            })
    }
    // The heartbeat refreshes recording details. Motion must not compete
    // with the recorder or audio worker for their runtime locks.
    pub(crate) fn motion_telemetry(&mut self, revision: u64) -> Option<ReplayMenuTelemetry> {
        let snapshot = self.published.as_mut()?;
        snapshot.revision = revision;
        snapshot.cursor_x = normalized(self.cursor_x);
        snapshot.cursor_y = normalized(self.cursor_y);
        snapshot.hover_target = target_code(hit_test(
            self.cursor_x,
            self.cursor_y,
            snapshot.save_shortcut,
        ));
        Some(*snapshot)
    }

    pub(crate) fn telemetry(
        &mut self,
        revision: u64,
        runtime: ReplayRuntimeStatus,
        format: ReplayOutputFormat,
        preferences: &ReplayPreferences,
    ) -> ReplayMenuTelemetry {
        let save_shortcut = self.shortcut(preferences);
        let snapshot = ReplayMenuTelemetry {
            revision,
            visible: self.visible,
            pointer_pressed: self.pressed,
            cursor_x: normalized(self.cursor_x),
            cursor_y: normalized(self.cursor_y),
            hover_target: target_code(hit_test(self.cursor_x, self.cursor_y, save_shortcut)),
            pressed_target: target_code(self.pressed_target),
            selected_duration_index: self.selected,
            status: status(runtime.phase),
            available_seconds: u16::try_from(runtime.buffered_duration_ns / 1_000_000_000)
                .unwrap_or(u16::MAX)
                .min(900),
            click_revision: self.click_revision,
            frame_rate: frame_rate(runtime.settings.frame_rate),
            quality: quality(runtime.settings.quality),
            output_format: u8::from(format == ReplayOutputFormat::Mp4),
            save_enabled: runtime.phase == ReplayPhase::Buffering
                && runtime.last_failure != Some(crate::ReplayFailure::StorageFull)
                && runtime.buffered_duration_ns >= 1_000_000_000,
            overlay_shortcut: ReplayShortcutLabel::from_shortcut(&preferences.overlay_shortcut),
            save_shortcut,
        };
        self.published = self.visible.then_some(snapshot);
        snapshot
    }

    pub(crate) fn set_initial_duration(&mut self, duration: ReplayDuration) {
        self.published = None;
        if let Some(index) = DURATIONS
            .iter()
            .position(|candidate| *candidate == duration)
        {
            self.selected = u8::try_from(index).unwrap_or(1);
        }
    }
}

fn hit_test(x: i32, y: i32, shortcut: ReplayShortcutLabel) -> Target {
    let (x, y) = menu::pointer(normalized(x), normalized(y));
    let (Ok(x), Ok(y)) = (u32::try_from(x), u32::try_from(y)) else {
        return Target::None;
    };
    match menu::hit(x, y, shortcut) {
        code @ 1..=8 => Target::Duration(code - 1),
        menu::SAVE => Target::Save,
        menu::MKV => Target::Format(ReplayOutputFormat::Matroska),
        menu::MP4 => Target::Format(ReplayOutputFormat::Mp4),
        _ if x < menu::WIDTH && y < menu::HEIGHT => Target::Gap,
        _ => Target::None,
    }
}

const fn target_code(target: Target) -> u8 {
    match target {
        Target::None | Target::Gap => 0,
        Target::Duration(index) => index + 1,
        Target::Save => 9,
        Target::Format(ReplayOutputFormat::Matroska) => 10,
        Target::Format(ReplayOutputFormat::Mp4) => 11,
    }
}

const fn status(phase: ReplayPhase) -> ReplayMenuStatus {
    match phase {
        ReplayPhase::Unavailable => ReplayMenuStatus::Unavailable,
        ReplayPhase::Inactive => ReplayMenuStatus::Inactive,
        ReplayPhase::Buffering => ReplayMenuStatus::Buffering,
        ReplayPhase::Saving => ReplayMenuStatus::Saving,
        ReplayPhase::Failed => ReplayMenuStatus::Failed,
    }
}

const fn frame_rate(value: ReplayFrameRate) -> u8 {
    match value {
        ReplayFrameRate::Fps60 => 60,
        ReplayFrameRate::Variable => REPLAY_MENU_VARIABLE_FPS,
    }
}

const fn quality(value: ReplayQuality) -> u8 {
    match value {
        ReplayQuality::Efficient => 0,
        ReplayQuality::Balanced => 1,
        ReplayQuality::High => 2,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn release_activates_only_the_original_bounded_target_once() {
        let now = Instant::now();
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        state.move_cursor(3_000, 4_000, now);
        assert_eq!(
            state.button(true, true, &ReplayPreferences::default(), now),
            None
        );
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            Some(ReplayMenuAction::Save(ReplayDuration::Seconds30))
        );
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            None
        );
    }

    #[test]
    fn extended_save_button_matches_the_selected_shortcut() {
        let now = Instant::now();
        let preferences = ReplayPreferences {
            save_shortcuts: vec![crate::ReplayShortcutBinding {
                shortcut: "Ctrl+Alt+G".into(),
                duration: ReplayDuration::Seconds30,
            }],
            ..ReplayPreferences::default()
        };
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        state.move_cursor(1000, 4000, now);
        assert_eq!(
            hit_test(6000, 9000, ReplayShortcutLabel::EMPTY),
            Target::Gap
        );
        assert_eq!(
            state
                .telemetry(
                    2,
                    ReplayRuntimeStatus::unavailable(ReplaySettings::default()),
                    ReplayOutputFormat::Mp4,
                    &preferences
                )
                .hover_target,
            menu::SAVE
        );
        assert_eq!(state.button(true, true, &preferences, now), None);
        assert_eq!(
            state.button(false, true, &preferences, now),
            Some(ReplayMenuAction::Save(ReplayDuration::Seconds30))
        );
    }

    #[test]
    fn clicking_outside_closes_the_menu() {
        let now = Instant::now();
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        state.move_cursor(5_100, 5_100, now);
        assert_eq!(
            state.button(true, true, &ReplayPreferences::default(), now),
            None
        );
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            None
        );
        assert!(!state.is_visible());
    }

    #[test]
    fn duration_hit_test_changes_selection_without_saving() {
        let now = Instant::now();
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        state.move_cursor(-3_450, 0, now);
        state.button(true, true, &ReplayPreferences::default(), now);
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            None
        );
        assert_eq!(state.selected, 0);
    }

    #[test]
    fn every_duration_cell_selects_the_expected_bounded_option() {
        let now = Instant::now();
        let left = 440;
        let right = 9_539;
        let top = 4_800;
        let bottom = 7_500;
        let column_width = (right - left) / 4;
        let row_height = (bottom - top) / 2;

        for index in 0..DURATIONS.len() {
            let column = i32::try_from(index % 4).unwrap_or(0);
            let row = i32::try_from(index / 4).unwrap_or(0);
            let mut state = ReplayMenuState::default();
            state.toggle(now);
            state.cursor_x = left + column * column_width + column_width / 2;
            state.cursor_y = top + row * row_height + row_height / 2;
            assert_eq!(
                state.button(true, true, &ReplayPreferences::default(), now),
                None
            );
            assert_eq!(
                state.button(false, true, &ReplayPreferences::default(), now),
                None
            );
            assert_eq!(state.selected, u8::try_from(index).unwrap_or(0));
            assert!(state.is_visible());
        }
    }

    #[test]
    fn save_target_requires_ready_runtime_and_closes_after_one_activation() {
        let now = Instant::now();
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        state.cursor_x = 8_000;
        state.cursor_y = 9_000;

        assert_eq!(
            state.button(true, false, &ReplayPreferences::default(), now),
            None
        );
        assert_eq!(
            state.button(false, false, &ReplayPreferences::default(), now),
            None
        );
        assert!(state.is_visible());

        assert_eq!(
            state.button(true, true, &ReplayPreferences::default(), now),
            None
        );
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            Some(ReplayMenuAction::Save(ReplayDuration::Seconds30))
        );
        assert!(!state.is_visible());
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            None
        );
    }

    #[test]
    fn format_targets_return_the_selected_container_without_closing() {
        let now = Instant::now();
        for (x, expected) in [
            (7_600, ReplayOutputFormat::Matroska),
            (9_000, ReplayOutputFormat::Mp4),
        ] {
            let mut state = ReplayMenuState::default();
            state.toggle(now);
            state.cursor_x = x;
            state.cursor_y = 1_000;
            assert_eq!(
                state.button(true, true, &ReplayPreferences::default(), now),
                None
            );
            assert_eq!(
                state.button(false, true, &ReplayPreferences::default(), now),
                Some(ReplayMenuAction::SetOutputFormat(expected))
            );
            assert!(state.is_visible());
        }
    }

    #[test]
    fn format_and_duration_gaps_neither_save_nor_dismiss() {
        let now = Instant::now();
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        for (x, y) in [(8300, 1000), (2670, 5500), (2000, 6150), (5000, 3000)] {
            state.cursor_x = x;
            state.cursor_y = y;
            assert_eq!(hit_test(x, y, ReplayShortcutLabel::EMPTY), Target::Gap);
            state.button(true, true, &ReplayPreferences::default(), now);
            assert_eq!(
                state.button(false, true, &ReplayPreferences::default(), now),
                None
            );
            assert!(state.is_visible());
            assert_eq!(state.selected, 1);
        }
        state.cursor_x = 7600;
        state.cursor_y = 1000;
        state.button(true, true, &ReplayPreferences::default(), now);
        state.cursor_x = 9000;
        assert_eq!(
            state.button(false, true, &ReplayPreferences::default(), now),
            None
        );
    }

    #[test]
    fn telemetry_uses_live_menu_and_selected_duration_shortcuts() {
        let preferences = ReplayPreferences {
            overlay_shortcut: "Ctrl+Shift+R".into(),
            save_shortcuts: vec![crate::ReplayShortcutBinding {
                shortcut: "Ctrl+F9".into(),
                duration: ReplayDuration::Seconds60,
            }],
            initial_save_duration: ReplayDuration::Seconds60,
            ..ReplayPreferences::default()
        };
        let mut state = ReplayMenuState::default();
        state.set_initial_duration(preferences.initial_save_duration);
        let telemetry = state.telemetry(
            2,
            ReplayRuntimeStatus::unavailable(ReplaySettings::default()),
            ReplayOutputFormat::Mp4,
            &preferences,
        );
        assert_eq!(telemetry.selected_duration_index, 2);
        assert_eq!(telemetry.overlay_shortcut.as_bytes(), b"CTRL + SHIFT + R");
        assert_eq!(telemetry.save_shortcut.as_bytes(), b"CTRL + F9");
        assert_eq!(telemetry.output_format, 1);
    }

    #[test]
    fn motion_matches_full_snapshot_and_never_reuses_closed_or_pressed_state() {
        let mut state = ReplayMenuState::default();
        let now = Instant::now();
        let prefs = ReplayPreferences::default();
        let runtime = ReplayRuntimeStatus::unavailable(ReplaySettings::default());
        state.toggle(now);
        assert!(state.motion_telemetry(2).is_none());
        state.telemetry(4, runtime, ReplayOutputFormat::Mp4, &prefs);
        for (dx, dy) in [(3000, -4000), (-3000, 4000), (-4000, 4000), (-4000, 4000)] {
            state.move_cursor(dx, dy, now);
            let motion = state.motion_telemetry(6).unwrap();
            assert_eq!(
                motion,
                state.telemetry(6, runtime, ReplayOutputFormat::Mp4, &prefs)
            );
        }
        state.button(true, false, &prefs, now);
        assert!(state.motion_telemetry(8).is_none());
        state.telemetry(10, runtime, ReplayOutputFormat::Mp4, &prefs);
        state.close();
        assert!(state.motion_telemetry(12).is_none());
    }

    #[test]
    fn watchdog_closes_and_cancels_a_pressed_button() {
        let now = Instant::now();
        let mut state = ReplayMenuState::default();
        state.toggle(now);
        state.button(true, true, &ReplayPreferences::default(), now);
        assert!(state.close_if_stale(now + WATCHDOG_TIMEOUT + Duration::from_millis(1)));
        assert!(!state.visible);
        assert!(!state.pressed);
    }
}
