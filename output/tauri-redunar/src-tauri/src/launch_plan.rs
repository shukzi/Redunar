//! Prepare a saved launch using production capability and profile rules.
//! No process starts until the session owner accepts this complete plan.
use redunar_core::{
    EffectiveGameProfile, GameCatalog, GameId, GameMatchRule, GameRecord, Inheritable,
};
use redunar_daemon::{
    CaptureSessionConfig, CaptureSessionHandle, GameLaunchProcessOwnership, GameSessionRequest,
    RedunarService, ReplayRuntimeStatus, SteamAppId, SteamBridgeSetupStatus,
    DEFAULT_STEAM_ACTIVATION_TTL,
};
use std::{
    collections::BTreeMap,
    process::{Command, Stdio},
};

pub struct PreparedLaunch {
    pub command: Command,
    pub record_history: bool,
    pub capture: Option<CaptureSessionHandle>,
    pub request: GameSessionRequest,
    pub profile: EffectiveGameProfile,
    pub ownership: GameLaunchProcessOwnership,
    pub replay: ReplayRuntimeStatus,
}

pub fn prepare(
    service: &RedunarService,
    id: GameId,
    without_integration: Option<u32>,
) -> Result<PreparedLaunch, String> {
    prepare_for_origin(service, id, None, without_integration)
}

pub fn prepare_steam(service: &RedunarService, app: SteamAppId) -> Result<PreparedLaunch, String> {
    let catalog = service.load_game_catalog().map_err(|e| e.to_string())?;
    let id = unique_steam_game(&catalog, app)?;
    prepare_for_origin(service, id, Some(app), None)
}

fn unique_steam_game(catalog: &GameCatalog, app: SteamAppId) -> Result<GameId, String> {
    let mut matches = catalog.games.iter().filter(|game| {
        game.match_rules
            .iter()
            .any(|rule| *rule == GameMatchRule::SteamAppId(app.get()))
    });
    let game = matches
        .next()
        .ok_or("Import this Steam game into Redunar before enabling its launch option.")?;
    if matches.next().is_some() {
        return Err(
            "This Steam game matches multiple local profiles. Review its launch matching.".into(),
        );
    }
    Ok(game.id)
}

fn prepare_for_origin(
    service: &RedunarService,
    id: GameId,
    steam: Option<SteamAppId>,
    without_integration: Option<u32>,
) -> Result<PreparedLaunch, String> {
    let catalog = service.load_game_catalog().map_err(|e| e.to_string())?;
    if let Some(app) = steam {
        if unique_steam_game(&catalog, app)? != id {
            return Err("Steam launch matching changed during preparation. Try again.".into());
        }
    }
    if let Some(app) = without_integration {
        let app = SteamAppId::new(app).ok_or("Invalid Steam game identifier")?;
        if unique_steam_game(&catalog, app)? != id {
            return Err("The selected Steam game changed. Try again.".into());
        }
    }
    let mut game = catalog
        .games
        .into_iter()
        .find(|game| game.id == id)
        .ok_or("The saved game no longer exists. Reload the library.")?;
    // Recheck before creating capture state or starting any launcher.
    crate::installation::for_game(&game).require_installed()?;
    let ownership = service.process_ownership_for_launch(&game.launch);
    let mut profile = game.profile.resolve(catalog.global_profile);
    if let Some(app) = without_integration {
        // Recheck the prompt against saved options under the Steam operation lock.
        if !redunar_daemon::steam_integration::native_launcher(&game.launch.executable)
            || service
                .steam_queue()?
                .pending()
                .any(|(game_id, app_id, _)| game_id == id.get() || app_id == app)
        {
            return Err("Steam setup changed. Check the game and try again.".into());
        }
        let saved = service.saved_steam_options()?;
        apply_launch_choice(&mut profile, ownership, app, &saved)?;
    }
    let modules = service.module_statuses();
    for (name, enabled, status) in [
        (
            "Frame metrics",
            profile.capture_metrics,
            &modules.frame_metrics,
        ),
        (
            "In-game metrics",
            profile.overlay_visible,
            &modules.in_game_overlay,
        ),
    ] {
        if enabled && !status.allows_runtime() {
            return Err(format!(
                "{name} is requested but its runtime is unavailable: {status:?}. Complete the local runtime setup before launching."
            ));
        }
    }
    if matches!(
        ownership,
        GameLaunchProcessOwnership::ForwardedSteam { app_id: None }
    ) {
        return Err("This Steam launch has no identifiable game ID. Review its saved launch settings before launching here.".into());
    }
    if steam.is_some_and(|app| {
        ownership
            != GameLaunchProcessOwnership::ForwardedSteam {
                app_id: Some(app.get()),
            }
    }) {
        return Err(
            "The Steam launch does not match this game's saved native Steam launch identity."
                .into(),
        );
    }
    // Visibility is not runtime installation. Prepare the supported telemetry
    // path even with all displays/recording initially off, so it can be shown
    // later without injecting anything into an already running process.
    // A verified live wrapper proves the launch option is active. Only the
    // app-initiated path depends on Steam's persisted configuration snapshot.
    let supported_launch = without_integration.is_none() && match ownership {
            GameLaunchProcessOwnership::DirectChild => {
                service.capture_support_for_launch(&game.launch).is_supported()
            }
            GameLaunchProcessOwnership::ForwardedSteam { app_id } => app_id
                .and_then(SteamAppId::new)
                .is_some_and(|id| matches!(service.steam_bridge_setup_status(id),
                    SteamBridgeSetupStatus::Available(setup) if steam.is_some() || setup.configuration_status().is_configured())),
        };
    let overlay_available = modules.in_game_overlay.allows_runtime() && supported_launch;
    // The compatibility value stored by earlier catalog formats cannot disable
    // replay on capable launches. Unsupported launchers still avoid capture.
    profile.instant_replay = modules.instant_replay.allows_runtime() && supported_launch;
    game.profile.capture_metrics = Inheritable::Custom(profile.capture_metrics);
    game.profile.overlay_visible = Inheritable::Custom(profile.overlay_visible);
    game.profile.instant_replay = Inheritable::Custom(profile.instant_replay);
    let capture_requested = needs_capture_runtime(&profile, overlay_available);
    let replay = if profile.instant_replay {
        service.replay_runtime_status().map_err(|e| e.to_string())?
    } else {
        ReplayRuntimeStatus::unavailable(profile.replay)
    };
    if profile.instant_replay && !replay.backend_readiness.validation_allowed() {
        return Err("Instant Replay is unavailable for this runtime. Finish the recorder setup before launching.".into());
    }
    let (mut command, capture) = if capture_requested {
        if let GameLaunchProcessOwnership::ForwardedSteam {
            app_id: Some(app_id),
        } = ownership
        {
            let app_id = SteamAppId::new(app_id).ok_or("Invalid Steam game identifier")?;
            match service.steam_bridge_setup_status(app_id) {
                SteamBridgeSetupStatus::Available(setup)
                    if steam.is_some() || setup.configuration_status().is_configured() => {}
                SteamBridgeSetupStatus::Available(_) => {
                    return Err("Check Steam launch options in Edit launch settings. Keep any existing custom options.".into());
                }
                SteamBridgeSetupStatus::Unavailable(reason) => {
                    return Err(format!("Steam capture setup is unavailable: {reason}"));
                }
            }
        } else if let Some(reason) = service.capture_support_for_launch(&game.launch).reason() {
            return Err(format!(
                "{reason}. Disable the requested capture features or use a supported launch."
            ));
        }
        let config = CaptureSessionConfig::for_current_build().map_err(|e| e.to_string())?;
        let mut capture = service
            .start_capture_session(&config)
            .map_err(|e| e.to_string())?;
        let command = match ownership {
            GameLaunchProcessOwnership::DirectChild => {
                let inherited = std::env::vars_os().collect::<BTreeMap<_, _>>();
                capture
                    .game_launch_plan_for_profile(&game, catalog.global_profile, &inherited)
                    .map_err(|e| e.to_string())?
                    .command()
            }
            GameLaunchProcessOwnership::ForwardedSteam { .. } => {
                capture
                    .publish_steam_activation_for_profile(
                        &game,
                        catalog.global_profile,
                        DEFAULT_STEAM_ACTIVATION_TTL,
                    )
                    .map_err(|e| e.to_string())?;
                direct_command(&game)
            }
        };
        (command, Some(capture))
    } else {
        (direct_command(&game), None)
    };
    command
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    Ok(PreparedLaunch {
        command,
        record_history: without_integration.is_none(),
        capture,
        request: GameSessionRequest {
            game_id: Some(id),
            game_name: game.display_name,
            metrics: profile.capture_metrics.into(),
            overlay: profile.overlay_visible.into(),
            replay: profile.instant_replay.into(),
        },
        profile,
        ownership,
        replay,
    })
}

fn apply_launch_choice(
    profile: &mut EffectiveGameProfile,
    ownership: GameLaunchProcessOwnership,
    app: u32,
    saved: &[(u32, Option<bool>)],
) -> Result<(), String> {
    if ownership != (GameLaunchProcessOwnership::ForwardedSteam { app_id: Some(app) })
        || !saved.contains(&(app, Some(false)))
    {
        return Err("Steam launch options changed. Check the game and try again.".into());
    }
    profile.capture_metrics = false;
    profile.overlay_visible = false;
    profile.instant_replay = false;
    Ok(())
}

fn needs_capture_runtime(profile: &EffectiveGameProfile, overlay_available: bool) -> bool {
    profile.capture_metrics
        || profile.overlay_visible
        || profile.instant_replay
        || overlay_available
}

fn direct_command(game: &GameRecord) -> Command {
    let mut command = Command::new(&game.launch.executable);
    command.args(&game.launch.arguments);
    if let Some(directory) = &game.launch.working_directory {
        command.current_dir(directory);
    }
    command
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;

    #[test]
    fn one_launch_without_integration_requires_the_same_unconfigured_game() {
        let saved = redunar_core::PerGameProfile::default();
        let global = redunar_core::GlobalGameProfile {
            capture_metrics: true,
            overlay_visible: true,
            instant_replay: true,
            ..Default::default()
        };
        let mut profile = saved.resolve(global);
        let steam = GameLaunchProcessOwnership::ForwardedSteam { app_id: Some(42) };
        for options in [
            vec![],
            vec![(42, Some(true))],
            vec![(42, None)],
            vec![(43, Some(false))],
        ] {
            assert!(apply_launch_choice(&mut profile, steam, 42, &options).is_err());
        }
        let empty = [(42, Some(false))];
        assert!(apply_launch_choice(
            &mut profile,
            GameLaunchProcessOwnership::DirectChild,
            42,
            &empty
        )
        .is_err());
        assert!(apply_launch_choice(&mut profile, steam, 43, &empty).is_err());
        assert!(profile.capture_metrics && profile.overlay_visible && profile.instant_replay);
        apply_launch_choice(&mut profile, steam, 42, &empty).unwrap();
        assert!(!needs_capture_runtime(&profile, false));
        assert!(needs_capture_runtime(&saved.resolve(global), false));
    }

    #[test]
    fn steam_identity_requires_one_exact_imported_game() {
        let app = SteamAppId::new(42).unwrap();
        let game = |id, steam| GameRecord {
            id: GameId::new(id).unwrap(),
            display_name: "Fixture".into(),
            match_rules: vec![GameMatchRule::SteamAppId(steam)],
            launch: redunar_core::GameLaunchConfig {
                executable: "/bin/true".into(),
                arguments: vec![],
                working_directory: None,
            },
            profile: Default::default(),
        };
        let mut catalog = GameCatalog::default();
        assert!(unique_steam_game(&catalog, app).is_err());
        catalog.games.push(game(1, 43));
        assert!(unique_steam_game(&catalog, app).is_err());
        catalog.games.push(game(2, 42));
        assert_eq!(
            unique_steam_game(&catalog, app).unwrap(),
            GameId::new(2).unwrap()
        );
        catalog.games.push(game(3, 42));
        assert!(unique_steam_game(&catalog, app).is_err());
    }

    #[test]
    fn hidden_overlay_still_prepares_runtime_without_enabling_recording() {
        let profile =
            redunar_core::PerGameProfile::default().resolve(redunar_core::GlobalGameProfile {
                capture_metrics: false,
                overlay_visible: false,
                instant_replay: false,
                ..Default::default()
            });
        assert!(needs_capture_runtime(&profile, true));
        assert!(!profile.capture_metrics && !profile.instant_replay && !profile.overlay_visible);
        assert!(
            !needs_capture_runtime(&profile, false),
            "unsupported all-off launches remain possible"
        );
        let mut shown = profile;
        shown.overlay_visible = true;
        assert!(needs_capture_runtime(&shown, true));
        shown.overlay_visible = false;
        assert!(
            needs_capture_runtime(&shown, true),
            "hiding never removes runtime preparation"
        );
    }

    #[test]
    fn uninstalled_game_is_rejected_before_capture_preparation_and_keeps_profile() {
        let root =
            std::env::temp_dir().join(format!("redunar-uninstalled-launch-{}", std::process::id()));
        std::fs::create_dir_all(&root).unwrap();
        let executable = root.join("game");
        std::fs::write(&executable, b"fixture executable").unwrap();
        std::fs::set_permissions(&executable, std::fs::Permissions::from_mode(0o700)).unwrap();
        let service = RedunarService::with_state_directory(root.join("state"));
        let game = service
            .add_game(redunar_daemon::AddGameRequest::new(
                "Saved game",
                &executable,
            ))
            .unwrap();
        let saved = service.load_game_catalog().unwrap();
        std::fs::remove_file(executable).unwrap();
        let error = match prepare(&service, game.id, None) {
            Ok(_) => panic!("missing game must not prepare a launch"),
            Err(error) => error,
        };
        assert_eq!(
            error,
            "This game is not installed. Reinstall it before launching."
        );
        assert_eq!(service.load_game_catalog().unwrap(), saved);
        drop(service);
        std::fs::remove_dir_all(root).unwrap();
    }
}
