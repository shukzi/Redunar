use redunar_daemon::{MonitorHandle, RedunarService};
use serde::Serialize;
use std::sync::{Mutex, OnceLock};

// The production service owns its runtime. Creating one per command would lose
// session identity and start competing replay-control servers on every poll.
static SERVICE: OnceLock<Mutex<Option<RedunarService>>> = OnceLock::new();
pub fn initialize() -> Result<(), String> {
    let service = RedunarService::for_tauri().map_err(|_| {
        "Redunar could not safely acquire backend ownership. Check the state directory permissions."
    })?;
    SERVICE
        .set(Mutex::new(Some(service)))
        .map_err(|_| "Backend already initialized".to_owned())
}
pub fn service() -> RedunarService {
    SERVICE
        .get()
        .expect("backend ownership acquired before use")
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .as_ref()
        .expect("backend is available until shutdown")
        .clone()
}
pub(crate) fn cancel_microphone_test() {
    let service = SERVICE
        .get()
        .and_then(|slot| slot.lock().ok()?.as_ref().cloned());
    let Some(service) = service else {
        return;
    };
    let Some(id) = service.microphone_test_id() else {
        return;
    };
    // Reaping a capture helper may wait for bounded discovery. Keep that
    // work off GTK's input thread; identity guards protect a newer test.
    tauri::async_runtime::spawn_blocking(move || service.stop_microphone_test(id));
}

pub fn shutdown() {
    if let Some(slot) = SERVICE.get() {
        let service = slot
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .take();
        drop(service); // Join replay control and remove only this instance's socket.
    }
}

pub fn retry_ownership() -> Result<bool, String> {
    let next = RedunarService::for_tauri()
        .map_err(|_| "Redunar could not safely reacquire backend ownership".to_owned())?;
    if next.is_read_only() {
        return Ok(false);
    }
    *SERVICE
        .get()
        .expect("initialized")
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner) = Some(next);
    Ok(true)
}

pub struct Monitor(pub Mutex<MonitorHandle>);
#[derive(Serialize)]
pub struct HardwareStatus {
    revision: u64,
    cpu_model: Option<String>,
    cpu_temperature_celsius: Option<f64>,
    cpu_utilization_percent: Option<f64>,
    gpu_model: Option<String>,
    gpu_temperature_celsius: Option<f64>,
    gpu_utilization_percent: Option<f64>,
    gpu_clock_mhz: Option<f64>,
    vram_used_bytes: Option<u64>,
    vram_total_bytes: Option<u64>,
    ram_used_bytes: Option<u64>,
    ram_total_bytes: Option<u64>,
    available: bool,
    read_only: bool,
    diagnostic_log_status: &'static str,
}
#[tauri::command]
pub fn daemon_status(monitor: tauri::State<'_, Monitor>) -> Result<HardwareStatus, String> {
    let snapshot = monitor
        .0
        .lock()
        .map_err(|_| "Monitor is unavailable")?
        .snapshot();
    let hardware = snapshot.hardware.as_deref();
    let gpu = hardware.and_then(|s| s.gpus.first());
    Ok(HardwareStatus {
        revision: snapshot.revision,
        read_only: other_owner(),
        diagnostic_log_status: redunar_daemon::diagnostic_log::status().code(),
        cpu_model: hardware.map(|s| s.cpu.model.clone()),
        cpu_temperature_celsius: hardware.and_then(|s| s.cpu.temperature_celsius),
        cpu_utilization_percent: hardware.and_then(|s| s.cpu.utilization_percent),
        gpu_model: gpu.map(|g| g.model.clone()),
        gpu_temperature_celsius: gpu.and_then(|g| g.temperature_celsius),
        gpu_utilization_percent: gpu.and_then(|g| g.utilization_percent),
        gpu_clock_mhz: gpu.and_then(|g| g.clock_mhz),
        vram_used_bytes: gpu.and_then(|g| g.vram_used_bytes),
        vram_total_bytes: gpu.and_then(|g| g.vram_total_bytes),
        ram_used_bytes: hardware.and_then(|s| s.memory.map(|m| m.used_bytes)),
        ram_total_bytes: hardware.and_then(|s| s.memory.map(|m| m.total_bytes)),
        available: hardware.is_some() && snapshot.diagnostics.telemetry_error.is_none(),
    })
}

// A second process must remain read-only while the production app owns the
// control socket, preserving the active session's settings lock.
pub fn other_owner() -> bool {
    service().is_read_only()
}
pub fn ensure_write_access() -> Result<(), String> {
    if other_owner() {
        Err("Another Redunar app owns the backend session. Close it, then reopen this app before editing saved data.".into())
    } else {
        Ok(())
    }
}
