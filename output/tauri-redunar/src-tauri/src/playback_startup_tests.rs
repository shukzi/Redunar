use super::*;

fn run(command: &mut Command) -> Vec<u8> {
    let output = command.output().unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    output.stdout
}

fn fixture(format: &str, codec: &str, delay: bool) -> TemporaryPlayback {
    let directory = private_temporary_directory().unwrap();
    let path = directory.join("clip.mp4");
    let mut command = Command::new("ffmpeg");
    command.args([
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=160x90:r=10:d=4",
    ]);
    if delay {
        command.args(["-itsoffset", "1"]);
    }
    command.args([
        "-f",
        "lavfi",
        "-i",
        "sine=duration=3:sample_rate=48000",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-threads",
        "1",
        "-c:a",
        codec,
    ]);
    if format == "fragmented" {
        command.args(["-movflags", "+empty_moov+frag_keyframe", "-f", "mp4"]);
    } else {
        command.args(["-f", format]);
    }
    run(command.arg(&path));
    TemporaryPlayback { directory, path }
}

#[test]
fn compatible_indexed_mp4_uses_original_descriptor_without_a_playback_copy() {
    for codec in ["aac", "libopus"] {
        let source = fixture("mp4", codec, false);
        let original = fs::read(&source.path).unwrap();
        let file = File::open(&source.path).unwrap();
        assert_eq!(
            plan::inspect(&file, &AtomicBool::new(false)),
            plan::Plan::Direct
        );
        let identity = SourceIdentity::read(&file).unwrap();
        let playback = Playback::default();
        let first = playback.select(file, "video/mp4").unwrap();
        {
            let guard = playback.0.lock().unwrap();
            assert!(guard.prepared.is_none());
            let selected = guard
                .server
                .as_ref()
                .unwrap()
                .shared
                .selected
                .lock()
                .unwrap();
            assert_eq!(
                SourceIdentity::read(&selected.as_ref().unwrap().file).unwrap(),
                identity
            );
        }
        let second = playback
            .select(File::open(&source.path).unwrap(), "video/mp4")
            .unwrap();
        assert_ne!(first, second);
        playback.shutdown();
        assert_eq!(fs::read(&source.path).unwrap(), original);
    }
}

#[test]
fn seekless_sources_remux_without_changing_audio_packets_and_reuse_the_copy() {
    for (format, codec) in [("matroska", "libopus"), ("fragmented", "aac")] {
        let source = fixture(format, codec, false);
        let original = fs::read(&source.path).unwrap();
        let file = File::open(&source.path).unwrap();
        assert_eq!(
            plan::inspect(&file, &AtomicBool::new(false)),
            plan::Plan::Remux
        );
        let playback = Playback::default();
        playback.select(file, "video/mp4").unwrap();
        let prepared = playback
            .0
            .lock()
            .unwrap()
            .prepared
            .as_ref()
            .unwrap()
            .temporary
            .path
            .clone();
        assert_eq!(
            plan::inspect(&File::open(&prepared).unwrap(), &AtomicBool::new(false)),
            plan::Plan::Direct
        );
        let audio_hash = |path: &Path| {
            run(Command::new("ffmpeg")
                .args(["-v", "error", "-i"])
                .arg(path)
                .args(["-map", "0:a", "-c", "copy", "-f", "streamhash", "-"]))
        };
        let packets = |bytes: Vec<u8>| {
            String::from_utf8(bytes)
                .unwrap()
                .lines()
                .filter(|line| !line.starts_with('#'))
                .map(str::to_owned)
                .collect::<Vec<_>>()
        };
        assert_eq!(
            packets(audio_hash(&source.path)),
            packets(audio_hash(&prepared))
        );
        run(Command::new("ffmpeg")
            .args(["-v", "error", "-xerror", "-ss", "2", "-i"])
            .arg(&prepared)
            .args(["-map", "0", "-f", "null", "-"]));
        playback
            .select(File::open(&source.path).unwrap(), "video/mp4")
            .unwrap();
        assert_eq!(
            playback
                .0
                .lock()
                .unwrap()
                .prepared
                .as_ref()
                .unwrap()
                .temporary
                .path,
            prepared
        );
        File::open(&source.path)
            .unwrap()
            .set_modified(std::time::SystemTime::now() + Duration::from_secs(2))
            .unwrap();
        playback
            .select(File::open(&source.path).unwrap(), "video/mp4")
            .unwrap();
        let replacement = playback
            .0
            .lock()
            .unwrap()
            .prepared
            .as_ref()
            .unwrap()
            .temporary
            .path
            .clone();
        assert_ne!(replacement, prepared);
        assert!(!prepared.exists());
        playback.shutdown();
        assert!(!replacement.exists());
        assert_eq!(fs::read(&source.path).unwrap(), original);
    }
}

#[test]
fn delayed_audio_keeps_normalization_and_cancelled_inspection_does_not_prepare() {
    let source = fixture("mp4", "aac", true);
    let file = File::open(&source.path).unwrap();
    assert_eq!(
        plan::inspect(&file, &AtomicBool::new(false)),
        plan::Plan::Normalize
    );
    let playback = Playback::default();
    playback.select(file, "video/mp4").unwrap();
    let guard = playback.0.lock().unwrap();
    let prepared = &guard.prepared.as_ref().unwrap().temporary.path;
    assert_eq!(
        plan::inspect(&File::open(prepared).unwrap(), &AtomicBool::new(false)),
        plan::Plan::Direct
    );
    let file = File::open(&source.path).unwrap();
    let cancelled = AtomicBool::new(true);
    assert_eq!(plan::inspect(&file, &cancelled), plan::Plan::Normalize);
    let error = prepare_playback_mp4_with_plan(
        &file,
        SourceIdentity::read(&file).unwrap(),
        &cancelled,
        plan::Plan::Normalize,
    )
    .err()
    .unwrap();
    assert_eq!(error.kind(), io::ErrorKind::Interrupted);
}
