use super::{CHANGED, Change, Reason, document, locate, plan, running};
use crate::steam_discovery::MAX_VDF_BYTES;
use nix::fcntl::{RenameFlags, renameat2};
use std::fs::{self, File, Metadata, OpenOptions};
use std::io::{Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};

const CONFIG: &str = "localconfig.vdf";
const STAGE: &str = ".redunar-localconfig.pending";
const BACKUP: &str = ".redunar-localconfig.bak";
const SAVE_FAILED: &str = "Could not save Steam’s Launch Options safely.";
const RECOVERY: &str = "Steam’s configuration changed during the update. Check localconfig.vdf and the Redunar backup before trying again.";

fn same(left: &Metadata, right: &Metadata) -> bool {
    left.dev() == right.dev() && left.ino() == right.ino()
}

fn safe(metadata: &Metadata, uid: u32) -> bool {
    metadata.uid() == uid && metadata.mode() & 0o022 == 0
}

struct Directory {
    key: String,
    uid: u32,
    handle: File,
}

struct EditLock<'a>(&'a File);

impl Drop for EditLock<'_> {
    fn drop(&mut self) {
        // A child between fork and exec can still hold this file description.
        // Release the lock at transaction end, including on early returns.
        let _ = self.0.unlock();
    }
}

impl Directory {
    fn lock_edit(&self) -> Result<EditLock<'_>, String> {
        self.handle.try_lock().map_err(|_| CHANGED)?;
        Ok(EditLock(&self.handle))
    }

    fn open(home: &Path) -> Result<Self, String> {
        let (key, path) = locate(home)?;
        let uid = fs::metadata("/proc/self").map_err(|_| CHANGED)?.uid();
        let base = home.canonicalize().map_err(|_| CHANGED)?;
        let parent = path.parent().ok_or(CHANGED)?;
        // Walk from the canonical home using pinned parents. Steam's root
        // alias has already been resolved by native_steam_roots.
        let mut handle = open_directory(&base, uid)?;
        for component in parent.strip_prefix(&base).map_err(|_| CHANGED)? {
            handle = open_directory(&pinned(&handle).join(component), uid)?;
        }
        Ok(Self { key, uid, handle })
    }

    fn path(&self, name: &str) -> PathBuf {
        pinned(&self.handle).join(name)
    }

    fn check(&self, home: &Path) -> Result<(), String> {
        let current = Self::open(home)?;
        if self.key != current.key
            || !same(
                &self.handle.metadata().map_err(|_| CHANGED)?,
                &current.handle.metadata().map_err(|_| CHANGED)?,
            )
        {
            return Err(CHANGED.into());
        }
        Ok(())
    }

    fn sync(&self) -> Result<(), String> {
        self.handle.sync_all().map_err(|_| SAVE_FAILED.into())
    }

    fn exchange(&self) -> Result<(), String> {
        let fd = Some(self.handle.as_raw_fd());
        renameat2(fd, CONFIG, fd, STAGE, RenameFlags::RENAME_EXCHANGE)
            .map_err(|_| SAVE_FAILED.into())
    }
}

fn pinned(file: &File) -> PathBuf {
    PathBuf::from(format!("/proc/self/fd/{}", file.as_raw_fd()))
}

fn open_directory(path: &Path, uid: u32) -> Result<File, String> {
    let dir = File::options()
        .read(true)
        .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
        .open(path)
        .map_err(|_| CHANGED)?;
    if !safe(&dir.metadata().map_err(|_| CHANGED)?, uid) {
        return Err(Reason::SteamDataUnsafe.to_string());
    }
    Ok(dir)
}

struct Snapshot {
    file: File,
    text: String,
}

impl Snapshot {
    fn read(dir: &Directory, name: &str) -> Result<Self, String> {
        let path = dir.path(name);
        let before =
            fs::symlink_metadata(&path).map_err(|_| Reason::ConfigurationUnreadable.to_string())?;
        if !before.is_file()
            || before.nlink() != 1
            || !safe(&before, dir.uid)
            || before.mode() & 0o600 != 0o600
            || (name == BACKUP && before.mode() & 0o077 != 0)
        {
            return Err(Reason::ConfigurationUnsafe.to_string());
        }
        let file = File::options()
            .read(true)
            .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
            .open(path)
            .map_err(|_| CHANGED)?;
        let opened = file.metadata().map_err(|_| CHANGED)?;
        if opened.len() > MAX_VDF_BYTES {
            return Err(Reason::ConfigurationTooLarge.to_string());
        }
        if !same(&before, &opened) {
            return Err(CHANGED.into());
        }
        let mut text = String::new();
        (&file)
            .take(MAX_VDF_BYTES + 1)
            .read_to_string(&mut text)
            .map_err(|_| Reason::ConfigurationUnreadable.to_string())?;
        let after = file.metadata().map_err(|_| CHANGED)?;
        if text.len() as u64 != before.len()
            || before.ctime() != after.ctime()
            || before.ctime_nsec() != after.ctime_nsec()
        {
            return Err(CHANGED.into());
        }
        Ok(Self { file, text })
    }

    fn matches(&self, dir: &Directory, name: &str) -> Result<(), String> {
        let current = Self::read(dir, name)?;
        if self.text != current.text
            || !same(
                &self.file.metadata().map_err(|_| CHANGED)?,
                &current.file.metadata().map_err(|_| CHANGED)?,
            )
        {
            return Err(CHANGED.into());
        }
        Ok(())
    }
}

pub(super) fn account_key(home: &Path) -> Result<String, String> {
    verified_document(home).map(|(key, _)| key)
}

// A reminder and a write must agree on which account and syntax are safe.
pub(super) fn verified_document(home: &Path) -> Result<(String, super::VdfObject), String> {
    let dir = Directory::open(home)?;
    let snapshot = Snapshot::read(&dir, CONFIG)?;
    let doc = document(&snapshot.text)?;
    dir.check(home)?;
    snapshot.matches(&dir, CONFIG)?;
    Ok((dir.key, doc))
}

pub(super) fn apply(
    home: &Path,
    account: &str,
    changes: &[Change],
    proc_root: Option<&Path>,
) -> Result<(), String> {
    let dir = Directory::open(home)?;
    if dir.key != account {
        return Err(CHANGED.into());
    }
    let _edit = proc_root.map(|_| dir.lock_edit()).transpose()?;
    let original = Snapshot::read(&dir, CONFIG)?;
    let updated = plan(&original.text, changes)?;
    check_destination(&dir)?;
    dir.check(home)?;
    original.matches(&dir, CONFIG)?;
    let Some(proc_root) = proc_root else {
        return Ok(());
    };
    let stopped = || {
        if running(proc_root)? {
            return Err("Close Steam before changing Launch Options.".to_owned());
        }
        Ok(())
    };
    stopped()?;
    if changes.is_empty() {
        return Ok(());
    }
    commit(&dir, &original, updated, || {
        stopped()?;
        dir.check(home)
    })
}

fn stage(dir: &Directory, text: &str) -> Result<File, String> {
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(dir.path(STAGE))
        .map_err(|_| SAVE_FAILED)?;
    if file
        .write_all(text.as_bytes())
        .and_then(|()| file.sync_all())
        .is_err()
    {
        discard(dir, &file)?;
        return Err(SAVE_FAILED.into());
    }
    Ok(file)
}

fn discard(dir: &Directory, file: &File) -> Result<(), String> {
    let path = dir.path(STAGE);
    if !same(
        &file.metadata().map_err(|_| RECOVERY)?,
        &fs::symlink_metadata(&path).map_err(|_| RECOVERY)?,
    ) {
        return Err(RECOVERY.into());
    }
    fs::remove_file(path).map_err(|_| RECOVERY)?;
    dir.sync().map_err(|_| RECOVERY.to_owned())
}

fn check_destination(dir: &Directory) -> Result<(), String> {
    // A previous interrupted exchange may have left the only copy of a
    // concurrent edit here. Never reuse or remove an unknown pending file.
    match fs::symlink_metadata(dir.path(STAGE)) {
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
        _ => return Err(RECOVERY.into()),
    }
    if dir.handle.metadata().map_err(|_| SAVE_FAILED)?.mode() & 0o300 != 0o300 {
        return Err(SAVE_FAILED.into());
    }
    match fs::symlink_metadata(dir.path(BACKUP)) {
        Ok(meta)
            if meta.is_file()
                && meta.nlink() == 1
                && meta.uid() == dir.uid
                && meta.mode() & 0o777 == 0o600 => {}
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
        _ => return Err(SAVE_FAILED.into()),
    }
    Ok(())
}

fn backup(dir: &Directory, original: &Snapshot) -> Result<Snapshot, String> {
    check_destination(dir)?;
    let path = dir.path(BACKUP);
    let copy = Snapshot {
        file: stage(dir, &original.text)?,
        text: original.text.clone(),
    };
    if copy.matches(dir, STAGE).is_err() || fs::rename(dir.path(STAGE), path).is_err() {
        discard(dir, &copy.file)?;
        return Err(SAVE_FAILED.into());
    }
    dir.sync()?;
    copy.matches(dir, BACKUP)?;
    Ok(copy)
}

fn commit(
    dir: &Directory,
    original: &Snapshot,
    updated: String,
    check: impl Fn() -> Result<(), String>,
) -> Result<(), String> {
    let saved = backup(dir, original)?;
    let next = Snapshot {
        file: stage(dir, &updated)?,
        text: updated,
    };
    let install = || {
        check()?;
        saved.matches(dir, BACKUP)?;
        next.matches(dir, STAGE)?;
        original.matches(dir, CONFIG)?;
        dir.exchange()
    };
    if let Err(error) = install() {
        discard(dir, &next.file)?;
        return Err(error);
    }

    // Exchange keeps the actual displaced file, even if another writer
    // replaced it between the last comparison and the syscall.
    let verify = || {
        dir.sync()?;
        check()?;
        saved.matches(dir, BACKUP)?;
        original.matches(dir, STAGE)?;
        next.matches(dir, CONFIG)
    };
    if let Err(error) = verify() {
        // Preserve the displaced version if a writer won the race just
        // before exchange. Refuse to install a link or an unsafe file.
        let displaced = Snapshot::read(dir, STAGE).map_err(|_| RECOVERY)?;
        next.matches(dir, CONFIG).map_err(|_| RECOVERY)?;
        dir.exchange().map_err(|_| RECOVERY)?;
        dir.sync().map_err(|_| RECOVERY)?;
        next.matches(dir, STAGE).map_err(|_| RECOVERY)?;
        discard(dir, &next.file)?;
        displaced.matches(dir, CONFIG).map_err(|_| RECOVERY)?;
        return Err(error);
    }
    discard(dir, &original.file)?;
    Ok(())
}

#[cfg(test)]
mod tests;
