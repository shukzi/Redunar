use super::super::{NEXT_FILE, Ordering, ReplayBudget, ReplayOutputFormat, StoredReplayClip};
use super::*;
use std::os::unix::fs::PermissionsExt;

struct Fixture(PathBuf);
impl Fixture {
    fn new() -> Self {
        let root = std::env::temp_dir().join(format!(
            "redunar-clip-names-{}-{}",
            std::process::id(),
            NEXT_FILE.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&root).unwrap();
        Self(root)
    }
    fn store(&self, game: Option<&str>) -> ReplayClipStore {
        ReplayClipStore::open_with_limits(self.0.clone(), 1024, 32768)
            .unwrap()
            .with_readable_names(game)
    }
}
impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap();
    }
}
fn save(store: &ReplayClipStore) -> StoredReplayClip {
    store
        .save_mp4_preserving_existing(&mut b"\0\0\0\x18ftypisom".as_slice())
        .unwrap()
}
fn filename(clip: &StoredReplayClip) -> &str {
    clip.path.file_name().unwrap().to_str().unwrap()
}

#[test]
fn highest_deleted_number_survives_reopen_rename_trash_and_both_formats() {
    let fixture = Fixture::new();
    let store = fixture.store(Some("ARC Raiders"));
    let first = save(&store);
    let second = save(&store);
    let third = save(&store);
    assert_eq!(filename(&first), "redunar-replay-arc-raiders-001.mp4");
    assert_eq!(filename(&third), "redunar-replay-arc-raiders-003.mp4");
    assert_eq!(
        store.inventory().unwrap()[0].original_file_name,
        third.original_file_name
    );
    assert!(is_owned_clip_name(OsStr::new(&third.original_file_name)));
    store.delete_clip(filename(&third)).unwrap();
    store.delete_clip(filename(&second)).unwrap();
    let store = fixture.store(Some("ARC Raiders"));
    assert_eq!(
        store.suggested_clip_name().unwrap(),
        "redunar-replay-arc-raiders-004"
    );
    let fourth = store
        .save_export_preserving_existing_with_limit(
            &mut b"\x1a\x45\xdf\xa3fixture".as_slice(),
            None,
            ReplayOutputFormat::Matroska,
            1024,
        )
        .unwrap();
    assert_eq!(filename(&fourth), "redunar-replay-arc-raiders-004.mkv");
    store.set_favorite(filename(&fourth), true).unwrap();
    store
        .rename_clip(filename(&fourth), "Favorite.mkv")
        .unwrap();
    store.set_trashed("Favorite.mkv", true).unwrap();
    assert!(store.trash_inventory().unwrap()[0].favorite);
    store.set_trashed("Favorite.mkv", false).unwrap();
    assert_eq!(
        store.inventory().unwrap()[0].original_file_name,
        fourth.original_file_name
    );
    assert_eq!(
        store.suggested_clip_name().unwrap(),
        "redunar-replay-arc-raiders-005"
    );
    let budget = ReplayBudget::from_settings(redunar_core::ReplaySettings::default());
    assert_eq!(
        filename(&save(&store.open_existing_with_budget(budget).unwrap())),
        "redunar-replay-arc-raiders-005.mp4"
    );
}

#[test]
fn shared_numbers_and_unknown_games_use_clean_bounded_slugs() {
    assert_eq!(
        prefix(Some("  ARC / Raiders™  ")),
        "redunar-replay-arc-raiders-"
    );
    assert_eq!(prefix(Some("2026-123")), "redunar-replay-game-2026-123-");
    assert_eq!(prefix(Some("../")), CLIP_PREFIX);
    assert!(prefix(Some(&"界".repeat(200))).len() < 100);
    let fixture = Fixture::new();
    let unknown = fixture.store(None);
    assert_eq!(filename(&save(&unknown)), "redunar-replay-001.mp4");
    assert_eq!(
        filename(&save(&fixture.store(Some("Another Game")))),
        "redunar-replay-another-game-002.mp4"
    );
    assert_eq!(
        filename(&save(&fixture.store(None))),
        "redunar-replay-003.mp4"
    );
}

#[test]
fn existing_names_seed_the_counter_without_claiming_unowned_files() {
    let fixture = Fixture::new();
    let store = fixture.store(None);
    fs::write(fixture.0.join("redunar-replay-999.mkv"), b"unowned").unwrap();
    fs::write(
        fixture
            .0
            .join("redunar-replay-123456789-123456789-5678.mp4"),
        b"legacy",
    )
    .unwrap();
    assert_eq!(filename(&save(&store)), "redunar-replay-1000.mp4");
    assert_eq!(
        fs::read(fixture.0.join("redunar-replay-999.mkv")).unwrap(),
        b"unowned"
    );
    let clips = store.inventory().unwrap();
    assert!(
        !clips
            .iter()
            .any(|clip| clip.file_name == "redunar-replay-999.mkv")
    );
    assert!(
        clips
            .iter()
            .any(|clip| clip.file_name == "redunar-replay-123456789-123456789-5678.mp4")
    );
    assert_eq!(filename(&save(&store)), "redunar-replay-1001.mp4");
}

#[test]
fn corrupt_unsafe_and_exhausted_state_fails_closed() {
    use std::os::unix::fs::symlink;
    for contents in [
        "",
        "broken",
        "redunar-clip-sequence-v1\n-1\n",
        "redunar-clip-sequence-v1\n+1\n",
        "redunar-clip-sequence-v1\n18446744073709551615\n",
        "redunar-clip-sequence-v1\n1\nextra\n",
    ] {
        let fixture = Fixture::new();
        let store = fixture.store(None);
        fs::write(fixture.0.join(COUNTER), contents).unwrap();
        fs::set_permissions(fixture.0.join(COUNTER), fs::Permissions::from_mode(0o600)).unwrap();
        assert!(store.suggested_clip_name().is_err());
        assert!(
            store
                .save_mp4_preserving_existing(&mut b"\0\0\0\x18ftypisom".as_slice())
                .is_err()
        );
        assert_eq!(
            fs::read_to_string(fixture.0.join(COUNTER)).unwrap(),
            contents
        );
    }
    for name in [COUNTER, LOCK] {
        let fixture = Fixture::new();
        let store = fixture.store(None);
        let target = fixture.0.join("private");
        fs::write(&target, b"keep").unwrap();
        symlink(&target, fixture.0.join(name)).unwrap();
        assert!(store.suggested_clip_name().is_err());
        assert_eq!(fs::read(target).unwrap(), b"keep");
    }
}

#[test]
fn suggestions_do_not_consume_numbers_and_stale_suggestions_reallocate_on_commit() {
    let fixture = Fixture::new();
    let store = fixture.store(None);
    assert_eq!(store.suggested_clip_name().unwrap(), "redunar-replay-001");
    assert_eq!(store.suggested_clip_name().unwrap(), "redunar-replay-001");
    let first = save(&store);
    let second = save(&store);
    assert_ne!(first.path, second.path);
    assert_eq!(filename(&second), "redunar-replay-002.mp4");
    assert!(
        store
            .save_named_mp4_preserving_existing(&mut b"\0\0\0\x18ftypisom".as_slice(), "custom")
            .is_ok()
    );
    assert!(
        store
            .save_named_mp4_preserving_existing(&mut b"\0\0\0\x18ftypisom".as_slice(), "custom")
            .is_err()
    );
    assert_eq!(store.suggested_clip_name().unwrap(), "redunar-replay-003");
}

#[test]
fn allocate_in_child() {
    let Some(root) = std::env::var_os("REDUNAR_NAMING_FIXTURE") else {
        return;
    };
    let store = ReplayClipStore::open_with_limits(PathBuf::from(root), 1024, 32768)
        .unwrap()
        .with_readable_names(Some("Shared Game"));
    save(&store);
}

#[test]
fn concurrent_processes_share_the_durable_counter_and_label_registry() {
    let fixture = Fixture::new();
    let store = fixture.store(Some("Shared Game"));
    let children = (0..4)
        .map(|_| {
            std::process::Command::new(std::env::current_exe().unwrap())
                .args(["--exact", "replay_store::naming::tests::allocate_in_child"])
                .env("REDUNAR_NAMING_FIXTURE", &fixture.0)
                .stdout(std::process::Stdio::null())
                .spawn()
                .unwrap()
        })
        .collect::<Vec<_>>();
    for mut child in children {
        assert!(child.wait().unwrap().success());
    }
    let clips = store.inventory().unwrap();
    assert_eq!(clips.len(), 4);
    assert_eq!(
        store.suggested_clip_name().unwrap(),
        "redunar-replay-shared-game-005"
    );
}

#[test]
fn a_reserved_number_survives_interruption_without_a_published_clip() {
    let fixture = Fixture::new();
    let store = fixture.store(None);
    {
        let _lock = sequence_lock(&fixture.0).unwrap();
        persist_number(&fixture.0, 3).unwrap();
    }
    assert!(store.inventory().unwrap().is_empty());
    assert_eq!(
        filename(&save(&fixture.store(None))),
        "redunar-replay-004.mp4"
    );
    assert_eq!(
        fs::metadata(fixture.0.join(COUNTER)).unwrap().mode() & 0o777,
        0o600
    );
}

#[test]
fn linked_special_oversized_and_busy_counter_files_are_rejected() {
    for name in [COUNTER, LOCK] {
        let fixture = Fixture::new();
        let store = fixture.store(None);
        let target = fixture.0.join("foreign");
        fs::write(&target, b"keep").unwrap();
        fs::hard_link(&target, fixture.0.join(name)).unwrap();
        assert!(store.suggested_clip_name().is_err());
        assert_eq!(fs::read(target).unwrap(), b"keep");
        fs::remove_file(fixture.0.join(name)).unwrap();
        nix::unistd::mkfifo(
            &fixture.0.join(name),
            nix::sys::stat::Mode::S_IRUSR | nix::sys::stat::Mode::S_IWUSR,
        )
        .unwrap();
        assert!(store.suggested_clip_name().is_err());
    }
    let fixture = Fixture::new();
    let store = fixture.store(None);
    fs::write(fixture.0.join(COUNTER), [b'x'; 65]).unwrap();
    fs::set_permissions(fixture.0.join(COUNTER), fs::Permissions::from_mode(0o600)).unwrap();
    assert!(store.suggested_clip_name().is_err());
    let lock = sequence_lock(&fixture.0).unwrap();
    assert!(sequence_lock(&fixture.0).is_err());
    drop(lock);
}

#[test]
fn publication_refuses_a_replaced_temporary_inode() {
    let fixture = Fixture::new();
    let _store = fixture.store(None);
    let (path, mut file) = create_temporary(&fixture.0).unwrap();
    file.write_all(b"original").unwrap();
    fs::remove_file(&path).unwrap();
    fs::write(&path, b"replacement").unwrap();
    let identity = named_export::legacy_identity("mp4").unwrap();
    assert!(
        named_export::commit_named(&fixture.0, &path, "readable.mp4", &identity, &file).is_err()
    );
    assert!(!fixture.0.join("readable.mp4").exists());
    assert_eq!(fs::read(path).unwrap(), b"replacement");
}
