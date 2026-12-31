# Instant Replay contract

Replay is local and capability-gated. This guide owns recording, saving, audio,
playback, export, and clip persistence. [DESIGN.md](DESIGN.md) owns interface
rules; [PERFORMANCE.md](PERFORMANCE.md) owns resource budgets.

## Activation and settings

Supported launches from Redunar or the configured native Steam wrapper request
Replay automatically. There is no separate global or per-game Off selector.
Unsupported hardware or launch paths report an unavailable or failed state
without claiming that a buffer exists.

Recording settings are locked during the owned game session. The default is
60 FPS and Balanced quality. Variable FPS timestamps accepted game presents
within bounded resolution and encoder limits; it may drop frames under load.
Supported save lengths are 15/30 seconds and 1/2/3/5/10/15 minutes; the rolling
buffer retains a bounded 15-minute horizon.

The source is the launched game's Vulkan or supported desktop OpenGL presentation
path. Replay does not capture the complete desktop or compositor scanout. A
prepared runtime can show or hide metrics without dismantling capture.

The output container is MKV or MP4. Changing it applies to future saves. The
replay folder, output format, microphone device, menu shortcut, and menu dismissal
are Global preferences. Recording FPS and quality, initial duration, microphone
capture and level, and duration-specific save shortcuts can be overridden per game. Changing the folder does not move existing recordings. Saves respect
the 512 MiB filesystem reserve and never delete recordings to make room.
Current profiles have no fixed recording quota. Before assembly, Redunar
checks free space against the requested duration’s maximum size. Before
publishing, it checks the actual size against any finite store budget. Trash still occupies disk space.
If a clip cannot fit, saving pauses while the rolling buffer continues. The
session supervisor checks for free space and enables new saves automatically.
A failed save is not retried automatically.

## Shortcuts and menu

The default menu shortcut is Alt+Shift+Z; save bindings start empty. Existing
bindings, including cleared bindings, remain readable through migration. Menu,
save-only, and empty configurations are valid and do not restore defaults.

Untouched per-game bindings inherit current Global bindings, including empty
bindings. A custom binding replaces only that save action while the game is
active; an explicitly empty binding disables that action for the game. The menu
binding remains Global. Effective menu and save bindings must be unique. Native
session transitions activate the game's effective bindings and restore Global
bindings after successful completion, including while the window is hidden.

After a successful game completion, the previous Replay status remains visible
for 30 seconds, then returns to the idle status used at startup. Active sessions,
pending saves, and cleanup failures are not cleared by this timer.

The in-game menu is rendered by the active Vulkan or OpenGL capture backend.
MKV and MP4 have separate buttons. The gap between them leaves the selection
unchanged and keeps the menu open. A format change also updates the global
choice for future saves. The Save replay button widens to fit the selected
duration’s shortcut. The pointer can move across the game viewport.
Blank space inside the menu ignores clicks.
Clicking the backdrop closes the menu only when **Dismiss menu on outside
click** is enabled. Escape and the menu shortcut close it either way.
There is no desktop menu window. The helper uses bounded same-user input and
pointer handling. Missing keyboard or mouse access produces a clear unavailable
or view-only state. Device loss closes the menu and releases input. Escape,
unrelated keys, timeout, capture teardown, and shutdown release input control.

A saved clip reports completion only after the native save lifecycle commits it.
Buffer readiness, saving, unavailable, and failure are separate states. The
Replay saved notice appears in the lower-left corner for three seconds even
when metrics are hidden. It shows the saved video interval in seconds and the
file size in decimal MB, rounded to whole units. Values below one unit use
`<1`. Missing measurements are omitted. A text-only confirmation remains
available when Vulkan cannot prepare the notification surface.

## Capture and encoding

Vulkan Replay supports the implemented 8-bit and packed 10-bit swapchain paths
when the game uses Vulkan 1.1 or newer and the actual device exposes the
required format, queue, memory, external synchronization, and Vulkan Video
H.264 capabilities.

Supported desktop OpenGL uses bounded GBM buffers and external-memory
synchronization to feed the same hardware encoder. NVIDIA OpenGL uses a
UUID-matched Vulkan bridge and a bounded GPU copy between compatible handle
paths. OpenGL ES/EGL Replay remains unavailable.

The source device and encoder device must match by vendor and driver identity.
Multiple or unidentified GPUs remain gated. Vulkan extension discovery is
bounded and retries incomplete lists; a partial list never establishes support.
Allocation, fence, device-loss, resize, and cleanup failures quarantine or drop
unsafe frames without blocking presentation. There is no silent software-video
fallback.

Capture begins after encoder readiness. Accepted frames retain their timestamps.
A rolling save starts at a retained keyframe, so actual duration can be shorter
than the selected history window. Inspect the resulting media during
acceptance checks.

Disk-spool pressure is repaired from the bounded in-memory Replay window in
timestamp order. The window is capped at 256 MiB, and transient queue pressure
does not discard the active segment. If the repair window is exhausted, or a
write, flush, rename, or retention operation fails, disk history becomes
unavailable rather than publishing a clip with an unreported gap. Live capture
continues in the bounded RAM window, and saves use that recent history until
the pipeline is replaced. These saves preserve the filesystem reserve and
cancellation checks used by disk-backed saves. A save may ask for another
attempt while deferred disk history is still catching up.

The native session supervisor retries failed initial recorder starts with a
bounded backoff from 500 ms to 10 seconds. The attached recorder separately
retries encoder creation and recoverable frame failures when fresh supported
frames arrive. These workers continue while the desktop window is hidden.
Recovery keeps the same game identity and capability checks. Unsupported sources
and failed GPU shutdown attestation do not authorize a replacement encoder.
Status reads preserve failures until the recorder actually recovers.

End session and Quit retain failed cleanup and its reply transport. Completed
GPU inputs and queued unsubmitted frames can retry their acknowledgements.
Unfinished GPU reads and panicked workers remain quarantined. A retry cannot
report success without cleanup evidence, and it cannot admit another session.

## Audio

Replay records the mixed default system output through PulseAudio or PipeWire
and can include other applications. It does not promise game-only audio. Pure
ALSA output capture is unsupported. Optional microphone capture is separate from
system output and voice-chat volume; test audio is temporary and is never added
to a clip.

Input discovery, route changes, device loss, cancellation, and shutdown use
bounded workers. Missing audio is reported as missing or silent data rather than
fabricated samples.

## Playback, trim, and export

Playback reads validated files in the dedicated Replay folder. The inventory
includes imported MKV and MP4 videos with supported container signatures.
Imports must be regular files with one link. Redunar can play and export
these clips without claiming them or counting them toward its recording limit.
Older timestamp names require three numeric fields. New recordings use
inode-bound labels. Previously saved labels remain readable. The original recording remains
untouched during playback preparation, trimming, and export. Playback inspects
bounded stream metadata before loading a saved clip. Indexed H.264 MP4 clips
with aligned AAC or Opus audio open directly. Compatible MKV and fragmented MP4
clips are remuxed into a private indexed MP4 without re-encoding audio. Delayed
or uncertain audio timing retains the silence-padding conversion used to avoid
skipping the beginning of the video. Preparation supports cancellation; its
single cached copy is reused for the same unchanged source and removed on
replacement or shutdown.

Export supports MKV/MP4, cancellation, bounded size limits, free-space checks,
and atomic destination creation. The minimum selection is 100 ms anywhere
in the clip. The export dialog shows fractional seconds to millisecond
precision and passes the original endpoints to the native exporter.
The encoder keeps video frames from the start up to but excluding the end.
Frame holds and container timing can change the output duration. Redunar
rejects selections with an empty output stream or a shortfall above
25% (at most 350 ms). The last frame can extend the selection by up to
50% (at most 750 ms). Whole-clip compression uses only the fixed duration
limits. Cancellation stops the export until saving begins.
Try a longer selection if the recording has widely spaced frames.
If an export fails, the original clip remains
intact. Redunar cleans up only its own temporary files.

Automatic recordings and exports use `redunar-replay-<game>-001`, followed by
`.mp4` or `.mkv`. Game names become lowercase hyphenated filename segments;
unknown games use `redunar-replay-001`. One counter in each Replay folder is
shared across games and formats. Numbers have at least three digits and
continue beyond 999. The counter is persisted before publication and never
moves backwards when clips are renamed, moved to trash, or deleted, including
the latest clip. Interrupted saves may leave gaps.

The export dialog suggests the next name. If it is left unchanged, native code
allocates the current next number when saving, so another save cannot make the
suggestion fail with a filename collision. A custom filename remains explicit
and cannot overwrite an existing file. Retries preserve this distinction.
Existing clips keep their filenames; inode-bound metadata retains the legacy
identity used by attribution, favorites, thumbnails, and trash. Unsafe or
corrupt numbering state blocks new automatic names without changing recordings.

History stores bounded session measurements and clip metadata. Filenames,
favorites, and the recoverable clip trash ledger preserve inode and path checks.
The trash bin offers Restore and Delete permanently for each clip, plus Clear
bin. Permanent deletion requires confirmation of an exact native snapshot.
Newly trashed clips are excluded from that snapshot. Restored, modified, linked,
or replaced files are retained. Partial failures identify the files that remain.
Confirmation expires after five minutes and cannot be reused. Permanent deletion
removes media and its owned thumbnails. Merely moving a clip to the bin does not
free disk space.

Readers cap file size and record count. Writes use private temporary files,
atomic replacement, and directory synchronization.

The optional clip-to-game ledger retains the newest 512 valid entries, with an
8 MiB file limit and a 4 KiB game-label limit. Unreadable attribution does not
hide recordings. Invalid ledger contents can be replaced on the next attribution
write; linked or special files are refused. Historical non-finite measurements
remain unavailable without discarding the session or its valid measurements.
Attribution writes use one reserved temporary file. On startup the state
owner removes a private pending file left by an interrupted write.

## Validation

Use automated fixtures, media decode checks, and the native Replay probes in
[TESTING.md](TESTING.md). For a supported native Steam game, follow
[REAL-GAME-TESTING.md](REAL-GAME-TESTING.md). Record exact source, package,
hardware, driver, session, mode, output duration, decodability, audio result,
and cleanup. Synthetic or detected capability results do not qualify a real
recording.
