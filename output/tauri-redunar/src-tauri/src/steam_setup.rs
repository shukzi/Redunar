//! Serialize client restarts and deferred writes with launch and catalog changes.
use crate::{backend, sessions::Sessions};
use redunar_daemon::steam_integration::Timing;
use serde::{Deserialize, Serialize};
use std::sync::{mpsc, Mutex, MutexGuard};
use std::thread::JoinHandle;
use std::time::Duration;
use tauri::Manager;

static ACCESS: Mutex<()> = Mutex::new(());
const BUSY: &str = "Steam setup is in progress. Try again when it finishes.";
pub fn access() -> Result<MutexGuard<'static, ()>, String> {
    ACCESS.try_lock().map_err(|_| BUSY.into())
}

pub struct Worker {
    wake: mpsc::Sender<bool>,
    thread: Mutex<Option<JoinHandle<()>>>,
}
static FAILURE: Mutex<Option<String>> = Mutex::new(None);

impl Worker {
    pub fn start() -> std::io::Result<Self> {
        let service = backend::service();
        let (wake, rx) = mpsc::channel();
        let thread = std::thread::Builder::new()
            .name("steam-setup".into())
            .spawn(move || {
                // Sleep indefinitely when there are no requests. Recheck on startup
                // because the user may have closed Steam while Redunar was away.
                let mut active = service
                    .steam_queue()
                    .map_or(true, |q| q.pending().next().is_some());
                loop {
                    if active {
                        // Do not contend with game launches during normal Steam play.
                        if service
                            .steam_queue()
                            .is_ok_and(|q| q.pending().next().is_none())
                        {
                            active = false;
                            *FAILURE.lock().unwrap() = None;
                        } else if !matches!(redunar_platform::steam_running(), Ok(true)) {
                            if let Ok(_guard) = access() {
                                let result = service.apply_pending_steam();
                                active = matches!(result, Ok(true));
                                *FAILURE
                                    .lock()
                                    .unwrap_or_else(std::sync::PoisonError::into_inner) =
                                    result.err();
                            }
                        }
                    }
                    if active {
                        match rx.recv_timeout(Duration::from_secs(5)) {
                            Ok(false) | Err(mpsc::RecvTimeoutError::Disconnected) => break,
                            _ => {}
                        }
                    } else if rx.recv() != Ok(true) {
                        break;
                    }
                    active = true;
                }
            })?;
        Ok(Self {
            wake,
            thread: Mutex::new(Some(thread)),
        })
    }
    pub fn shutdown(&self) {
        let _ = self.wake.send(false);
        if let Some(thread) = self.thread.lock().unwrap().take() {
            let _ = thread.join();
        }
    }
}

#[derive(Serialize, Deserialize)]
pub struct Change {
    game: String,
    app: u32,
    enable: bool,
}
#[derive(Serialize)]
pub struct State {
    running: Option<bool>,
    pending: Vec<Change>,
    saved: Vec<(u32, Option<bool>)>,
    error: Option<String>,
}
#[tauri::command]
pub async fn steam_integration_state() -> Result<State, String> {
    let service = backend::service();
    tauri::async_runtime::spawn_blocking(move || {
        let pending: Vec<Change> = service
            .steam_queue()?
            .pending()
            .map(|(game, app, enable)| Change {
                game: game.to_string(),
                app,
                enable,
            })
            .collect();
        // A successful combined restart can drain the queue while the worker sleeps.
        let mut error = if pending.is_empty() {
            None
        } else {
            FAILURE.lock().unwrap().clone()
        };
        let saved = service.saved_steam_options().unwrap_or_else(|reason| {
            error = Some(reason);
            Vec::new()
        });
        Ok(State {
            running: redunar_platform::steam_running().ok(),
            pending,
            saved,
            error,
        })
    })
    .await
    .map_err(|_| "Could not check Steam.")?
}

#[tauri::command]
pub async fn change_steam_integration(
    app: tauri::AppHandle,
    changes: Vec<Change>,
    when: String,
) -> Result<bool, String> {
    backend::ensure_write_access()?;
    let timing = match when.as_str() {
        "restart" => Timing::Restart,
        "closed" => Timing::OnExit,
        "now" => Timing::Now,
        "cancel" => Timing::Cancel,
        _ => return Err("Choose when to apply the Steam changes.".into()),
    };
    let service = backend::service();
    tauri::async_runtime::spawn_blocking(move || {
        let _guard = access()?;
        if timing == Timing::Restart
            && app
                .state::<Sessions>()
                .read(|engine| engine.launch_locked())
        {
            return Err("End the current session before restarting Steam.".into());
        }
        let requests = changes
            .into_iter()
            .map(|c| {
                Ok((
                    c.game.parse::<u64>().map_err(|_| "Invalid game ID")?,
                    c.app,
                    c.enable,
                ))
            })
            .collect::<Result<Vec<_>, String>>()?;
        let deferred = service.change_steam(&requests, timing)?;
        if deferred || timing == Timing::Cancel {
            // The worker will revalidate the revised batch on its next attempt.
            *FAILURE.lock().unwrap() = None;
            app.state::<Worker>()
                .wake
                .send(true)
                .map_err(|_| "Reopen Redunar to check pending changes.")?;
        }
        Ok(deferred)
    })
    .await
    .map_err(|_| "Could not finish Steam setup.")?
}
