//! Durable automatic names. The counter is independent of the clip inventory;
//! deleting or renaming the newest clip must never release its number.
use super::{
    CLIP_PREFIX, MAX_DIRECTORY_ENTRIES, ReplayClipStore, ReplayStoreError, commit_temporary,
    create_temporary, io_error, is_owned_clip_name, named_export, store_operation, sync_directory,
    validate_store,
};
use std::{
    ffi::OsStr,
    fs::{self, File, OpenOptions, TryLockError},
    io::{self, Read, Write},
    os::unix::fs::{MetadataExt, OpenOptionsExt},
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

const COUNTER: &str = ".redunar-clip-sequence-v1";
const LOCK: &str = ".redunar-clip-sequence-v1.lock";
const HEADER: &str = "redunar-clip-sequence-v1";
const MAX_COUNTER_BYTES: u64 = 64;

impl ReplayClipStore {
    /// Enable readable automatic names using an optional known game name.
    /// Timestamp identities remain in inode-bound metadata for older readers.
    #[must_use]
    pub fn with_readable_names(mut self, game_name: Option<&str>) -> Self {
        self.name_prefix = Some(prefix(game_name));
        self
    }

    /// Suggest the next automatic stem without reserving or consuming it.
    /// The final name is allocated again when the clip is committed.
    ///
    /// # Errors
    /// Returns an error for unsafe, corrupt, busy or exhausted naming state.
    pub fn suggested_clip_name(&self) -> Result<String, ReplayStoreError> {
        let _operation = store_operation();
        validate_store(&self.directory)?;
        let _lock = sequence_lock(&self.directory)?;
        let number = next_number(&self.directory)?;
        Ok(format!(
            "{}{number:03}",
            self.name_prefix.as_deref().unwrap_or(CLIP_PREFIX)
        ))
    }

    pub(super) fn commit_generated(
        &self,
        temporary: &Path,
        extension: &str,
        file: &File,
    ) -> Result<(PathBuf, String), ReplayStoreError> {
        let Some(prefix) = &self.name_prefix else {
            // Low-level callers retain the legacy naming API. Production
            // recordings and exports explicitly enable readable names.
            let path = commit_temporary(&self.directory, temporary, extension)?;
            let identity = path.file_name().unwrap().to_string_lossy().into_owned();
            return Ok((path, identity));
        };
        let _lock = sequence_lock(&self.directory)?;
        for _ in 0..32 {
            let number = next_number(&self.directory)?;
            persist_number(&self.directory, number)?;
            let name = format!("{prefix}{number:03}.{extension}");
            // Reserve durably before publication. Interrupted saves can leave
            // gaps; a published or deleted number can never be reused.
            let identity = named_export::legacy_identity(extension)?;
            match named_export::commit_named(&self.directory, temporary, &name, &identity, file) {
                Ok(path) => return Ok((path, identity)),
                Err(_)
                    if fs::symlink_metadata(self.directory.join(&name)).is_ok()
                        && temporary.is_file() => {}
                Err(error) => return Err(error),
            }
        }
        Err(ReplayStoreError::new(
            "Could not allocate an unused clip filename",
        ))
    }
}

fn prefix(game_name: Option<&str>) -> String {
    let mut slug = String::new();
    for c in game_name
        .unwrap_or_default()
        .chars()
        .flat_map(char::to_lowercase)
    {
        if c.is_alphanumeric() {
            if slug.len() + c.len_utf8() > 80 {
                break;
            }
            slug.push(c);
        } else if !slug.is_empty() && !slug.ends_with('-') && slug.len() < 80 {
            slug.push('-');
        }
    }
    let slug = slug.trim_end_matches('-');
    if slug.is_empty() {
        return CLIP_PREFIX.to_owned();
    }
    // Entirely numeric titles must not resemble the legacy timestamp grammar.
    let numeric = slug.bytes().all(|b| b.is_ascii_digit() || b == b'-');
    format!("{CLIP_PREFIX}{}{slug}-", if numeric { "game-" } else { "" })
}

fn checked_file(directory: &Path, name: &str, write: bool) -> io::Result<File> {
    let file = OpenOptions::new()
        .read(true)
        .write(write)
        .create(write)
        .truncate(false)
        .mode(0o600)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(directory.join(name))?;
    let metadata = file.metadata()?;
    if !metadata.is_file()
        || metadata.nlink() != 1
        || metadata.uid() != fs::metadata(directory)?.uid()
        || metadata.mode() & 0o077 != 0
        || metadata.len() > MAX_COUNTER_BYTES
    {
        return Err(io::Error::other("Clip numbering state is unsafe"));
    }
    Ok(file)
}

fn sequence_lock(directory: &Path) -> Result<File, ReplayStoreError> {
    let file = checked_file(directory, LOCK, true)
        .map_err(|e| io_error("could not open clip numbering lock", &e))?;
    let started = Instant::now();
    loop {
        match file.try_lock() {
            Ok(()) => return Ok(file),
            Err(TryLockError::WouldBlock) if started.elapsed() < Duration::from_secs(2) => {
                std::thread::sleep(Duration::from_millis(10));
            }
            Err(TryLockError::WouldBlock) => {
                return Err(ReplayStoreError::new("Clip naming is busy. Try again."));
            }
            Err(TryLockError::Error(e)) => {
                return Err(io_error("could not lock clip numbering", &e));
            }
        }
    }
}

fn read_number(directory: &Path) -> Result<u64, ReplayStoreError> {
    let file = match checked_file(directory, COUNTER, false) {
        Ok(file) => file,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(0),
        Err(e) => return Err(io_error("could not read clip numbering", &e)),
    };
    let mut text = String::new();
    file.take(MAX_COUNTER_BYTES + 1)
        .read_to_string(&mut text)
        .map_err(|e| io_error("could not read clip numbering", &e))?;
    let invalid = || {
        ReplayStoreError::new(
            "Clip numbering is invalid. Existing recordings have not been changed.",
        )
    };
    let mut lines = text.lines();
    if text.len() as u64 > MAX_COUNTER_BYTES || lines.next() != Some(HEADER) {
        return Err(invalid());
    }
    let value = lines.next().ok_or_else(invalid)?;
    if value.is_empty() || !value.bytes().all(|b| b.is_ascii_digit()) || lines.next().is_some() {
        return Err(invalid());
    }
    value.parse().map_err(|_| invalid())
}

fn readable_number(name: &str) -> Option<u64> {
    let rest = name.strip_prefix(CLIP_PREFIX)?;
    let stem = rest
        .strip_suffix(".mp4")
        .or_else(|| rest.strip_suffix(".mkv"))?;
    if stem.split('-').count() == 3 && is_owned_clip_name(OsStr::new(name)) {
        return None;
    }
    let number = stem.rsplit('-').next()?;
    if number.len() < 3 || !number.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    number.parse().ok()
}

fn next_number(directory: &Path) -> Result<u64, ReplayStoreError> {
    let mut highest = read_number(directory)?;
    // Include both formats, trash, and occupied look-alike names. This seeds
    // older stores and avoids collisions without claiming ownership of files.
    for (index, entry) in fs::read_dir(directory)
        .map_err(|e| io_error("could not inspect clip numbers", &e))?
        .enumerate()
    {
        if index >= MAX_DIRECTORY_ENTRIES {
            return Err(ReplayStoreError::new(
                "replay store contains too many directory entries",
            ));
        }
        let entry = entry.map_err(|e| io_error("could not inspect clip numbers", &e))?;
        if let Some(number) = entry.file_name().to_str().and_then(readable_number) {
            highest = highest.max(number);
        }
    }
    highest
        .checked_add(1)
        .ok_or_else(|| ReplayStoreError::new("Clip numbering is exhausted"))
}

fn persist_number(directory: &Path, number: u64) -> Result<(), ReplayStoreError> {
    let (temporary, mut file) = create_temporary(directory)?;
    let result = (|| {
        write!(file, "{HEADER}\n{number}\n")?;
        file.sync_all()?;
        fs::rename(&temporary, directory.join(COUNTER))?;
        sync_directory(directory)
    })();
    drop(file);
    let _ = fs::remove_file(temporary);
    result.map_err(|e| io_error("could not persist clip numbering", &e))
}

#[cfg(test)]
#[path = "naming_tests.rs"]
mod tests;
