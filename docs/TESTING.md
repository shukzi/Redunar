# Testing guide

Use the repository's validation entry points and keep ordinary tests isolated.
A test result applies to its exact source, build, package, hardware, driver,
desktop session, and state directory. A build is not an installation, and a
synthetic pass is not real-game acceptance.

## Validation entry points

Run from the repository root:

```sh
tools/validate.sh quick
tools/validate.sh full
tools/validate.sh release
```

`quick` runs formatting, syntax, frontend and workspace checks. `full` adds
Rust tests and strict Clippy. `release` adds compatibility builds and package
release gates. These commands also validate the Tauri workspace. A root-only
Cargo check does not cover it.

Each mode checks the [frontend size budgets](PERFORMANCE.md#automated-regression-checks)
after building the UI. To inspect the totals separately, run
`npm --prefix output/tauri-redunar run build` followed by
`python3 tools/check-ui-size.py`. Missing or empty output for any required
type fails the check. The Node suite covers startup and background polling.
The Rust tests in `full` and `release` check overlay refresh rates and
Replay memory limits using synthetic inputs.

The Python tooling suite tests the release checks for obsolete helper
messages, installer placeholders and RPM exclusions with local fixtures.
A forbidden match or a search error must stop qualification. These tests
run without building packages. Fixtures also reject a stale native lockfile
and a replacement package with recalculated checksums. The release gate
builds all five packages, checks the installer and verifies the unsigned
[release candidate](RELEASING.md#qualify-before-publication) when preparing a tag.

Focused checks include:

```sh
npm --prefix output/tauri-redunar run lint
npm --prefix output/tauri-redunar run check
node --test output/tauri-redunar/tests/*.test.mjs
cargo test --locked --offline --manifest-path output/tauri-redunar/src-tauri/Cargo.toml --all-targets --target-dir .redunar-build/checks/tauri
cargo clippy --locked --offline --manifest-path output/tauri-redunar/src-tauri/Cargo.toml --all-targets --target-dir .redunar-build/checks/tauri -- -D warnings
tools/check-tauri-release.sh
```

The frontend `check` script runs ESLint, the Node tests and the production
build. All three validation modes run ESLint on JavaScript modules under
`ui/` (`.js` and `.mjs`), excluding generated `ui/dist/` files. The recommended
rules flag problems such as undefined names, duplicate keys and unreachable
code. Warnings fail validation. Inline comments cannot disable rules.

ESLint records existing findings by file and rule in
`output/tauri-redunar/eslint-suppressions.json`. A higher count fails the
check. When fixing a finding, run
`npm --prefix output/tauri-redunar run lint -- --prune-suppressions`
and review the reduced counts. A replacement finding can leave the count
unchanged, so review edits to affected lines and avoid increasing the baseline.

Use the package-specific checks in `tools/`, `packaging/`, and
`output/tauri-redunar/` when the change affects those inputs.

The Python fixtures exercise frontend builds in Git checkouts and exported
source trees. The compatibility-builder fixture also runs the UI wrapper with
the exported manifest. These checks cover provenance and build isolation;
package qualification still requires the real compatibility container.

Opt-in synthetic overlay CPU measurements use isolated file fixtures and native
render preparation without a game or graphics driver:

```sh
cargo test --locked --offline --release -p redunar-platform cached_cpu_sampling_latency --target-dir .redunar-build/checks/root -- --ignored --nocapture
cargo test --locked --offline --release -p redunar-capture-vulkan -p redunar-capture-opengl cpu_latency --target-dir .redunar-build/checks/root -- --ignored --nocapture
```

These measurements do not establish live-game overhead or hardware sampling
latency. Run them separately from ordinary validation to avoid timing contention.

## Weekly maintenance

[Weekly maintenance](../.github/workflows/maintenance.yml) runs on Mondays at
04:17 UTC and supports manual dispatch. The advisory job checks both Rust
workspaces and the frontend. Two separate runners exercise all three WebKit
groups and the performance probes. Reports from the extended jobs remain
available for 30 days. Review failures against the recorded source revision.

Run the performance probes from a bootstrapped checkout with no other builds
or benchmarks running. Use `python3 tools/test-performance.py latency` for optimized
CPU sampling, helper IPC and both overlay measurements. Use
`python3 tools/test-performance.py endurance` for the paced 15-minute replay test
with storage stalls. Omit the argument to run both. Each probe must run
exactly once. The status log records the last stage, elapsed time and exit
status. Logs and source manifests go to
`.redunar-build/reports/performance/`. Compare latency on the same host
under similar load. Hosted timings are diagnostic and do not establish
[performance targets](PERFORMANCE.md).

Full and release validation compare the names, reasons and counts of ignored
Rust tests against [the inventory](../tools/ignored-tests.txt). When adding or
changing an exclusion, explain the prerequisite in the Rust attribute and
update the inventory in the same change. Record the execution path as
`integration`, `latency`, `endurance` or `host`. Review the runner selection
alongside the inventory. CPU sampling appears in the library and helper
binary. The latency runner measures the shared implementation once.
Host-specific Steam and Vulkan capture tests still require separate fixtures.

## Dependency checks

The [advisory checks](../SECURITY.md#dependency-advisories) run during CI setup.
They require network access and remain separate from the offline validation
commands. To repeat them with network access, use the tool versions in
[CI setup](../.github/actions/setup/action.yml) and run
`python3 tools/check-advisories.py` from the repository root. Cargo-deny
fetches advisory data. npm sends dependency names and versions to the
configured registry. The command does not apply updates.

The offline Python suite checks known affected versions, the vendored GLib
patch and scanner failure handling. Fixture results do not establish the
current advisory status of the locked packages.

## Integration checks

After `tools/validate.sh full` finishes, run the same integration checks as
**Validate source** in the same checkout.

```sh
python3 tools/test-integration.py
```

The runner selects eight ignored Rust tests by exact name. Four exercise
Unix socket permissions, cleanup, producer failure, descriptor transfer and
Replay release routing. Three use FFprobe to identify H.264 and Opus streams
in synthetic MP4 and Matroska files. Each selected test must run and pass.
The eighth creates the overlay blend pipeline with Mesa Lavapipe. This checks
pipeline creation on a software Vulkan device. Hardware capture still needs
separate testing.

Use an environment with filesystem Unix sockets, FFprobe, libopus and Mesa
Lavapipe (`mesa-vulkan-drivers` on Ubuntu). The runner looks for
`lvp_icd.x86_64.json` or `lvp_icd.json` in `/usr/share/vulkan/icd.d`.
Set `REDUNAR_LVP_DIR` to the directory containing the manifest for an isolated
installation. If neither manifest exists, integration validation fails.

The WebKit stage checks startup and History loading, per-game settings,
Replay inventory recovery and decoded playback against the production build
with synthetic native commands. To check prerequisites or rerun that stage
alone, use the Python interpreter with the system GTK bindings.

```sh
python3 tools/test-ui.py --integration --preflight
python3 tools/test-ui.py --integration
```

These suites need the [WebKit prerequisites](#ui-and-webkit-checks), Python
GI Cairo bindings for screenshots and FFmpeg with libx264. Missing prerequisites,
missing check results and failed tests block validation. The workflow retains
the WebKit reports with the validation logs. Other WebKit suites, native GPU
probes, live games and the paced Replay endurance test run separately.

## Test layers

### Unit and service fixtures

Use fake `/proc`, `/sys`, sensor, GPU, audio, process, socket, and package data.
Cover valid and missing readings, malformed input, stale results, duplicate
requests, cancellation, timeouts, device loss, ownership conflicts, restart,
and cleanup failure. Private fixture state must remain outside user recordings
and installed application state.

The Tauri `frame_privacy` tests send synthetic frame batches through a private
capture socket and reopen the saved History journal. They cover inherited
settings, per-game overrides, changes during play and a failed write followed
by a retry. The fixtures simulate Replay availability without encoding video.

The daemon’s `workspace_recovery` tests stop a child process between settings
writes, retry an interrupted restore and check that a damaged record leaves
the original files intact.

CPU power checks cover bounded protocol parsing, delayed and partial replies,
stale data, disconnects, retry limits, and helper rate limiting. Run the ignored
`cpu_power_ipc_latency` platform test in release mode for socket overhead. Native
package acceptance must verify helper mode 0755, policy mode 0644, root ownership,
active-session authorization, rejected arguments, real readings, and helper exit
on disconnect. Fresh-install and upgrade payloads must include both files.

### UI and WebKit checks

Run the production UI build and relevant Node/WebKit fixtures for UI changes.
Verify native scroll behavior, focus, keyboard operation, reduced motion, draft
preservation, polling, overlay settings, playback controls, and unavailable
states. Inspect the effective stylesheet order and the actual built resources.
Do not use synthetic values as native measurements.

The `replay-inventory` suite checks same-name replacements, read-only imports,
session shortcuts and recovery after a storage warning. Rust fixtures inject
a free-space shortage into disk and RAM saves and verify that recording
continues until space returns.

The `game-profile` WebKit suite checks per-setting inheritance, saved and cleared
shortcuts, Global-only controls, microphone drafts, Save/Discard, and responsive
layout against the built production frontend. It checks direct editing of inherited
values, keyboard navigation in Switch game and the confirmation, discard and
save paths for a profile reset. The `motion` suite
checks launch option expansion, reversal and reduced motion in launch settings.
The `ui-polish` suite clicks and drags the game list scrollbar with private X
input. The `workspace` suite compares the Steam banners and checks the launch
option after a retry. Service tests separately cover
catalog persistence, effective bindings, and the completed-session status timer.
These fixtures do not qualify real-game capture or desktop shortcut delivery.

The UI suite runner lists tests and prerequisites without launching them:

```sh
python3 tools/test-ui.py --list
```

Build the frontend, then run the required groups or named suites:

```sh
npm --prefix output/tauri-redunar run build
python3 tools/test-ui.py --preflight --group generic --group media
python3 tools/test-ui.py --group generic --group media
python3 tools/test-ui.py --group pointer
python3 tools/test-ui.py --suite overlay-metrics --suite player-updates
```

Generic and media groups use a private Broadway display. Media checks also need
FFmpeg, FFprobe and WebKit codecs. Trusted-pointer tests use a private Xvfb
server and never fall back to the host display. Suites that capture screenshots
require Python GI Cairo bindings. The runner creates private
configuration, cache and runtime directories for each suite. It does not install
dependencies, contact an update service, open a microphone or launch the app.

The build records its working-source and asset hashes in
`.redunar-build/ui-build.json`. The runner rejects stale source or changed
assets, holds the checkout's validation lock, and bounds each suite's runtime.
Results and screenshots go to a unique `.redunar-build/reports/ui/` directory.
Results distinguish passed, failed, blocked and unselected tests. Exit 1 reports
failure; exit 2 reports blocked prerequisites. A blocked group is not a pass.
Each suite must exit successfully and record at least one named check.
The runner saves suite outcomes before it rechecks the source and build.
A `null` value for `source_unchanged` or `assets_unchanged` means verification
did not finish. The run cannot pass without both comparisons.
The report distinguishes a suite exit status from a terminating signal,
a deadline and an interruption of the runner. An exit status of 143 alone
does not identify the sender or prove that the suite received a signal.
Native capture probes remain separate opt-in commands.

The `steam-integration` suite checks the Library menu, per-game drafts,
rescan, deferred setup, cancellation and restart failure with a simulated
client. Rust fixtures exercise the saved queue and VDF transaction with
private configuration files. These checks do not restart a real Steam client.

Shared WebKit suites use an explicit `WebviewFixture` context. Imports start no
window or server. Each context owns its artifacts, callback deadlines and
cleanup. The synthetic native handler map rejects unexpected commands and
malformed arguments. Unexpected commands fail the suite even when the UI catches
the rejection. Scenario-specific commands must have explicit handlers.

Generic WebKit fixtures support X11 or a private GTK Broadway display. When no
monitor is attached, Broadway uses a process-local DPI setting and leaves
desktop settings unchanged. The trusted pointer fixture still requires X11.
The `output/tauri-redunar/tests/layout-webview.py` fixture covers populated rails,
long History sessions, plot boundaries at wide and narrow window sizes, and
dialog overflow using the production stylesheet order.
The `output/tauri-redunar/tests/toasts-webview.py` fixture covers outlined
notification pills, replacement, foreground reading holds, background expiry,
focus restoration, dialog ownership, draft-bar clearance, and reduced motion.
The matching store tests use controlled clocks and delayed callbacks to cover
system sleep, clock changes, stale timers, bounded bursts, and disposal.
The `output/tauri-redunar/tests/interactions-webview.py` fixture covers native
scrollbar presses and drags, saved toggles, refresh feedback, and microphone
control availability. Platform pointer events are delivered only to its isolated
view; microphone test commands use synthetic responses.

### Capture and Replay checks

Run the finite native probes when the change affects capture, metrics, Replay,
encoding, audio, overlay, or cleanup:

```sh
tools/run-tauri-vulkan-session-acceptance.sh
tools/run-tauri-vulkan-replay-acceptance.sh
```

Check Vulkan and supported desktop OpenGL paths separately. Verify device and
driver identity, format and queue limits, external-memory synchronization,
encoder readiness, resize, device loss, backpressure, timestamp order, media
decodability, audio, and shutdown. OpenGL ES/EGL Replay and Flatpak capture
remain outside this acceptance path.

The daemon session fixtures cover failed initial Replay starts, fresh-frame
encoder recovery, status polling, repeated cleanup, failed acknowledgements and
worker panic. Audio startup is injected in these fixtures, so successful fake
video encoding does not open an audio device. The ignored
`paced_fifteen_minute_pipeline_survives_repeated_storage_stalls` test is the
paced synthetic endurance check. It reports retained duration, segment resyncs,
queue pressure and sampled process RSS:

```sh
TMPDIR=/tmp cargo test --locked --offline -p redunar-daemon paced_fifteen_minute_pipeline_survives_repeated_storage_stalls --target-dir .redunar-build/checks/root -- --ignored --nocapture
```

### Package and installed-runtime checks

Build the exact package affected by the change. Compare its executable,
sidecars, helpers, resources, permissions, signatures, and checksums with the
installed payload only after a separately authorized installation. Verify that a
fresh normal-user process loaded those exact files. Preserve recordings and
settings, and test update/downgrade compatibility with isolated fixtures.

### Real-game checks

Use [REAL-GAME-TESTING.md](REAL-GAME-TESTING.md) for native Steam runs. Record
the exact build, package, distribution, desktop session, GPU, driver, game,
mode, resolution, frame rate, audio backend, output duration, and cleanup. Check
launch, overlay, metrics, Replay save/playback, trim/export, audio, shortcuts,
window changes, exit, and relaunch when affected.

## Evidence

Keep current evidence concise and objective: scope, exact build or commit,
commands or run conditions, result, and limitations. Do not claim support from
detection alone. Keep dated implementation reports and private test notes out
of the public source tree. Release notes summarize only the release they
belong to.

## Safety boundaries

Do not run the UI or service as root. Do not install packages, restart the app,
launch a real game, change firmware, overclock hardware, or alter permanent
kernel policy as an incidental part of a build or read-only review. Do not
upload diagnostics or telemetry. Use literal process arguments and bounded
allowlists; never assemble shell commands from user input.
