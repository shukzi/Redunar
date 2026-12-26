use super::*;
use redunar_capture::{encode_message, CaptureApi, CaptureMessage, MAX_MESSAGE_BYTES};
use redunar_core::Inheritable::{Custom, InheritGlobal};
use std::os::unix::net::UnixDatagram;

fn launch(f: &mut Fixture, global: bool, local: redunar_core::Inheritable<bool>, replay: bool) {
    let service = &f.engine.service;
    service
        .update_global_game_profile(GlobalGameProfile {
            capture_metrics: global,
            overlay_visible: false,
            instant_replay: false,
            ..Default::default()
        })
        .unwrap();
    let game = service
        .add_game(AddGameRequest::new("Fixture game", "/bin/sleep"))
        .unwrap();
    service
        .update_game_profile(
            game.id,
            &PerGameProfile {
                capture_metrics: local,
                ..Default::default()
            },
        )
        .unwrap();
    let mut plan = f.plan("/bin/sleep", &["30"]);
    plan.profile = service.effective_game_profile(game.id).unwrap();
    // Simulate the runtime capability independently of the recording preference.
    plan.profile.instant_replay = replay;
    plan.request.game_id = Some(game.id);
    plan.request.metrics = plan.profile.capture_metrics.into();
    plan.request.replay = replay.into();
    let library = f.root.join("fixture-layer.so");
    std::fs::write(&library, b"fixture only; never loaded").unwrap();
    let capture = service
        .start_capture_session(&CaptureSessionConfig::new(f.root.join("runtime"), library))
        .unwrap();
    let session_id = capture.session_id();
    let command = capture
        .launch_plan("/bin/sleep", [], &Default::default())
        .unwrap();
    let sender = UnixDatagram::unbound().unwrap();
    sender
        .connect(&command.environment()[std::ffi::OsStr::new("REDUNAR_CAPTURE_SOCKET")])
        .unwrap();
    plan.capture = Some(capture);
    f.engine.start(plan).unwrap();

    let api = CaptureApi::Vulkan;
    for message in [
        CaptureMessage::Hello {
            session_id,
            process_id: std::process::id(),
            api,
            producer_started_monotonic_ns: 1,
        },
        CaptureMessage::FrameBatch {
            session_id,
            api,
            first_sequence: 0,
            frame_intervals_ns: vec![10_000_000; 100],
        },
    ] {
        let mut bytes = [0; MAX_MESSAGE_BYTES];
        let length = encode_message(&message, &mut bytes).unwrap();
        sender.send(&bytes[..length]).unwrap();
    }
    let deadline = Instant::now() + Duration::from_secs(3);
    while f
        .engine
        .service
        .game_session_coordinator()
        .capture_snapshot()
        .unwrap()
        .received_frame_count
        != 100
    {
        assert!(Instant::now() < deadline, "missing synthetic frames");
        std::thread::sleep(Duration::from_millis(5));
    }
}

#[test]
fn journal_respects_launch_profile_with_prepared_overlay_or_replay() {
    for (global, local, enabled) in [
        (false, InheritGlobal, false),
        (true, InheritGlobal, true),
        (true, Custom(false), false),
        (false, Custom(true), true),
    ] {
        for replay in [false, true] {
            let mut f = Fixture::new();
            launch(&mut f, global, local, replay);
            let changed = GlobalGameProfile {
                capture_metrics: !enabled,
                ..Default::default()
            };
            f.engine
                .service
                .update_global_game_profile(changed)
                .unwrap();
            let id = f.engine.active.as_ref().unwrap().game_id.unwrap();
            if matches!(local, Custom(_)) {
                f.engine
                    .service
                    .update_game_profile(
                        id,
                        &PerGameProfile {
                            capture_metrics: Custom(!enabled),
                            ..Default::default()
                        },
                    )
                    .unwrap();
            }
            assert_eq!(
                f.engine
                    .service
                    .effective_game_profile(id)
                    .unwrap()
                    .capture_metrics,
                !enabled
            );
            f.engine.update_active_overlay_config(&changed).unwrap();
            f.engine.tick(&hardware_monitor());
            assert!(f.engine.capture.as_ref().unwrap().metrics.is_some());
            f.engine.finish().unwrap();
            let history = RedunarService::with_state_directory(f.root.join("state"))
                .session_history()
                .unwrap();
            assert_eq!(history.len(), 1);
            let record = &history[0];
            assert_eq!(record.timeline[0].cpu_utilization_percent, Some(37.0));
            assert_eq!(record.timeline[0].fps, enabled.then_some(100.0));
            assert_eq!(record.timeline[0].frame_time_ms, enabled.then_some(10.0));
            assert_eq!(
                record.frame_intervals_ns.len(),
                if enabled { 100 } else { 0 }
            );
            assert_eq!(
                record.frame_summary.as_ref().map(|s| s.frame_count),
                enabled.then_some(100)
            );
            for value in [
                record.average_fps,
                record.one_percent_low_fps,
                record.point_one_percent_low_fps,
            ] {
                assert_eq!(value, enabled.then_some(100.0));
            }
        }
    }
}

#[test]
fn retry_after_failed_write_keeps_frame_data_out_of_the_journal() {
    let mut f = Fixture::new();
    launch(&mut f, true, Custom(false), true);
    f.engine.tick(&hardware_monitor());
    let path = f.root.join("state/session-history-v1.tsv");
    std::fs::write(&path, "invalid header").unwrap();
    assert!(f.engine.finish().is_err());
    std::fs::remove_file(&path).unwrap();
    f.engine.finish().unwrap();
    let journal = std::fs::read_to_string(path).unwrap();
    let rows: Vec<_> = journal.lines().skip(1).collect();
    assert_eq!(rows.len(), 1);
    let columns: Vec<_> = rows[0].split('\t').collect();
    assert_eq!(&columns[4..8], &["-", "-", "-", ""]);
    assert_eq!(columns[9], "-");
    assert!(columns[8].contains(",-,-,61.5000,"));
}
