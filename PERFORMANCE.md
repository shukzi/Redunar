# Runtime performance contract

Redunar measures game performance. Its own work must remain bounded, and it
must not claim an FPS improvement. Budgets below are engineering targets. A
pass applies only to the exact build, hardware, driver, workload, and test
duration recorded with it.

## Budgets

While monitoring without active frame capture:

- average monitoring CPU: below 0.5% of one CPU core;
- hardware sample latency: below 2 ms at p95 and 5 ms at p99;
- RSS growth: no more than 1 MiB during ten minutes of idle monitoring;
- no per-sample callback or unbounded snapshot queue.

During active capture, target less than 1% of one CPU core for Redunar's capture,
overlay, audio, and replay workers. Measure game frame pacing, encoder cost,
CPU, GPU, memory, drops, and backpressure separately.

## Automated regression checks

The [validation checks](TESTING.md#validation-entry-points) limit the
uncompressed frontend build to 280 KiB of JavaScript, 295 KiB of CSS and
6 KiB of HTML. Each limit covers all chunks of that type, including deferred
chunks. These budgets allow about 8% growth over the initial JavaScript and
CSS sizes and 2 KiB for changes to the entry page. They exclude fonts,
images and other assets. A larger bundle warrants review even when the
startup time on one machine stays the same.

Synthetic tests check that hidden windows leave no runtime polling timer,
even across 100 visibility cycles. With a pending update check, startup
performs one initial runtime refresh and renders without waiting for the
update. OpenGL checks hardware and closed-menu telemetry every 50 ms.
The Vulkan fixture expects 40 frame summaries over ten seconds at 100 FPS
and retains 240 intervals. Replay tests exercise the [memory and spool
limits](#replay-bounds) independently of the configured constants.

Review any proposed increase against the previous build with the same
inputs. Record the measured change, its cause and the cost of alternatives.
These checks bound output size and work counts. Measure startup latency,
idle CPU, RSS and game frame pacing separately on the target system.

## Collection rules

- Discover sensors once and sample cached paths at 1 Hz.
- Read CPU frequency and package-energy counters into bounded numeric buffers.
- Read only the aggregate CPU row from `/proc/stat`, with a 4 KiB row limit.
- Scan game processes on a bounded slower cadence or on lifecycle events.
- Publish one bounded latest snapshot; do not enqueue one UI callback per sample.
- Keep frame telemetry, media queues, worker counts, file sizes, records, and
  parsed arguments bounded.
- Keep Vulkan, OpenGL, overlay, and Replay presentation paths nonblocking.
- Reuse GPU resources and drop optional telemetry under contention instead of
  stalling the game.
- Keep native supervision, shortcuts, catalog, artwork, and media discovery
  independent from visible webview polling.
- Stop and join owned workers during shutdown.

NVML power sampling uses the driver's recent-sample buffer when available, with
a bounded entry count and freshness limit. Driver-call time remains part of
hardware sample latency and CPU measurements.

Vulkan reuses recorded overlay commands across Replay menu heartbeats when
only the message revision changes. Hidden metrics continue to collect frame
history without invalidating the commands. Pointer movement, menu animation
and changes to visible Replay information still update the overlay.

The input helper polls for mouse movement every 4 ms while it owns the
pointer. It forwards pending motion before each button press or release.
Pointer movement updates coordinates and hover state from the last menu
snapshot without querying the recorder or locking captured audio. The
500 ms heartbeat and button events refresh recording status. Save actions
check current readiness. Both renderers reuse panel pixels within a control.
For hover changes alone, Vulkan uploads only the rows containing the previous
and current controls in the destination slot. Native-size surfaces use one
texel per pixel. Scaled surfaces retain linear filtering.

The OpenGL metrics surface reuses its pixel allocation across refreshes. Panel
colors are prepared once per fill on transparent pixels; overlapping surfaces
retain the general blending path. Glyphs at their stored raster size use the
same four gamma-adjusted coverage values directly, without interpolation. Other
sizes retain bilinear sampling. Detailed renders more rows than Compact,
and increased overlay scale increases raster work. Synthetic CPU preparation
checks exclude driver, texture-upload, GPU, and game-presentation costs.

The restricted CPU power helper samples only on request, at most once per
second. It caches sensor paths and sends a bounded aggregate value. The normal
hardware sampler polls its socket without waiting. It launches only when direct
energy reads are denied. An idle connection performs no sampling, and closing
the connection ends the helper. Failed startup is retried after 30 seconds. A
helper must be reaped before another can start.

## UI and scrolling

The webview enables native WebKit smooth scrolling once during setup. The UI
does not intercept wheel input, classify scroll geometry, or run a JavaScript
scroll animation. Unchanged measurements, labels, drafts, and mounted media
retain their DOM nodes. Visibility observers disconnect when content is
replaced or leaves the feature.

Load saved session timelines only when History is open. A history change
outside that page does not load its graphs. The first visit and explicit
refresh read saved history off the window thread. Keep loaded data for return
visits. Stop periodic webview refreshes while the window is hidden and resume
on return. Native monitoring, session supervision, and shortcuts run
independently. Initial Replay worker startup retries also belong to native
supervision. They serialize attempts with a 500 ms to 10 second backoff and
stop when the session ends or cleanup cannot safely release GPU ownership.

Scrollbar styling uses one path per engine. WebKit uses the existing pseudo
rules without a competing `scrollbar-color` override, so pressed native overlay
thumbs retain their neutral appearance. Scrolling remains engine-owned.

The square workspace shell adds no page-sized clipping or stacking layer.
Selection feedback measures groups before painting, skips unchanged styles,
and paints absolute position without a persistent layer hint. Its
spring runs only while a selection or its geometry changes. The selection
plate paints position and changing bounds together, without a separate transform
layer, to avoid outline trails during resizing in WebKit.

Motion is short and functional. Dialogs, dropdowns, draft bars, thumbnail
arrival, and selection feedback use bounded opacity/transform transitions;
reduced motion disables them. No recurring animation or whole-document observer
is added for ordinary workspace interaction.

Notifications retain one message and at most one expiry timer. Replacement
leaves no outgoing surface or queued backlog. A short CSS entrance runs only
when a new pill mounts. There is no spring loop or animated countdown.
Dialog ownership uses an observer limited to the dialog's open attribute.
Closing the page releases the timer, event listeners, and observer.

## Completed session measurements

Whole-session frame summaries accumulate the count and integer nanosecond sum
of every accepted frame interval on the capture receiver. The live 240-frame
window and sampled timeline remain independent. Completed averages divide the
accepted frame count by that duration. Low FPS uses the reciprocal mean duration
of the slowest `ceil(frame_count / 100)` and `ceil(frame_count / 1000)` intervals.
No interpolation or percentile estimate is used.

A min-heap retains at most 100,000 slow intervals. Its allocation is bounded to
1 MiB, plus a maximum 800,000-byte vector used only for final sorting. Ordinary
snapshots do not clone or sort this heap. Exact 1% lows cover up to 10 million
frames and exact 0.1% lows up to 100 million. If the retained tail is
exhausted, its low FPS value remains unavailable. Whole-session count and
duration remain available. The worker releases the
accumulator at teardown. This bound is separate from encoded Replay storage.

The journal retains integer totals and compatible optional summary fields.
Older records cannot reconstruct whole-session summaries from their retained
live window. History displays those summaries as unavailable. Transport drops
or rejected messages also make whole-session summaries unavailable. Timeline
observations remain available independently, with the existing compaction limit.
History retains the latest 64 records. These calculations measure received game
presentation timings, not physical display scanout or unobserved frames.

## Replay bounds

Replay uses a bounded producer/export pool, encoder queue, rolling spool, and
local media store. Resolution, format, queue, memory, device identity, encoder
profile, and frame-rate limits are checked before capture. NVIDIA and AMD paths
use their own bounded interop resources; neither path falls back silently to
software video.

The rolling history is capped at 15 minutes. Saved duration can be shorter when
the first retained keyframe occurs after the requested start. History and
session records have fixed size and count limits. The encoded in-memory Replay
repair window is capped at 256 MiB, and the disk spool queue is capped at 32
MiB of payload. The in-memory window repairs transient spool pressure. Storage
failures stop disk-history publication to avoid silent gaps, while live
capture continues
in the bounded RAM window. Degraded disk
history does not copy packet metadata for unused spool submissions. Temporary media
and cache files are cleaned only when Redunar owns them.

## Measurement procedure

Record:

- source commit, package and executable hashes;
- distribution, desktop session, GPU, driver, display mode, game and settings;
- workload, duration, capture mode, resolution, frame rate and audio backend;
- Redunar CPU/RSS, game frame pacing, GPU/VRAM use, encoder latency, drops,
  output duration, decodability, and cleanup result.

For an idle desktop comparison, match the viewport, renderer, saved inventory,
and settling time. Record whether History was opened. Measure the main process
and its WebKit children. Summed RSS counts shared pages once for each process;
PSS divides those pages among the processes that use them. Report idle CPU as a
percentage of one core over the same sample interval.

Use fake hardware and isolated state for ordinary tests. Use
[REAL-GAME-TESTING.md](REAL-GAME-TESTING.md) for live-game checks. Synthetic
fixtures qualify code paths and bounds; they do not qualify physical-display
feel, game compatibility, or universal hardware performance.
