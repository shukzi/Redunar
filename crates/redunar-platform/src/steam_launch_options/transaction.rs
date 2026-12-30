use super::{
    MAX_EXPECTED_LAUNCH_OPTIONS_BYTES, SteamLaunchOptionsReason as Reason, SteamProcessState,
    account_configurations, launch_apps, launch_options_value, native_steam_roots,
    steam_process_state, vdf_reason,
};
use crate::SteamAppId;
use crate::steam_discovery::{VdfObject, parse_editable_vdf};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

mod storage;

type Change = (SteamAppId, String, bool);
const INVALID: &str = "Steam’s Launch Options are missing, malformed or ambiguous.";
const CHANGED: &str = "The Steam account or configuration changed. Check Steam setup again.";

fn home() -> Result<PathBuf, String> {
    std::env::var_os("HOME")
        .map(PathBuf::from)
        .ok_or_else(|| Reason::HomeDirectoryUnavailable.to_string())
}

/// Returns the native userdata account ID. Treat it as private account data.
///
/// # Errors
/// Requires one unambiguous account with a safe, readable configuration.
pub fn steam_config_key() -> Result<String, String> {
    storage::account_key(&home()?)
}

/// Checks for a Steam client owned by the current user.
///
/// # Errors
/// Returns an error if the process scan is inconclusive.
pub fn steam_running() -> Result<bool, String> {
    running(Path::new("/proc"))
}

fn running(proc_root: &Path) -> Result<bool, String> {
    steam_process_state(proc_root)
        .map(|state| state == SteamProcessState::Running)
        .map_err(|reason| reason.to_string())
}

/// Checks a batch against the saved configuration, even while Steam is open.
///
/// # Errors
/// Rejects unsafe, ambiguous or stale data and conflicts with existing options.
pub fn preflight_steam_options(account: &str, changes: &[Change]) -> Result<(), String> {
    storage::apply(&home()?, account, changes, None)
}

/// Applies a batch of app IDs, exact wrapper commands and enable flags.
///
/// # Errors
/// Requires Steam to be closed and all preflight checks to pass. Reports
/// conflicts and failures to save, verify or restore the configuration.
pub fn edit_steam_options(account: &str, changes: &[Change]) -> Result<(), String> {
    storage::apply(&home()?, account, changes, Some(Path::new("/proc")))
}

fn locate(home: &Path) -> Result<(String, PathBuf), String> {
    let roots = native_steam_roots(home).map_err(|reason| reason.to_string())?;
    let mut configs = Vec::new();
    for root in roots {
        configs.extend(account_configurations(&root).map_err(|reason| reason.to_string())?);
    }
    let [path] = configs.as_slice() else {
        return Err("Steam setup requires exactly one native Steam account.".into());
    };
    // Steam replaces localconfig.vdf on exit. Only the numeric userdata
    // directory identifies the account across those replacements.
    let id = path
        .ancestors()
        .nth(2)
        .and_then(Path::file_name)
        .and_then(|name| name.to_str())
        .ok_or(INVALID)?;
    if id.parse::<u32>().is_err() || id.starts_with('0') {
        return Err(INVALID.into());
    }
    Ok((id.into(), path.clone()))
}

fn validate_command(id: SteamAppId, expected: &str) -> Result<(), String> {
    let suffix = format!(" --app-id {} -- %command%", id.get());
    let path = expected.strip_suffix(&suffix).unwrap_or_default();
    if expected.len() > MAX_EXPECTED_LAUNCH_OPTIONS_BYTES
        || !path.starts_with('/')
        || !path.ends_with("/redunar-steam-launch")
        || !path.bytes().all(|byte| {
            byte.is_ascii_alphanumeric() || matches!(byte, b'/' | b'.' | b'_' | b'-' | b'+')
        })
    {
        return Err(Reason::ExpectedValueInvalid.to_string());
    }
    Ok(())
}

fn document(text: &str) -> Result<VdfObject, String> {
    if text.contains('\0') {
        return Err(INVALID.into());
    }
    let doc = parse_editable_vdf(text).map_err(|error| vdf_reason(error).to_string())?;
    launch_apps(&doc).map_err(|()| INVALID)?.ok_or(INVALID)?;
    Ok(doc)
}

fn plan(text: &str, changes: &[Change]) -> Result<String, String> {
    if changes.len() > 512 {
        return Err("Steam setup supports up to 512 changes at once.".into());
    }
    let doc = document(text)?;
    let apps = launch_apps(&doc).map_err(|()| INVALID)?.ok_or(INVALID)?;
    let mut seen = BTreeSet::new();
    let mut edits = Vec::new();

    for (id, expected, enable) in changes {
        validate_command(*id, expected)?;
        if !seen.insert(id.get()) {
            return Err("A game appears more than once in the Steam setup request.".into());
        }
        let key = id.get().to_string();
        let app = apps.editable_app(id.get()).map_err(|()| INVALID)?;
        let option = app
            .map(|app| app.unique_text_entry("LaunchOptions"))
            .transpose()
            .map_err(|()| INVALID)?
            .flatten();
        if *enable {
            let pair = format!(r#" "LaunchOptions" "{expected}" "#);
            let edit = match (app, option) {
                (None, _) => (apps.end..apps.end, format!(r#" "{key}" {{{pair}}} "#)),
                (Some(app), None) => (app.end..app.end, pair),
                (_, Some(entry)) if entry.value.is_empty() => {
                    (entry.value_span.clone(), format!(r#""{expected}""#))
                }
                _ => return Err("Steam already has Launch Options for this game.".into()),
            };
            edits.push(edit);
        } else {
            let entry = option
                .filter(|entry| entry.value == *expected)
                .ok_or("Steam’s Launch Options no longer match the Redunar command.")?;
            edits.push((entry.key_span.clone(), String::new()));
            edits.push((entry.value_span.clone(), String::new()));
        }
    }
    edits.sort_by_key(|(span, _)| span.start);
    let mut output = String::new();
    let mut cursor = 0;
    for (span, replacement) in edits {
        output.push_str(&text[cursor..span.start]);
        output.push_str(&replacement);
        cursor = span.end;
    }
    output.push_str(&text[cursor..]);
    let updated = document(&output)?;
    for (id, expected, enable) in changes {
        if launch_options_value(&updated, *id).map_err(|()| INVALID)?
            != enable.then_some(expected.as_str())
        {
            return Err(INVALID.into());
        }
    }
    Ok(output)
}

/// Classify a batch from one saved snapshot. Never expose custom command text.
///
/// # Errors
/// Requires one readable account and unambiguous app records.
pub fn steam_saved_options(
    expected: &[(SteamAppId, String)],
) -> Result<Vec<(u32, Option<bool>)>, String> {
    let (_, path) = locate(&home()?)?;
    let doc = crate::steam_discovery::read_vdf(&path)
        .map_err(|e| vdf_reason(e).to_string())?
        .ok_or(INVALID)?;
    let apps = launch_apps(&doc).map_err(|()| INVALID)?.ok_or(INVALID)?;
    expected
        .iter()
        .map(|(app, command)| {
            let entry = apps.editable_app(app.get()).map_err(|()| INVALID)?;
            let value = entry
                .map(|e| e.unique_text("LaunchOptions"))
                .transpose()
                .map_err(|()| INVALID)?
                .flatten();
            let state = match value {
                None | Some("") => Some(false),
                Some(v) if v == command => Some(true),
                _ => None,
            };
            Ok((app.get(), state))
        })
        .collect()
}
