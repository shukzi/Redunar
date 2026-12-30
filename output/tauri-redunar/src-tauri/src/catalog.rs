use redunar_core::{GameId, GameMatchRule, Inheritable, PerGameProfile};
use serde::Serialize;
use std::collections::HashMap;
use std::os::unix::ffi::OsStrExt;

/// Open the platform's native file chooser for a local executable.
///
/// The picker only chooses a path. The existing catalog command remains the
/// authority that validates the file and records it.
#[tauri::command]
pub fn pick_executable() -> Result<Option<String>, String> {
    #[cfg(target_os = "linux")]
    {
        use gtk::prelude::*;

        let dialog = gtk::FileChooserNative::new(
            Some("Choose a game executable"),
            None::<&gtk::Window>,
            gtk::FileChooserAction::Open,
            Some("Choose"),
            Some("Cancel"),
        );
        dialog.set_select_multiple(false);
        let filter = gtk::FileFilter::new();
        filter.set_name(Some("Executable files"));
        filter.add_pattern("*");
        dialog.add_filter(filter);

        let selected = if dialog.run() == gtk::ResponseType::Accept {
            dialog
                .filename()
                .filter(|path| path.is_file())
                .map(|path| path.to_string_lossy().into_owned())
        } else {
            None
        };
        dialog.destroy();
        Ok(selected)
    }

    #[cfg(not(target_os = "linux"))]
    {
        Err("The native executable picker is currently available on Linux only".into())
    }
}

#[derive(Serialize)]
pub struct CatalogGame {
    id: String,
    name: String,
    executable: String,
    arguments: Vec<String>,
    working_directory: Option<String>,
    steam_app_id: Option<u32>,
    native_steam: bool,
    overrides: HashMap<String, serde_json::Value>,
    revision: String,
    launch_revision: String,
}

#[derive(Serialize)]
pub struct DiscoveredGameDto {
    candidate_id: String,
    name: String,
    install_directory: String,
    launch_executable: Option<String>,
    source: String,
    source_id: Option<u32>,
    importable: bool,
}

fn discovered_candidate_id(game: &redunar_daemon::DiscoveredGame) -> String {
    match &game.source {
        redunar_daemon::GameDiscoverySource::Steam { app_id } => format!("steam:{app_id}"),
        redunar_daemon::GameDiscoverySource::DesktopEntry { path } => {
            let encoded = path
                .as_os_str()
                .as_bytes()
                .iter()
                .map(|byte| format!("{byte:02x}"))
                .collect::<String>();
            format!("desktop:{encoded}")
        }
        redunar_daemon::GameDiscoverySource::RunningProcess { pid } => format!("process:{pid}"),
    }
}

#[derive(Serialize)]
pub struct SteamSetupDto {
    app_id: Option<u32>,
    available: bool,
    configured: bool,
    configuration_state: String,
    status: String,
    launch_options: Option<String>,
}

fn steam_configuration_state(status: &redunar_daemon::SteamLaunchOptionsStatus) -> &'static str {
    match status {
        redunar_daemon::SteamLaunchOptionsStatus::Configured => "configured",
        redunar_daemon::SteamLaunchOptionsStatus::NotConfigured => "not-configured",
        redunar_daemon::SteamLaunchOptionsStatus::Ambiguous(
            redunar_daemon::SteamLaunchOptionsReason::SteamRunning,
        ) => "steam-running",
        redunar_daemon::SteamLaunchOptionsStatus::Ambiguous(_) => "needs-attention",
        redunar_daemon::SteamLaunchOptionsStatus::Unavailable(_) => "unavailable",
    }
}

fn discovered_game_dto(game: &redunar_daemon::DiscoveredGame) -> DiscoveredGameDto {
    let (source, source_id) = match &game.source {
        redunar_daemon::GameDiscoverySource::Steam { app_id } => ("Steam".into(), Some(*app_id)),
        redunar_daemon::GameDiscoverySource::DesktopEntry { .. } => ("Desktop entry".into(), None),
        redunar_daemon::GameDiscoverySource::RunningProcess { pid } => {
            ("Running process".into(), Some(*pid))
        }
    };
    DiscoveredGameDto {
        candidate_id: discovered_candidate_id(game),
        name: game.display_name.clone(),
        install_directory: game.install_directory.to_string_lossy().into_owned(),
        launch_executable: game
            .launch
            .as_ref()
            .map(|launch| launch.executable.to_string_lossy().into_owned()),
        source,
        source_id,
        importable: game.launch.is_some(),
    }
}

#[tauri::command]
pub fn discover_games() -> Result<Vec<DiscoveredGameDto>, String> {
    crate::backend::service()
        .discover_installed_games()
        .map(|games| games.iter().map(discovered_game_dto).collect())
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub fn import_discovered_games(candidate_ids: Vec<String>) -> Result<Vec<CatalogGame>, String> {
    let _guard = crate::steam_setup::access()?;
    crate::backend::ensure_write_access()?;
    if candidate_ids.is_empty() {
        return Err("Select at least one discovered game to import".into());
    }
    let candidates = crate::backend::service()
        .discover_installed_games()
        .map_err(|error| error.to_string())?;
    let selected = select_discovered_games(candidates, candidate_ids)?;
    crate::backend::service()
        .import_discovered_games(selected)
        .map_err(|error| error.to_string())?;
    catalog_games()
}

fn select_discovered_games(
    candidates: Vec<redunar_daemon::DiscoveredGame>,
    candidate_ids: Vec<String>,
) -> Result<Vec<redunar_daemon::DiscoveredGame>, String> {
    let mut by_id = HashMap::new();
    for candidate in candidates {
        if by_id
            .insert(discovered_candidate_id(&candidate), candidate)
            .is_some()
        {
            return Err(
                "Discovery returned duplicate identities. Scan again before importing.".into(),
            );
        }
    }
    candidate_ids
        .into_iter()
        .map(|candidate_id| {
            by_id.remove(&candidate_id).ok_or_else(|| {
                "A reviewed discovery result changed. Scan again before importing.".to_string()
            })
        })
        .collect()
}

fn active_profile_overrides(profile: &PerGameProfile) -> HashMap<String, serde_json::Value> {
    let input = crate::profiles::profile_input(
        profile.resolve(Default::default()).into(),
        Default::default(),
    );
    let values = serde_json::to_value(input).expect("typed profile input");
    let mut overrides = HashMap::new();
    if let Inheritable::Custom(_) = profile.capture_metrics {
        overrides.insert("captureMetrics".into(), values["captureMetrics"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_visible {
        overrides.insert("overlay".into(), values["overlay"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_preset {
        overrides.insert("preset".into(), values["preset"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_layout {
        overrides.insert("layout".into(), values["layout"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_palette {
        overrides.insert("palette".into(), values["palette"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_branding {
        overrides.insert("branding".into(), values["branding"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_metrics {
        overrides.insert("metrics".into(), values["metrics"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_corner {
        overrides.insert("position".into(), values["position"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_edge_spacing {
        overrides.insert("edgeSpacing".into(), values["edgeSpacing"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_opacity {
        overrides.insert("opacity".into(), values["opacity"].clone());
    }
    if let Inheritable::Custom(_) = profile.overlay_scale {
        overrides.insert("scale".into(), values["scale"].clone());
    }
    if let Inheritable::Custom(_) = profile.replay_frame_rate {
        overrides.insert("fps".into(), values["fps"].clone());
    }
    if let Inheritable::Custom(_) = profile.replay_quality {
        overrides.insert("quality".into(), values["quality"].clone());
    }

    if let Inheritable::Custom(value) = profile.replay_initial_duration {
        overrides.insert("initialDuration".into(), value.seconds().into());
    }
    if let Inheritable::Custom(value) = profile.microphone_enabled {
        overrides.insert("microphone".into(), value.into());
    }
    if let Inheritable::Custom(value) = profile.microphone_gain_db {
        overrides.insert("microphoneGain".into(), value.into());
    }
    for (index, seconds) in [15, 30, 60, 120, 180, 300, 600, 900]
        .into_iter()
        .enumerate()
    {
        if let Inheritable::Custom(value) = profile.save_shortcuts[index] {
            overrides.insert(format!("save{seconds}"), value.as_str().into());
        }
    }
    overrides
}

#[tauri::command]
pub fn catalog_games() -> Result<Vec<CatalogGame>, String> {
    let catalog = crate::backend::service()
        .load_game_catalog()
        .map_err(|e| e.to_string())?;
    Ok(catalog
        .games
        .into_iter()
        .map(|game| CatalogGame {
            id: game.id.get().to_string(),
            name: game.display_name,
            executable: game.launch.executable.to_string_lossy().into_owned(),
            arguments: game
                .launch
                .arguments
                .iter()
                .map(|arg| arg.to_string_lossy().into_owned())
                .collect(),
            working_directory: game
                .launch
                .working_directory
                .as_ref()
                .map(|path| path.to_string_lossy().into_owned()),
            native_steam: redunar_daemon::steam_integration::native_launcher(
                &game.launch.executable,
            ),
            steam_app_id: game.match_rules.iter().find_map(|rule| match rule {
                GameMatchRule::SteamAppId(app_id) => Some(*app_id),
                _ => None,
            }),
            overrides: active_profile_overrides(&game.profile),
            revision: format!("{:?}", game.profile),
            launch_revision: format!("{:?}", game.launch),
        })
        .collect())
}

fn profile_patch(
    current: &PerGameProfile,
    values: &serde_json::Value,
    global: redunar_core::GlobalGameProfile,
    preferences: redunar_daemon::ReplayPreferences,
) -> Result<PerGameProfile, String> {
    let object = values.as_object().ok_or("Expected game overrides")?;
    let mut overrides = active_profile_overrides(current);
    for (key, value) in object {
        if key == "replay" {
            continue;
        } // Retain the retired persisted activation flag.
        if ![
            "captureMetrics",
            "overlay",
            "preset",
            "layout",
            "palette",
            "branding",
            "metrics",
            "position",
            "edgeSpacing",
            "opacity",
            "scale",
            "fps",
            "quality",
            "initialDuration",
            "microphone",
            "microphoneGain",
            "save15",
            "save30",
            "save60",
            "save120",
            "save180",
            "save300",
            "save600",
            "save900",
        ]
        .contains(&key.as_str())
        {
            return Err(format!("Unsupported game override: {key}"));
        }
        if value.is_null() {
            overrides.remove(key);
        } else {
            overrides.insert(key.clone(), value.clone());
        }
    }
    let mut input = serde_json::to_value(crate::profiles::profile_input(global, preferences))
        .map_err(|error| error.to_string())?;
    for (key, value) in &overrides {
        if input.get(key).is_some() {
            input[key] = value.clone();
        }
    }
    let typed_input =
        serde_json::from_value(input).map_err(|error| format!("Invalid game settings: {error}"))?;
    let typed = crate::profiles::global_profile_from_input(&typed_input, global)?;
    let custom = |key| overrides.contains_key(key);
    let mut profile = *current;
    profile.capture_metrics = if custom("captureMetrics") {
        Inheritable::Custom(typed.capture_metrics)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_visible = if custom("overlay") {
        Inheritable::Custom(typed.overlay_visible)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_preset = if custom("preset") {
        Inheritable::Custom(typed.overlay_preset)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_layout = if custom("layout") {
        Inheritable::Custom(typed.overlay_layout)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_palette = if custom("palette") {
        Inheritable::Custom(typed.overlay_palette)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_branding = if custom("branding") {
        Inheritable::Custom(typed.overlay_branding)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_metrics = if custom("metrics") {
        Inheritable::Custom(typed.overlay_metrics)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_corner = if custom("position") {
        Inheritable::Custom(typed.overlay_corner)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_edge_spacing = if custom("edgeSpacing") {
        Inheritable::Custom(typed.overlay_edge_spacing)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_opacity = if custom("opacity") {
        Inheritable::Custom(typed.overlay_opacity)
    } else {
        Inheritable::InheritGlobal
    };
    profile.overlay_scale = if custom("scale") {
        Inheritable::Custom(typed.overlay_scale)
    } else {
        Inheritable::InheritGlobal
    };
    profile.replay_frame_rate = if custom("fps") {
        Inheritable::Custom(typed.replay.frame_rate)
    } else {
        Inheritable::InheritGlobal
    };
    profile.replay_quality = if custom("quality") {
        Inheritable::Custom(typed.replay.quality)
    } else {
        Inheritable::InheritGlobal
    };
    profile.replay_initial_duration = match overrides.get("initialDuration") {
        None => Inheritable::InheritGlobal,
        Some(value) => Inheritable::Custom(crate::profiles::replay_duration(
            value
                .as_u64()
                .and_then(|n| u16::try_from(n).ok())
                .ok_or("Invalid initial save duration")?,
        )?),
    };
    profile.microphone_enabled = match overrides.get("microphone") {
        None => Inheritable::InheritGlobal,
        Some(value) => Inheritable::Custom(value.as_bool().ok_or("Invalid microphone setting")?),
    };
    profile.microphone_gain_db = match overrides.get("microphoneGain") {
        None => Inheritable::InheritGlobal,
        Some(value) => Inheritable::Custom(
            value
                .as_i64()
                .and_then(|n| i16::try_from(n).ok())
                .filter(|n| (-12..=24).contains(n))
                .ok_or("Invalid microphone recording level")?,
        ),
    };
    for (index, seconds) in [15, 30, 60, 120, 180, 300, 600, 900]
        .into_iter()
        .enumerate()
    {
        profile.save_shortcuts[index] = match overrides.get(&format!("save{seconds}")) {
            None => Inheritable::InheritGlobal,
            Some(value) => Inheritable::Custom(
                redunar_core::ProfileShortcut::new(value.as_str().ok_or("Invalid save shortcut")?)
                    .map_err(str::to_owned)?,
            ),
        };
    }
    Ok(profile)
}

#[derive(Serialize)]
pub struct GameProfileSave {
    games: Vec<CatalogGame>,
    #[serde(rename = "liveNotice")]
    live_notice: String,
}

#[tauri::command]
pub fn save_game_profile(
    game_id: String,
    values: serde_json::Value,
    expected_revision: String,
    sessions: tauri::State<'_, crate::sessions::Sessions>,
) -> Result<GameProfileSave, String> {
    crate::backend::ensure_write_access()?;
    let service = crate::backend::service();
    let id = GameId::new(game_id.parse().map_err(|_| "Invalid game identifier")?)
        .map_err(|e| e.to_string())?;
    let current = service
        .load_game_catalog()
        .map_err(|e| e.to_string())?
        .games
        .into_iter()
        .find(|g| g.id == id)
        .ok_or("The game no longer exists")?;
    if format!("{:?}", current.profile) != expected_revision {
        return Err("Game settings changed elsewhere. Reload the library before saving.".into());
    }
    service
        .save_game_profile(
            id,
            &current.profile,
            &profile_patch(
                &current.profile,
                &values,
                service
                    .load_game_catalog()
                    .map_err(|e| e.to_string())?
                    .global_profile,
                service.replay_preferences().map_err(|e| e.to_string())?,
            )?,
        )
        .map_err(|e| e.to_string())?;
    let live_notice = crate::profiles::overlay_save_notice(
        "Game settings",
        sessions.update_game_overlay_config(id),
    );
    Ok(GameProfileSave {
        games: catalog_games()?,
        live_notice,
    })
}

#[derive(Serialize)]
pub struct AddedGame {
    id: String,
    games: Vec<CatalogGame>,
}

#[tauri::command]
pub fn add_game(name: String, executable: String) -> Result<AddedGame, String> {
    crate::backend::ensure_write_access()?;
    let added = crate::backend::service()
        .add_game(redunar_daemon::AddGameRequest::new(name, executable))
        .map_err(|e| e.to_string())?;
    Ok(AddedGame {
        id: added.id.get().to_string(),
        games: catalog_games()?,
    })
}

fn check_pending(id: GameId) -> Result<(), String> {
    if crate::backend::service()
        .steam_queue()?
        .pending()
        .any(|(game, _, _)| game == id.get())
    {
        return Err("Cancel the pending Steam change before editing or removing this game.".into());
    }
    Ok(())
}

#[tauri::command]
pub fn update_game_launch(
    game_id: String,
    executable: String,
    arguments: Vec<String>,
    working_directory: Option<String>,
    expected_revision: String,
) -> Result<Vec<CatalogGame>, String> {
    let _guard = crate::steam_setup::access()?;
    crate::backend::ensure_write_access()?;
    let id = GameId::new(game_id.parse().map_err(|_| "Invalid game identifier")?)
        .map_err(|e| e.to_string())?;
    let mut launch = redunar_core::GameLaunchConfig {
        executable: executable.into(),
        arguments: arguments.into_iter().map(Into::into).collect(),
        working_directory: working_directory.map(Into::into),
    };
    let current = crate::backend::service()
        .load_game_catalog()
        .map_err(|error| error.to_string())?
        .games
        .into_iter()
        .find(|game| game.id == id)
        .ok_or("The game no longer exists")?;
    if crate::installation::steam_id(&current).is_some() {
        check_pending(id)?;
    }
    if format!("{:?}", current.launch) != expected_revision {
        return Err("Launch settings changed elsewhere. Reload the library before saving.".into());
    }
    // Keep literal Unix bytes if the form merely echoed a lossy display value.
    for (argument, original) in launch.arguments.iter_mut().zip(&current.launch.arguments) {
        if argument.to_string_lossy() == original.to_string_lossy() {
            argument.clone_from(original);
        }
    }
    crate::backend::service()
        .save_game_launch(id, &current.launch, launch)
        .map_err(|e| e.to_string())?;
    catalog_games()
}

#[tauri::command]
pub fn remove_game(game_id: String) -> Result<Vec<CatalogGame>, String> {
    let _guard = crate::steam_setup::access()?;
    crate::backend::ensure_write_access()?;
    let id = GameId::new(game_id.parse().map_err(|_| "Invalid game identifier")?)
        .map_err(|e| e.to_string())?;
    let app_id = crate::backend::service()
        .load_game_catalog()
        .map_err(|e| e.to_string())?
        .games
        .iter()
        .find(|game| game.id == id)
        .and_then(crate::installation::steam_id);
    if app_id.is_some() {
        check_pending(id)?;
    }
    crate::backend::service()
        .remove_game(id)
        .map_err(|e| e.to_string())?;
    if let Some(app_id) = app_id {
        crate::artwork::remove_unused(app_id);
    }
    catalog_games()
}

#[tauri::command]
pub fn steam_setup_status(game_id: String) -> Result<SteamSetupDto, String> {
    let id = GameId::new(game_id.parse().map_err(|_| "Invalid game identifier")?)
        .map_err(|e| e.to_string())?;
    let game = crate::backend::service()
        .load_game_catalog()
        .map_err(|e| e.to_string())?
        .games
        .into_iter()
        .find(|game| game.id == id)
        .ok_or("The selected game no longer exists")?;
    let Some(app_id) = game.match_rules.iter().find_map(|rule| match rule {
        GameMatchRule::SteamAppId(app_id) => Some(*app_id),
        _ => None,
    }) else {
        return Ok(SteamSetupDto {
            app_id: None,
            available: false,
            configured: false,
            configuration_state: "unavailable".into(),
            status: "This game has no Steam app ID match".into(),
            launch_options: None,
        });
    };
    if !redunar_daemon::steam_integration::native_launcher(&game.launch.executable) {
        return Ok(SteamSetupDto {
            app_id: Some(app_id),
            available: false,
            configured: false,
            configuration_state: "unavailable".into(),
            status: "Steam launch options require the native Steam client.".into(),
            launch_options: None,
        });
    }
    let steam_id = redunar_daemon::SteamAppId::new(app_id).ok_or("Invalid Steam app identifier")?;
    match crate::backend::service().steam_bridge_setup_status(steam_id) {
        redunar_daemon::SteamBridgeSetupStatus::Available(setup) => Ok(SteamSetupDto {
            app_id: Some(app_id),
            available: true,
            configured: setup.configuration_status().is_configured(),
            configuration_state: steam_configuration_state(setup.configuration_status()).into(),
            status: setup.configuration_status().to_string(),
            launch_options: Some(setup.launch_options().to_owned()),
        }),
        redunar_daemon::SteamBridgeSetupStatus::Unavailable(reason) => Ok(SteamSetupDto {
            app_id: Some(app_id),
            available: false,
            configured: false,
            configuration_state: "unavailable".into(),
            status: reason,
            launch_options: None,
        }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn discovered_steam(app_id: u32) -> redunar_daemon::DiscoveredGame {
        redunar_daemon::DiscoveredGame {
            display_name: format!("Game {app_id}"),
            install_directory: format!("/games/{app_id}").into(),
            poster_path: None,
            launch: None,
            match_rules: Vec::new(),
            source: redunar_daemon::GameDiscoverySource::Steam { app_id },
        }
    }

    #[test]
    fn reviewed_discovery_id_survives_a_reordered_scan() {
        let selected = select_discovered_games(
            vec![discovered_steam(20), discovered_steam(10)],
            vec!["steam:10".into()],
        )
        .unwrap();
        assert_eq!(selected, vec![discovered_steam(10)]);
    }

    #[test]
    fn changed_or_duplicate_discovery_identity_is_rejected() {
        assert!(
            select_discovered_games(vec![discovered_steam(20)], vec!["steam:10".into()]).is_err()
        );
        assert!(select_discovered_games(
            vec![discovered_steam(10), discovered_steam(10)],
            vec!["steam:10".into()]
        )
        .is_err());
    }

    #[test]
    fn reset_inheritance_preserves_other_settings() {
        let current = PerGameProfile {
            overlay_visible: Inheritable::Custom(false),
            instant_replay: Inheritable::Custom(false),
            ..Default::default()
        };
        let result = profile_patch(
            &current,
            &serde_json::json!({"overlay":null,"replay":false}),
            Default::default(),
            Default::default(),
        )
        .unwrap();
        assert_eq!(result.overlay_visible, Inheritable::InheritGlobal);
        assert_eq!(result.instant_replay, current.instant_replay);
    }
    #[test]
    fn rejects_unimplemented_or_malformed_overrides() {
        for values in [
            serde_json::json!({"quality":"Unknown"}),
            serde_json::json!({"overlay":"false"}),
            serde_json::json!({"retiredFeature":true}),
        ] {
            assert!(profile_patch(
                &Default::default(),
                &values,
                Default::default(),
                Default::default()
            )
            .is_err());
        }
    }

    #[test]
    fn active_catalog_surface_omits_retired_overrides() {
        let profile = PerGameProfile {
            overlay_visible: Inheritable::Custom(true),
            instant_replay: Inheritable::Custom(false),
            ..Default::default()
        };
        let overrides = active_profile_overrides(&profile);
        assert_eq!(
            overrides.get("overlay"),
            Some(&serde_json::Value::Bool(true))
        );
        assert!(!overrides.contains_key("replay"));
    }

    #[test]
    fn steam_configuration_state_distinguishes_actionable_and_blocked_setup() {
        use redunar_daemon::{SteamLaunchOptionsReason, SteamLaunchOptionsStatus};

        assert_eq!(
            steam_configuration_state(&SteamLaunchOptionsStatus::Configured),
            "configured"
        );
        assert_eq!(
            steam_configuration_state(&SteamLaunchOptionsStatus::NotConfigured),
            "not-configured"
        );
        assert_eq!(
            steam_configuration_state(&SteamLaunchOptionsStatus::Ambiguous(
                SteamLaunchOptionsReason::SteamRunning
            )),
            "steam-running"
        );
        assert_eq!(
            steam_configuration_state(&SteamLaunchOptionsStatus::Ambiguous(
                SteamLaunchOptionsReason::MultipleAccountsDisagree
            )),
            "needs-attention"
        );
        assert_eq!(
            steam_configuration_state(&SteamLaunchOptionsStatus::Unavailable(
                SteamLaunchOptionsReason::NativeSteamNotFound
            )),
            "unavailable"
        );
    }
}
