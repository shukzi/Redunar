//! An undo record protects the two files changed by a Global settings save.
use super::{CATALOG_FILE, MAX_CATALOG_BYTES, atomic_write};
use crate::replay_preferences::{self, MAX_PREFERENCES_BYTES, PREFERENCES_FILE};
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};

const RECORD: &str = ".global-settings-v1.undo";
const HEADER: &str = "redunar-global-settings-v1";
const LIMIT: u64 = MAX_CATALOG_BYTES + MAX_PREFERENCES_BYTES + 64;

pub(crate) struct Journal {
    path: PathBuf,
    // Another process opening the same state must wait for the writer.
    directory: File,
}

impl Journal {
    fn lock(root: &Path) -> io::Result<Self> {
        let directory = File::open(root)?;
        directory.lock()?;
        Ok(Self {
            path: root.join(RECORD),
            directory,
        })
    }

    pub(crate) fn begin(root: &Path) -> Result<Self, String> {
        Self::prepare(root).map_err(|e| format!("Could not prepare settings recovery: {e}"))
    }

    fn prepare(root: &Path) -> io::Result<Self> {
        fs::create_dir_all(root)?;
        fs::set_permissions(root, fs::Permissions::from_mode(0o700))?;
        let journal = Self::lock(root)?;
        if journal.path.try_exists()? || journal.path.is_symlink() {
            return Err(io::Error::other("a previous save needs recovery"));
        }
        let catalog = read(&root.join(CATALOG_FILE), MAX_CATALOG_BYTES)?.unwrap_or_default();
        let preferences =
            read(&root.join(PREFERENCES_FILE), MAX_PREFERENCES_BYTES)?.unwrap_or_default();
        let record = format!(
            "{HEADER} {} {}\n{catalog}{preferences}",
            catalog.len(),
            preferences.len()
        );
        atomic_write(&journal.path, record.as_bytes())?;
        Ok(journal)
    }

    pub(crate) fn finish(self) -> Result<(), String> {
        fs::remove_file(self.path)
            .and_then(|()| self.directory.sync_all())
            .map_err(|e| {
                format!(
                    "Could not finish saving settings. Reload defaults to check the result. {e}"
                )
            })
    }
}

fn read(path: &Path, limit: u64) -> io::Result<Option<String>> {
    let file = match OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)
    {
        Ok(file) => file,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(e),
    };
    let meta = file.metadata()?;
    if !meta.is_file() || meta.nlink() != 1 || meta.len() == 0 || meta.len() > limit {
        return Err(io::Error::other("invalid settings file"));
    }
    let mut contents = String::new();
    if file.take(limit + 1).read_to_string(&mut contents)? as u64 != meta.len() {
        return Err(io::Error::other("settings changed during recovery"));
    }
    Ok(Some(contents))
}

// Zero length represents a first save. Preserve absence as well as file contents.
fn restore(path: &Path, previous: &str) -> io::Result<()> {
    if previous.is_empty() {
        match fs::remove_file(path) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(()),
            result => result,
        }
    } else {
        atomic_write(path, previous.as_bytes())
    }
}

fn decode(record: &str) -> Option<(&str, &str)> {
    let (header, body) = record.split_once('\n')?;
    let (prefix, lengths) = header.split_once(' ')?;
    let (first, second) = lengths.split_once(' ')?;
    let (catalog, prefs) = body.split_at_checked(first.parse().ok()?)?;
    if prefix != HEADER
        || prefs.len() != second.parse::<usize>().ok()?
        || catalog.len() as u64 > MAX_CATALOG_BYTES
        || prefs.len() as u64 > MAX_PREFERENCES_BYTES
        || (!catalog.is_empty() && super::parse(catalog).is_err())
        || (!prefs.is_empty() && replay_preferences::parse(prefs).is_err())
    {
        return None;
    }
    Some((catalog, prefs))
}

pub(crate) fn recover(root: &Path) -> Result<(), String> {
    let error = |e: io::Error| format!("Could not recover Global settings: {e}");
    match fs::symlink_metadata(root.join(RECORD)) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(()),
        Err(e) => return Err(error(e)),
        Ok(_) => {}
    }
    let journal = Journal::lock(root).map_err(error)?;
    let Some(record) = read(&journal.path, LIMIT).map_err(error)? else {
        return Ok(());
    };
    let (catalog, prefs) =
        decode(&record).ok_or("The Global settings recovery file is invalid.")?;
    // Keep the record until both restores are durable. A second interruption
    // can safely repeat either step.
    restore(&root.join(CATALOG_FILE), catalog).map_err(error)?;
    restore(&root.join(PREFERENCES_FILE), prefs).map_err(error)?;
    journal.directory.sync_all().map_err(error)?;
    journal.finish()
}
