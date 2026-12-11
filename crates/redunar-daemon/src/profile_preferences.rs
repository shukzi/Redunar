use crate::{MicrophoneMode, ReplayPreferences, ReplayPreferencesError, ReplayShortcutBinding};
use redunar_core::{Inheritable, PerGameProfile, ReplayDuration};

pub(crate) const SAVE_DURATIONS: [ReplayDuration; 8] = [
    ReplayDuration::Seconds15,
    ReplayDuration::Seconds30,
    ReplayDuration::Seconds60,
    ReplayDuration::Seconds120,
    ReplayDuration::Seconds180,
    ReplayDuration::Seconds300,
    ReplayDuration::Seconds600,
    ReplayDuration::Seconds900,
];

pub(crate) fn resolve(
    profile: &PerGameProfile,
    mut global: ReplayPreferences,
) -> Result<ReplayPreferences, ReplayPreferencesError> {
    global.initial_save_duration = profile
        .replay_initial_duration
        .resolve(global.initial_save_duration);
    if let Inheritable::Custom(enabled) = profile.microphone_enabled {
        global.microphone = if enabled {
            match global.microphone {
                MicrophoneMode::Off => MicrophoneMode::DefaultInput,
                mode => mode,
            }
        } else {
            MicrophoneMode::Off
        };
    }
    global.microphone_gain_db = profile
        .microphone_gain_db
        .resolve(global.microphone_gain_db);
    if !(-12..=24).contains(&global.microphone_gain_db) {
        return Err(ReplayPreferencesError::new(
            "Microphone recording level must be between -12 and 24 dB",
        ));
    }
    for (duration, value) in SAVE_DURATIONS.into_iter().zip(profile.save_shortcuts) {
        if let Inheritable::Custom(shortcut) = value {
            global
                .save_shortcuts
                .retain(|binding| binding.duration != duration);
            if !shortcut.as_str().is_empty() {
                global.save_shortcuts.push(ReplayShortcutBinding {
                    duration,
                    shortcut: shortcut.as_str().to_owned(),
                });
            }
        }
    }
    crate::replay_preferences::validate_hotkeys(&global.overlay_shortcut, &global.save_shortcuts)?;
    Ok(global)
}

#[cfg(test)]
mod tests {
    use super::*;
    use redunar_core::ProfileShortcut;

    #[test]
    fn save_overrides_replace_only_the_selected_action_and_can_clear_it() {
        let global = ReplayPreferences {
            save_shortcuts: vec![
                ReplayShortcutBinding {
                    shortcut: "Ctrl+A".into(),
                    duration: ReplayDuration::Seconds30,
                },
                ReplayShortcutBinding {
                    shortcut: "Ctrl+B".into(),
                    duration: ReplayDuration::Seconds60,
                },
            ],
            ..Default::default()
        };
        let mut profile = PerGameProfile::default();
        profile.save_shortcuts[1] = Inheritable::Custom(ProfileShortcut::new("Ctrl+C").unwrap());
        let effective = resolve(&profile, global.clone()).unwrap();
        assert_eq!(effective.overlay_shortcut, global.overlay_shortcut);
        assert!(
            effective
                .save_shortcuts
                .iter()
                .any(|b| b.shortcut == "Ctrl+B")
        );
        assert!(
            effective
                .save_shortcuts
                .iter()
                .any(|b| b.shortcut == "Ctrl+C")
        );
        assert!(
            !effective
                .save_shortcuts
                .iter()
                .any(|b| b.shortcut == "Ctrl+A")
        );
        profile.save_shortcuts[1] = Inheritable::Custom(ProfileShortcut::new("").unwrap());
        let effective = resolve(&profile, global.clone()).unwrap();
        assert_eq!(effective.save_shortcuts.len(), 1);
        assert_eq!(global.save_shortcuts.len(), 2);
    }

    #[test]
    fn untouched_shortcuts_follow_global_changes_including_cleared_bindings() {
        let profile = PerGameProfile::default();
        let mut global = ReplayPreferences {
            save_shortcuts: vec![ReplayShortcutBinding {
                shortcut: "Ctrl+A".into(),
                duration: ReplayDuration::Seconds30,
            }],
            ..Default::default()
        };
        assert_eq!(
            resolve(&profile, global.clone()).unwrap().save_shortcuts,
            global.save_shortcuts
        );
        global.save_shortcuts[0].shortcut = "Ctrl+B".into();
        assert_eq!(
            resolve(&profile, global.clone()).unwrap().save_shortcuts,
            global.save_shortcuts
        );
        global.save_shortcuts.clear();
        global.overlay_shortcut.clear();
        let effective = resolve(&profile, global).unwrap();
        assert!(effective.save_shortcuts.is_empty());
        assert!(effective.overlay_shortcut.is_empty());
    }

    #[test]
    fn inherited_and_custom_collisions_are_rejected() {
        let global = ReplayPreferences::default();
        let mut profile = PerGameProfile::default();
        profile.save_shortcuts[0] =
            Inheritable::Custom(ProfileShortcut::new(&global.overlay_shortcut).unwrap());
        assert!(resolve(&profile, global.clone()).is_err());
        profile.save_shortcuts[0] = Inheritable::Custom(ProfileShortcut::new("Ctrl+J").unwrap());
        profile.save_shortcuts[1] = profile.save_shortcuts[0];
        assert!(resolve(&profile, global).is_err());
    }

    #[test]
    fn recording_choices_do_not_mutate_global_preferences() {
        let global = ReplayPreferences::default();
        let profile = PerGameProfile {
            microphone_enabled: Inheritable::Custom(false),
            microphone_gain_db: Inheritable::Custom(6),
            replay_initial_duration: Inheritable::Custom(ReplayDuration::Seconds120),
            ..Default::default()
        };
        let effective = resolve(&profile, global.clone()).unwrap();
        assert_eq!(effective.microphone, MicrophoneMode::Off);
        assert_eq!(effective.microphone_gain_db, 6);
        assert_eq!(effective.initial_save_duration, ReplayDuration::Seconds120);
        assert_eq!(global, ReplayPreferences::default());
    }
}
