use super::*;
use crate::{SteamAppId, SteamLaunchOptionsDetector, SteamLaunchOptionsStatus};
use std::cell::Cell;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::sync::atomic::{AtomicU64, Ordering};

const INPUT: &str = r#""UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" {
    // "LaunchOptions" "ignore this"
    "42" { "other" "ü\"}" "launchoptions" // keep me
        "" }
    "99" { "LaunchOptions" "custom" }
} } } } }"#;

fn change(id: u32, enable: bool) -> Change {
    (
        SteamAppId::new(id).unwrap(),
        format!("/usr/bin/redunar-steam-launch --app-id {id} -- %command%"),
        enable,
    )
}

struct Fixture {
    home: PathBuf,
    config: PathBuf,
    proc_root: PathBuf,
}

impl Fixture {
    fn new() -> Self {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let home = std::env::temp_dir().join(format!(
            "redunar-vdf-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&home).unwrap();
        let config = home.join(".local/share/Steam/userdata/123/config/localconfig.vdf");
        let proc_root = home.join("proc");
        fs::create_dir_all(config.parent().unwrap()).unwrap();
        fs::create_dir_all(proc_root.join("self")).unwrap();
        fs::write(&config, INPUT).unwrap();
        Self {
            home,
            config,
            proc_root,
        }
    }

    fn edit(&self, changes: &[Change]) -> Result<(), String> {
        apply(&self.home, "123", changes, Some(&self.proc_root))
    }

    fn text(&self) -> String {
        fs::read_to_string(&self.config).unwrap()
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.home).unwrap();
    }
}

#[test]
fn batch_preserves_comments_escapes_and_unrelated_entries() {
    let f = Fixture::new();
    let changes = [change(42, true), change(51, true), change(52, true)];
    let key = account_key(&f.home).unwrap();
    f.edit(&changes).unwrap();
    assert_eq!(account_key(&f.home).unwrap(), key);
    let backup = f.config.with_file_name(BACKUP);
    assert_eq!(fs::read_to_string(&backup).unwrap(), INPUT);
    assert_eq!(fs::metadata(backup).unwrap().mode() & 0o777, 0o600);
    let detector = SteamLaunchOptionsDetector::with_proc_root(&f.home, &f.proc_root);
    for (id, command, _) in &changes {
        assert_eq!(
            detector.status(*id, command),
            SteamLaunchOptionsStatus::Configured
        );
    }
    let installed = f.text();
    assert!(
        installed.starts_with(
            &INPUT
                .replace("\"\"", &format!("\"{}\"", changes[0].1))
                .replace("} } } } }", "")
        )
    );
    f.edit(&[change(42, false), change(51, false)]).unwrap();
    let expected = installed
        .replacen("\"launchoptions\"", "", 1)
        .replacen(&format!("\"{}\"", changes[0].1), "", 1)
        .replace(&format!("\"LaunchOptions\" \"{}\"", changes[1].1), " ");
    assert_eq!(f.text(), expected);
    f.edit(&[change(42, true)]).unwrap();
}

#[test]
fn preflight_works_with_steam_open_and_creates_nothing() {
    let f = Fixture::new();
    fs::create_dir(f.proc_root.join("42")).unwrap();
    fs::write(f.proc_root.join("42/comm"), "steam\n").unwrap();
    let changes = [change(42, true)];
    apply(&f.home, "123", &changes, None).unwrap();
    assert!(f.edit(&changes).is_err());
    assert_eq!(f.text(), INPUT);
    assert_eq!(fs::read_dir(f.config.parent().unwrap()).unwrap().count(), 1);
}

#[test]
fn conflicts_reject_the_whole_batch() {
    let f = Fixture::new();
    for conflict in [
        change(99, true),
        change(99, false),
        change(51, false),
        change(42, true),
        (change(51, true).0, change(42, true).1, true),
    ] {
        assert!(f.edit(&[change(42, true), conflict]).is_err());
    }
    assert!(apply(&f.home, "456", &[change(42, true)], None).is_err());
    assert_eq!(f.text(), INPUT);
    fs::create_dir(f.config.ancestors().nth(3).unwrap().join("456")).unwrap();
    assert!(account_key(&f.home).is_err());
    assert!(f.edit(&[change(42, true)]).is_err());
}

#[test]
fn malformed_duplicate_and_linked_data_are_rejected() {
    let f = Fixture::new();
    for text in [
        INPUT.replace("\"\"", "{\"oops\""),
        INPUT.replace("\"\"", "\"\" \"LaunchOptions\" \"\""),
        INPUT.replace("\"42\"", "\"42\" {} \"42\""),
        INPUT.replace("\"42\"", "\"042\""),
        INPUT.replace("custom", "custom\0"),
    ] {
        fs::write(&f.config, &text).unwrap();
        assert!(f.edit(&[change(42, true)]).is_err());
        assert_eq!(f.text(), text);
    }
    fs::write(&f.config, INPUT).unwrap();
    fs::set_permissions(&f.config, fs::Permissions::from_mode(0o666)).unwrap();
    assert!(account_key(&f.home).is_err());
    fs::set_permissions(&f.config, fs::Permissions::from_mode(0o600)).unwrap();
    fs::hard_link(&f.config, f.home.join("link")).unwrap();
    assert!(account_key(&f.home).is_err());
    let f = Fixture::new();
    symlink(&f.config, f.config.with_file_name(STAGE)).unwrap();
    assert!(f.edit(&[change(42, true)]).is_err());
    assert_eq!(f.text(), INPUT);
}

#[test]
fn failed_verification_restores_only_our_own_write() {
    for concurrent in [false, true] {
        let f = Fixture::new();
        let dir = Directory::open(&f.home).unwrap();
        let original = Snapshot::read(&dir, CONFIG).unwrap();
        let checked = Cell::new(false);
        let updated = plan(INPUT, &[change(42, true)]).unwrap();
        let result = commit(&dir, &original, updated, || {
            if checked.replace(true) {
                if concurrent {
                    fs::write(&f.config, "external edit").unwrap();
                }
                return Err(CHANGED.into());
            }
            Ok(())
        });
        assert!(result.is_err());
        assert!(checked.get());
        assert_eq!(f.text(), if concurrent { "external edit" } else { INPUT });
        assert_eq!(fs::read_to_string(dir.path(BACKUP)).unwrap(), INPUT);
    }
}

#[test]
fn preflight_rejects_unsafe_backup_and_interrupted_transaction() {
    for name in [BACKUP, STAGE] {
        let f = Fixture::new();
        let other = f.config.with_file_name(name);
        symlink(&f.config, &other).unwrap();
        assert!(apply(&f.home, "123", &[change(42, true)], None).is_err());
        assert!(other.is_symlink());
        assert_eq!(f.text(), INPUT);
    }
}

#[test]
fn concurrent_replacement_before_exchange_is_preserved() {
    let f = Fixture::new();
    let dir = Directory::open(&f.home).unwrap();
    let original = Snapshot::read(&dir, CONFIG).unwrap();
    let updated = plan(INPUT, &[change(42, true)]).unwrap();
    let replacement = f.config.with_file_name("replacement");
    fs::write(&replacement, INPUT).unwrap();
    let inode = fs::metadata(&replacement).unwrap().ino();
    assert!(
        commit(&dir, &original, updated, || {
            fs::rename(&replacement, &f.config).unwrap();
            Ok(())
        })
        .is_err()
    );
    assert_eq!(fs::metadata(&f.config).unwrap().ino(), inode);
    assert_eq!(f.text(), INPUT);
    assert!(!dir.path(STAGE).exists());
}

#[test]
fn competing_edit_and_replaced_account_block_writes() {
    let f = Fixture::new();
    let dir = Directory::open(&f.home).unwrap();
    dir.handle.try_lock().unwrap();
    assert!(f.edit(&[change(42, true)]).is_err());
    assert!(!dir.path(BACKUP).exists());
    drop(dir);

    let account = f.config.ancestors().nth(2).unwrap();
    let other = account.with_file_name("456");
    fs::rename(account, &other).unwrap();
    assert_eq!(account_key(&f.home).unwrap(), "456");
    assert!(f.edit(&[change(42, true)]).is_err());
    assert_eq!(
        fs::read_to_string(other.join("config/localconfig.vdf")).unwrap(),
        INPUT
    );
}

#[test]
fn flatpak_alias_is_never_an_edit_destination() {
    let f = Fixture::new();
    let native = f.home.join(".local/share/Steam");
    let sandbox = f
        .home
        .join(".var/app/com.valvesoftware.Steam/.local/share/Steam");
    fs::create_dir_all(sandbox.parent().unwrap()).unwrap();
    fs::rename(&native, &sandbox).unwrap();
    symlink(&sandbox, &native).unwrap();
    assert!(f.edit(&[change(42, true)]).is_err());
    assert_eq!(f.text(), INPUT);
    let relocated = f.home.join("sandbox");
    fs::rename(f.home.join(".var/app"), &relocated).unwrap();
    symlink(&relocated, f.home.join(".var/app")).unwrap();
    assert!(f.edit(&[change(42, true)]).is_err());
    assert_eq!(f.text(), INPUT);
}

#[test]
fn reminder_rejects_configuration_directives() {
    let fixture = Fixture::new();
    assert!(verified_document(&fixture.home).is_ok());
    for directive in ["#base", "#include"] {
        let ambiguous = INPUT.replace(
            r#""42" {"#,
            &format!(r#""42" {{ {directive} "external.vdf" "#),
        );
        fs::write(&fixture.config, ambiguous).unwrap();
        assert!(verified_document(&fixture.home).is_err());
    }
}

#[test]
fn finished_edit_releases_lock_even_with_an_inherited_descriptor() {
    let f = Fixture::new();
    let inherited;
    {
        let dir = Directory::open(&f.home).unwrap();
        let _edit = dir.lock_edit().unwrap();
        // A fork before exec keeps the same open file description.
        inherited = dir.handle.try_clone().unwrap();
        assert!(f.edit(&[change(42, true)]).is_err());
        assert_eq!(f.text(), INPUT);
    }
    f.edit(&[change(42, true)]).unwrap();
    drop(inherited);
}
