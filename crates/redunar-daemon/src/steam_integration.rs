//! Keep deferred changes bound to both the local profile and the Steam account.
//! Never persist executable commands or accept launch text from a caller.
use crate::{CaptureSessionConfig, RedunarService, SteamAppId, game_catalog};
use redunar_core::{GameMatchRule, GameRecord};
use redunar_platform::{
    edit_steam_options, preflight_steam_options, steam_config_key, steam_running,
};
use std::{
    collections::BTreeMap,
    fs::OpenOptions,
    io::Read,
    os::unix::fs::{MetadataExt, OpenOptionsExt},
    path::Path,
};

const INVALID: &str = "Steam setup could not be read. Check the saved queue.";
const CHANGED: &str = "Steam or the game changed. Review Steam integration before trying again.";
const MAX: usize = 512;
const LIMIT: u64 = 32768;
type Entries = BTreeMap<u64, (u32, bool)>;

#[derive(Default, Debug, PartialEq)]
pub struct Queue {
    account: String,
    entries: Entries,
}
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Timing {
    Now,
    OnExit,
    Restart,
    Cancel,
}

impl Queue {
    pub fn pending(&self) -> impl Iterator<Item = (u64, u32, bool)> + '_ {
        self.entries
            .iter()
            .map(|(&id, &(app, enable))| (id, app, enable))
    }
    fn parse(value: &str) -> Result<Self, String> {
        if value.is_empty() {
            return Ok(Self::default());
        }
        let mut lines = value.lines();
        let account = lines
            .next()
            .and_then(|line| line.strip_prefix("1 "))
            .filter(|v| v.parse::<u32>().is_ok_and(|n| n > 0) && !v.starts_with('0'))
            .ok_or(INVALID)?;
        let mut entries = Entries::new();
        for line in lines {
            let mut fields = line.split(' ');
            let id = fields
                .next()
                .and_then(|v| v.parse::<u64>().ok())
                .filter(|v| *v != 0)
                .ok_or(INVALID)?;
            let app = fields
                .next()
                .and_then(|v| v.parse::<u32>().ok())
                .filter(|v| *v != 0)
                .ok_or(INVALID)?;
            let enable = match fields.next() {
                Some("on") => true,
                Some("off") => false,
                _ => return Err(INVALID.into()),
            };
            if fields.next().is_some()
                || entries.insert(id, (app, enable)).is_some()
                || entries.len() > MAX
            {
                return Err(INVALID.into());
            }
        }
        if entries.is_empty() {
            return Err(INVALID.into());
        }
        Ok(Self {
            account: account.into(),
            entries,
        })
    }
    fn save(&self, path: &Path) -> Result<(), String> {
        use std::fmt::Write;
        let mut data = String::new();
        if !self.entries.is_empty() {
            writeln!(data, "1 {}", self.account).map_err(|_| INVALID)?;
            for (id, app, enable) in self.pending() {
                writeln!(data, "{id} {app} {}", if enable { "on" } else { "off" })
                    .map_err(|_| INVALID)?;
            }
            if data.len() as u64 > LIMIT || Self::parse(&data)? != *self {
                return Err(INVALID.into());
            }
        }
        game_catalog::atomic_write(path, data.as_bytes())
            .map_err(|_| "Could not save pending Steam changes.".into())
    }
    fn load(path: &Path) -> Result<Self, String> {
        let file = match OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
            .open(path)
        {
            Ok(f) => f,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Self::default()),
            Err(_) => return Err(INVALID.into()),
        };
        let owner = std::fs::metadata("/proc/self").map_err(|_| INVALID)?.uid();
        if !file.metadata().is_ok_and(|m| {
            m.is_file()
                && m.len() <= LIMIT
                && m.uid() == owner
                && m.nlink() == 1
                && m.mode() & 0o777 == 0o600
        }) {
            return Err(INVALID.into());
        }
        let mut data = String::new();
        file.take(LIMIT + 1)
            .read_to_string(&mut data)
            .map_err(|_| INVALID)?;
        if data.len() as u64 > LIMIT {
            return Err(INVALID.into());
        }
        Self::parse(&data)
    }
}

/// Catalog imports canonicalize the executable, including distribution symlinks.
#[must_use]
pub fn native_launcher(path: &Path) -> bool {
    launcher_matches(path, Path::new("/usr/bin/steam"))
}

fn launcher_matches(path: &Path, launcher: &Path) -> bool {
    path == launcher
        || launcher
            .canonicalize()
            .is_ok_and(|resolved| resolved == path)
}

fn resolve(games: &[GameRecord], id: u64, app: u32) -> Result<SteamAppId, String> {
    let mut matching = games
        .iter()
        .filter(|g| g.match_rules.contains(&GameMatchRule::SteamAppId(app)));
    let game = matching.next().ok_or(CHANGED)?;
    let args = &game.launch.arguments;
    if matching.next().is_some()
        || game.id.get() != id
        || !native_launcher(&game.launch.executable)
        || args.len() < 2
        || args[0] != "-applaunch"
        || args[1] != app.to_string().as_str()
        || game
            .match_rules
            .iter()
            .filter(|r| matches!(r, GameMatchRule::SteamAppId(_)))
            .count()
            != 1
    {
        return Err(
            "Select an unambiguous native Steam game with its original launch command.".into(),
        );
    }
    SteamAppId::new(app).ok_or_else(|| CHANGED.into())
}

impl RedunarService {
    /// # Errors
    /// Returns an error if the bounded queue cannot be read safely.
    pub fn steam_queue(&self) -> Result<Queue, String> {
        Queue::load(&self.state_directory.join("steam-pending"))
    }

    /// Saved app state. A missing boolean means the user has custom options.
    /// # Errors
    /// Requires a packaged wrapper and readable Steam data.
    pub fn saved_steam_options(&self) -> Result<Vec<(u32, Option<bool>)>, String> {
        let config = CaptureSessionConfig::for_current_build()
            .map_err(|_| "Steam setup is unavailable in this build.")?;
        let games = self.load_game_catalog().map_err(|_| CHANGED)?.games;
        let mut expected = Vec::new();
        for game in &games {
            if let Some(app) = game.match_rules.iter().find_map(|r| match r {
                GameMatchRule::SteamAppId(id) => SteamAppId::new(*id),
                _ => None,
            }) {
                expected.push((app, config.wrapper_options(app)?));
            }
        }
        redunar_platform::steam_saved_options(&expected)
    }

    fn options(&self, entries: &Entries) -> Result<Vec<(SteamAppId, String, bool)>, String> {
        let games = self.load_game_catalog().map_err(|_| CHANGED)?.games;
        let config = CaptureSessionConfig::for_current_build()
            .map_err(|_| "Steam setup is unavailable in this build.")?;
        entries
            .iter()
            .map(|(&id, &(app, enable))| {
                let app = resolve(&games, id, app)?;
                Ok((app, config.wrapper_options(app)?, enable))
            })
            .collect()
    }

    /// The host serializes edits, including deferred work, with catalog changes.
    /// # Errors
    /// Rejects stale identities, unsafe configuration and conflicting requests.
    pub fn change_steam(
        &self,
        requested: &[(u64, u32, bool)],
        timing: Timing,
    ) -> Result<bool, String> {
        if self.is_read_only() || requested.is_empty() || requested.len() > MAX {
            return Err("Select between 1 and 512 games in the active Redunar window.".into());
        }
        let mut queue = self.steam_queue()?;
        let path = self.state_directory.join("steam-pending");
        let mut entries = Entries::new();
        for &(id, app, on) in requested {
            if entries.insert(id, (app, on)).is_some() {
                return Err(CHANGED.into());
            }
            if timing == Timing::Cancel {
                if queue.entries.remove(&id) != Some((app, on)) {
                    return Err(CHANGED.into());
                }
            } else if queue.entries.contains_key(&id) {
                return Err("Cancel the pending change first.".into());
            }
        }
        if timing == Timing::Cancel {
            queue.save(&path)?;
            return Ok(false);
        }
        let account = steam_config_key()?;
        let changes = self.options(&entries)?;
        preflight_steam_options(&account, &changes)?;
        if steam_running()? {
            match timing {
                Timing::OnExit => {
                    if !queue.entries.is_empty() && queue.account != account {
                        return Err(CHANGED.into());
                    }
                    queue.account = account;
                    queue.entries.extend(entries);
                    queue.save(&path)?;
                    return Ok(true);
                }
                Timing::Restart => {
                    // A requested restart is also the next client exit for any
                    // previously deferred games. Validate them as one batch.
                    if !queue.entries.is_empty() {
                        if queue.account != account {
                            return Err(CHANGED.into());
                        }
                        queue.entries.extend(entries);
                        let combined = self.options(&queue.entries)?;
                        preflight_steam_options(&account, &combined)?;
                        return restart_client(|| {
                            edit_steam_options(&account, &combined)?;
                            Queue::default().save(&path)
                        });
                    }
                    return restart_client(|| edit_steam_options(&account, &changes));
                }
                _ => return Err("Steam is running. Choose when to apply these changes.".into()),
            }
        }
        edit_steam_options(&account, &changes)?;
        Ok(false)
    }

    /// # Errors
    /// Keeps the batch available for review if revalidation or writing fails.
    pub fn apply_pending_steam(&self) -> Result<bool, String> {
        if self.is_read_only() {
            return Ok(false);
        }
        let queue = self.steam_queue()?;
        if queue.entries.is_empty() {
            return Ok(false);
        }
        if steam_running()? {
            return Ok(true);
        }
        edit_steam_options(&queue.account, &self.options(&queue.entries)?)?;
        Queue::default().save(&self.state_directory.join("steam-pending"))?;
        Ok(false)
    }
}

fn restart_client(edit: impl FnOnce() -> Result<(), String>) -> Result<bool, String> {
    use std::{
        process::{Command, Stdio},
        thread,
        time::{Duration, Instant},
    };
    let home = crate::absolute_home_directory().ok_or(CHANGED)?;
    let launch = |shutdown: bool| {
        let mut command = Command::new("/usr/bin/steam");
        if shutdown {
            command.arg("-shutdown");
        }
        let mut child = command
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|_| "Could not start the Steam client command.")?;
        let (sender, launcher_status) = std::sync::mpsc::channel();
        thread::spawn(move || {
            let _ = sender.send(child.wait().is_ok_and(|status| status.success()));
        });
        if !shutdown {
            // Launchers may exit after handing off to Steam or stay alive.
            // A successful spawn alone does not confirm the client returned.
            let start = Instant::now();
            loop {
                thread::sleep(Duration::from_millis(500));
                if launcher_status.try_recv() == Ok(false) {
                    return Err("Steam failed to start.".into());
                }
                if verify_client(&home, Path::new("/proc"), false).is_ok() {
                    break;
                }
                if start.elapsed() >= Duration::from_secs(15) {
                    return Err("Could not confirm Steam restarted.".into());
                }
            }
        }
        Ok::<(), String>(())
    };
    // A Flatpak client can have the same process name. Only ask the
    // native launcher to shut down its own running client.
    verify_client(&home, Path::new("/proc"), true)?;
    restart_sequence(
        launch,
        || {
            let start = Instant::now();
            loop {
                thread::sleep(Duration::from_millis(500));
                if !steam_running()? {
                    return Ok(());
                }
                if start.elapsed() >= Duration::from_secs(45) {
                    return Err("Steam did not close in time. No changes were applied.".into());
                }
            }
        },
        edit,
    )
}

const INCONCLUSIVE: &str = "Redunar couldn’t check for running games. Close Steam manually or choose When Steam closes in Manage Steam integration.";

fn check_game_markers(process: &Path, uid: u32) -> Result<(), String> {
    const MAX_ENV: u64 = 2 * 1024 * 1024;
    let mut bytes = Vec::new();
    if std::fs::File::open(process.join("environ"))
        .and_then(|file| file.take(MAX_ENV + 1).read_to_end(&mut bytes))
        .is_err()
    {
        if inactive_or_session_service(process, uid) {
            return Ok(());
        }
        return Err(INCONCLUSIVE.into());
    }
    if bytes.len() as u64 > MAX_ENV {
        return Err(INCONCLUSIVE.into());
    }
    for entry in bytes.split(|byte| *byte == 0) {
        let Some(index) = entry.iter().position(|byte| *byte == b'=') else {
            continue;
        };
        let (key, value) = (&entry[..index], &entry[index + 1..]);
        if matches!(
            key,
            b"SteamAppId"
                | b"SteamGameId"
                | b"SteamOverlayGameId"
                | b"STEAM_COMPAT_APP_ID"
                | b"STEAM_COMPAT_DATA_PATH"
        ) && !value.is_empty()
            && value != b"0"
        {
            return Err("Close running Steam games or apply changes when Steam closes.".into());
        }
    }
    Ok(())
}

// A zombie has no environment. The user manager and credential agent can
// deny access even to their owner. Require both the exact systemd unit and
// process name before exempting those services from an unreadable environment.
fn inactive_or_session_service(process: &Path, uid: u32) -> bool {
    let Ok(stat) = std::fs::read(process.join("stat")) else {
        return false;
    };
    if stat
        .rsplit(|b| *b == b')')
        .next()
        .is_some_and(|s| s.starts_with(b" Z "))
    {
        return true;
    }
    let Ok(unit) = std::fs::read_to_string(process.join("cgroup")) else {
        return false;
    };
    let prefix = format!("0::/user.slice/user-{uid}.slice/user@{uid}.service/");
    let name = std::fs::read_to_string(process.join("comm"));
    matches!(
        (unit.strip_prefix(&prefix), name.as_deref()),
        (Some("init.scope\n"), Ok("systemd\n" | "(sd-pam)\n"))
            | (Some("app.slice/ssh-agent.service\n"), Ok("ssh-agent\n"))
    )
}

// Steam can keep its launcher alive above the runtime client. A shared
// executable alone cannot distinguish that pair from independent clients.
fn runtime_pair(home: &Path, proc_root: &Path, uid: u32, a: &Path, b: &Path) -> Option<()> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(home.join(".steam/steam.pid"))
        .ok()?;
    let meta = file.metadata().ok()?;
    if !meta.is_file() || meta.uid() != uid || meta.len() > 16 {
        return None;
    }
    let mut pid = String::new();
    file.take(17).read_to_string(&mut pid).ok()?;
    let mut current = proc_root.join(pid.trim().parse::<u32>().ok()?.to_string());
    let launcher = if current == a {
        b
    } else if current == b {
        a
    } else {
        return None;
    };
    let client = current.join("exe").metadata().ok()?;
    let parent = launcher.join("exe").metadata().ok()?;
    if (client.dev(), client.ino()) != (parent.dev(), parent.ino()) {
        return None;
    }
    // Runtime wrappers can sit between the two processes. Bound the walk
    // and reject missing or cross-user links during startup or shutdown.
    for _ in 0..16 {
        if current.metadata().ok()?.uid() != uid {
            return None;
        }
        let status = std::fs::read_to_string(current.join("status")).ok()?;
        let parent_id = status
            .lines()
            .find_map(|line| line.strip_prefix("PPid:"))?
            .trim()
            .parse::<u32>()
            .ok()?;
        if parent_id <= 1 {
            return None;
        }
        current = proc_root.join(parent_id.to_string());
        if current == launcher {
            return Some(());
        }
    }
    None
}

fn verify_client(home: &Path, proc_root: &Path, before_shutdown: bool) -> Result<(), String> {
    let roots = [home.join(".steam/steam"), home.join(".local/share/Steam")]
        .into_iter()
        .filter_map(|path| path.canonicalize().ok())
        .collect::<Vec<_>>();
    let uid = proc_root
        .join("self")
        .metadata()
        .map_err(|_| CHANGED)?
        .uid();
    let mut clients = Vec::new();
    for (index, entry) in std::fs::read_dir(proc_root)
        .map_err(|_| CHANGED)?
        .enumerate()
    {
        if index >= 32768 {
            return Err(CHANGED.into());
        }
        let process = entry.map_err(|_| CHANGED)?.path();
        if !process
            .file_name()
            .is_some_and(|name| name.as_encoded_bytes().iter().all(u8::is_ascii_digit))
        {
            continue;
        }
        let meta = match process.metadata() {
            Ok(meta) => meta,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
            Err(_) => return Err(CHANGED.into()),
        };
        if meta.uid() != uid {
            continue;
        }
        // Discovery can skip a truncated environment. Shutdown needs positive
        // evidence that no other process carries a Steam game marker.
        if before_shutdown && let Err(error) = check_game_markers(&process, uid) {
            if process.try_exists().unwrap_or(true) {
                return Err(error);
            }
            continue;
        }
        let Ok(exe) = std::fs::read_link(process.join("exe")) else {
            continue;
        };
        if exe.file_name().is_none_or(|name| name != "steam") {
            continue;
        }
        if clients.len() == 2
            || !roots.iter().any(|root| exe.starts_with(root))
            || process
                .join("root/.flatpak-info")
                .try_exists()
                .unwrap_or(true)
        {
            return Err("Cannot verify the native Steam client. Close Steam manually.".into());
        }
        clients.push(process);
    }
    match clients.as_slice() {
        [] => Err("Cannot verify Steam’s process. Close Steam manually.".into()),
        [_] => Ok(()),
        [a, b] if runtime_pair(home, proc_root, uid, a, b).is_some() => Ok(()),
        _ => Err("Cannot verify the native Steam client. Close Steam manually.".into()),
    }
}

fn restart_sequence(
    launch: impl Fn(bool) -> Result<(), String>,
    wait: impl FnOnce() -> Result<(), String>,
    edit: impl FnOnce() -> Result<(), String>,
) -> Result<bool, String> {
    launch(true)?;
    wait()?;
    // Even a rejected edit must return the client to the user.
    let result = edit();
    if launch(false).is_err() {
        return Err(if result.is_ok() {
            "Changes saved. Reopen Steam manually."
        } else {
            "Check launch options and reopen Steam manually."
        }
        .into());
    }
    result.map(|()| false)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn native_runtime_pair_requires_one_process_tree() {
        use std::{fs, os::unix::fs::symlink};
        let root = std::env::temp_dir().join(format!("redunar-pair-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let steam = root.join(".steam/steam/steamrt64");
        fs::create_dir_all(&steam).unwrap();
        fs::write(steam.join("steam"), []).unwrap();
        symlink(root.join("300"), root.join("self")).unwrap();
        let pid_file = root.join(".steam/steam.pid");
        fs::write(&pid_file, "100\n").unwrap();
        for (pid, parent) in [(300, 1), (200, 300), (100, 200)] {
            let process = root.join(pid.to_string());
            fs::create_dir(&process).unwrap();
            fs::write(process.join("status"), format!("PPid:\t{parent}\n")).unwrap();
            fs::write(process.join("environ"), []).unwrap();
            if pid != 200 {
                symlink(steam.join("steam"), process.join("exe")).unwrap();
            }
        }
        let verify = |shutdown| verify_client(&root, &root, shutdown);
        verify(true).unwrap();
        verify(false).unwrap();
        fs::remove_file(&pid_file).unwrap();
        assert!(verify(true).is_err());
        for value in ["", "not a pid", "999", "1000000000000000000"] {
            fs::write(&pid_file, value).unwrap();
            assert!(verify(true).is_err());
        }
        fs::write(&pid_file, "100").unwrap();
        let other = steam.parent().unwrap().join("steam");
        fs::write(&other, []).unwrap();
        fs::remove_file(root.join("300/exe")).unwrap();
        symlink(&other, root.join("300/exe")).unwrap();
        assert!(verify(true).is_err());
        fs::remove_file(root.join("300/exe")).unwrap();
        symlink(steam.join("steam"), root.join("300/exe")).unwrap();
        verify(true).unwrap();
        symlink(steam.join("steam"), root.join("200/exe")).unwrap();
        assert!(verify(true).is_err());
        fs::remove_file(root.join("200/exe")).unwrap();
        verify(true).unwrap();
        fs::write(root.join("200/environ"), b"SteamAppId=42\0").unwrap();
        assert!(verify(true).unwrap_err().contains("running Steam games"));
        fs::write(root.join("200/environ"), []).unwrap();
        fs::write(&pid_file, "300").unwrap();
        assert!(verify(true).is_err());
        fs::write(&pid_file, "100").unwrap();
        for parent in [1, 100, 999] {
            fs::write(root.join("200/status"), format!("PPid:\t{parent}\n")).unwrap();
            assert!(verify(false).is_err());
        }
        fs::write(root.join("200/status"), "PPid:\t300\n").unwrap();
        fs::create_dir(root.join("100/root")).unwrap();
        fs::write(root.join("100/root/.flatpak-info"), []).unwrap();
        assert!(verify(true).is_err());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn launcher_alias_and_shutdown_guards() {
        use std::{fs, os::unix::fs::symlink};
        let root = std::env::temp_dir().join(format!("redunar-guard-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let executable = root.join("bin_steam.sh");
        let alias = root.join("steam");
        fs::write(&executable, []).unwrap();
        symlink(&executable, &alias).unwrap();
        assert!(launcher_matches(&executable, &alias));
        assert!(!launcher_matches(&root.join("flatpak"), &alias));
        let uid = root.metadata().unwrap().uid();
        assert!(check_game_markers(&root, uid).is_err());
        let env = root.join("environ");
        fs::write(&env, b"SteamAppId=0\0STEAM_COMPAT_APP_ID=42\0").unwrap();
        assert!(check_game_markers(&root, uid).is_err());
        fs::write(&env, b"SteamAppId=0\0SteamOverlayGameId=42\0").unwrap();
        assert!(check_game_markers(&root, uid).is_err());
        let mut bytes = vec![0; 65537];
        bytes.extend_from_slice(b"SteamGameId=42\0");
        fs::write(&env, bytes).unwrap();
        assert!(check_game_markers(&root, uid).is_err());
        fs::write(&env, b"SteamAppId=0\0").unwrap();
        assert!(check_game_markers(&root, uid).is_ok());
        let client = root.join(".local/share/Steam");
        fs::create_dir_all(&client).unwrap();
        let process = root.join("123");
        fs::create_dir(&process).unwrap();
        symlink(&process, root.join("self")).unwrap();
        symlink(client.join("bin_steam.sh"), process.join("exe")).unwrap();
        assert!(verify_client(&root, &root, false).is_err());
        fs::remove_file(process.join("exe")).unwrap();
        symlink(client.join("steam"), process.join("exe")).unwrap();
        assert!(verify_client(&root, &root, false).is_ok());
        fs::write(process.join("environ"), []).unwrap();
        let other = root.join("456");
        fs::create_dir(&other).unwrap();
        let user = format!("0::/user.slice/user-{uid}.slice/user@{uid}.service");
        fs::write(other.join("stat"), "456 (old) Z 1").unwrap();
        assert!(verify_client(&root, &root, true).is_ok());
        fs::write(other.join("stat"), "456 (old) Z ) S 1").unwrap();
        assert!(verify_client(&root, &root, true).is_err());
        for (name, unit) in [
            ("systemd", "init.scope"),
            ("(sd-pam)", "init.scope"),
            ("ssh-agent", "app.slice/ssh-agent.service"),
        ] {
            fs::write(other.join("comm"), format!("{name}\n")).unwrap();
            fs::write(other.join("cgroup"), format!("{user}/{unit}\n")).unwrap();
            assert!(verify_client(&root, &root, true).is_ok());
            fs::write(other.join("cgroup"), format!("{user}/{unit}/game\n")).unwrap();
            assert!(verify_client(&root, &root, true).is_err());
        }
        fs::write(
            other.join("cgroup"),
            format!("{user}/app.slice/ssh-agent.service\n"),
        )
        .unwrap();
        fs::write(other.join("environ"), b"SteamGameId=42\0").unwrap();
        assert!(verify_client(&root, &root, true).is_err());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn restart_requires_exit_and_reopens_after_edit_conflict() {
        let calls = std::cell::RefCell::new(Vec::new());
        let client = |shutdown| {
            calls.borrow_mut().push(shutdown);
            Ok(())
        };
        assert!(
            restart_sequence(
                client,
                || Err("still running".into()),
                || panic!("must not edit")
            )
            .is_err()
        );
        assert_eq!(calls.take(), [true]);
        assert!(restart_sequence(client, || Ok(()), || Err("conflict".into())).is_err());
        assert_eq!(calls.take(), [true, false]);
        let failed = restart_sequence(
            |shutdown| {
                if shutdown {
                    Ok(())
                } else {
                    Err("failed".into())
                }
            },
            || Ok(()),
            || Ok(()),
        );
        assert_eq!(failed.unwrap_err(), "Changes saved. Reopen Steam manually.");
        assert_eq!(restart_sequence(client, || Ok(()), || Ok(())), Ok(false));
        assert_eq!(calls.take(), [true, false]);
    }

    #[test]
    fn rejects_partial_or_duplicate_intent() {
        for value in [
            "1 123\n",
            "1 123\n1 42 on\n1 42 off",
            "1 123\n0 42 on",
            "1 123\n1 42 command",
            "1 123\n1 0 on",
        ] {
            assert!(Queue::parse(value).is_err());
        }
    }
    #[test]
    fn queue_round_trip_and_cancel() {
        let dir = std::env::temp_dir().join(format!("redunar-queue-{}", std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        let service = RedunarService::with_state_directory(&dir);
        let path = dir.join("steam-pending");
        let queue = Queue::parse("1 123\n1 42 on\n2 43 off").unwrap();
        queue.save(&path).unwrap();
        assert_eq!(service.steam_queue().unwrap(), queue);
        assert!(
            service
                .change_steam(&[(1, 43, true)], Timing::Cancel)
                .is_err()
        );
        assert_eq!(service.steam_queue().unwrap(), queue);
        service
            .change_steam(&[(1, 42, true), (2, 43, false)], Timing::Cancel)
            .unwrap();
        assert_eq!(service.steam_queue().unwrap(), Queue::default());
        std::fs::hard_link(&path, dir.join("other")).unwrap();
        assert!(service.steam_queue().is_err());
        std::fs::remove_dir_all(dir).unwrap();
    }
}
