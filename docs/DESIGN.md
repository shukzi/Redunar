# Redunar interface contract

This document defines the current Tauri interface. Interface source lives in
`output/tauri-redunar/ui/`. Native behavior is documented in
`ARCHITECTURE.md`, `REPLAY.md`, and `HARDWARE-SUPPORT.md`.

## Shell and visual language

The main navigation contains Overview, Library, Global settings, Instant Replay,
History, and Settings. The expanded sidebar centers the Redunar wordmark. The
collapsed sidebar uses the Comet R mark. Every navigation control has an
accessible label and an explicit collapse or expand action. The sidebar control
keeps its panel frame and divider fixed; only its chevron moves and reverses
direction for the expanded or collapsed state.
The sidebar starts below the native titlebar, preserving the wordmark's top
inset in both windowed and maximized layouts.

Use a black canvas, charcoal panels, grey separators, and Redunar red
(`#e7474f`). Keep graphics subordinate to measurements and controls. Use the
bundled Noto Sans and Noto Sans Mono fonts. Preserve the shipped font notices.
Lucide artwork comes from the version indexed in `lucide-artwork.json`. Retain
the ISC and Feather MIT notices in `packaging/LICENSE-Lucide.txt`; icon motion
is implemented locally without a framework dependency.
Marketing language, idle animation, and session identity do not belong in
the application workspace.

The desktop workspace uses graphite surfaces, restrained red selection fills,
and clear type hierarchy. Key frame measurements share a flat row with quiet
separators. Keep session status compact and supporting
controls quiet. `workspace-theme.css` follows the component styles and changes
presentation only; it excludes the in-game Replay menu and preserves overlay
preview geometry, keyboard focus, disabled states, and draft actions.
Dropdowns use neutral graphite rows, white labels, and a red selection mark.
Secondary text, media controls, and slider tracks retain neutral grey values.

## Motion, focus, and scrolling

Motion is short and functional:

- dialogs fade in over 140 ms;
- dropdown surfaces unfold over 200 ms and fold away over 160 ms, moving at
  most 2 px toward their anchor. Closing releases input immediately; reversing
  keeps the painted frame. Scroll, resize, navigation, and dialog teardown
  remove the surface immediately;
- Steam launch options expand and collapse over 220 ms with a gradual start
  and stop. Reversing the motion starts from the current height.
- save bars fade and rise 4 px over 140 ms;
- sidebar and workspace offsets transition over 220 ms;
- new recordings and cards settle over 180–220 ms;
- thumbnails fade in over 160 ms;
- tab and option selection plates use a damped spring, preserving position
  and velocity when retargeted. Tab controls stay mounted during same-page
  renders. Dirty markers and changing labels retain the mounted highlight;
  retiring an old animation state cannot remove a reused highlight. Nested
  panels do not replay entrance fades;
- Lucide control icons use stroke drawing or individual part motion over
  500–1000 ms on hover and keyboard focus. Overview uses Group, whose corner
  frame draws inward with the two blocks; Library Big tips its slanted book
  clockwise around the bottom edge. An active gesture finishes without
  restarting on internal pointer moves; reduced motion settles it immediately.
  The clip action row uses the same icon motion: Folder Open hinges its front
  flap, Trash separates its lid and bin vertically, and utility actions use
  bounded part or group movement. Playback, Save replay, and dropdown arrows
  remain still. Copy shows a check
  for three seconds after a successful clipboard write. Favorite uses a heart,
  a 0.97 press spring, and six small hearts from the button’s top center after
  successful addition to favorites. Bursts last 800ms with 50ms staggering;
  removing a favorite cancels remaining particles without starting a burst.
  Failed saves retain the acknowledged state.

Level sliders gently enlarge the thumb and reveal a soft red halo on hover.
Pressing slightly compresses the hovered thumb and darkens its center. Hover,
press and release settle over 120ms. The filled track ends at the thumb center.
Range values and fill positions follow input immediately, including dragging.
Time and trim controls retain their independent geometry and behavior.

Switches keep their native checkbox and existing hit area. Pressing gently compresses
the track and widens the handle; the handle slides over 260ms. Saved preferences
keep the same mounted control through acknowledgement and failures. A pending
save keeps its last saved position and a visible busy state.

History and microphone refresh actions show progress inside the button, followed
by a short check or failure indication. Duplicate actions do not start another read.
History refresh retains the selected session and list position. Microphone input
and Refresh inputs are visibly disabled while the microphone is off or a game
owns the setting. Selecting an input does not change its description. The
controls retain an accessible explanation of their requirements. Errors and
loading
remain separate.

Setting descriptions and action names stay stable during ordinary edits.
Selected values, validation errors, progress and saved-state indicators remain
accurate. Copy and refresh actions confirm completion through their icons and
accessible status messages without replacing their visible action names.

Reduced motion disables these effects. Selection feedback and dismissal remain
immediate. Reversing an action cancels stale completions and keeps the current
painted state.

WebKit owns scrolling. Do not intercept wheel events or add a
JavaScript scroll animation. Keep nested scroll areas, high-resolution input,
editing controls, focus, and scroll position native. Scrollbars use an inset
graphite thumb and a reserved gutter so controls remain visible.

Dialogs focus a neutral title or content target, preserve Escape and focus
containment, and restore focus to the invoking control. Pointer interaction
must not leave a false focus outline. Keyboard operation remains available for
every control.

Dialogs use a graphite header with a title and close button, a content area
and a full-width action bar. A divider separates each action. Put Cancel on
the left and the primary action on the right, with a dark red background and
a light red label. Use the same bar for single actions and three-way choices.
Standard dialogs are 560px wide with a 22px content inset. Compact confirmations
use 460px. Long content wraps and scrolls inside the dialog. Clip copies use 440px
with the same heading and action footer, a shared filename/format row, and a
size field beside its label. A range switch appears only when both the entire
clip and a selection are available. Compression retains its original bounds,
validation, cancellation, and retry context. The filename field starts with a
native suggestion from the shared automatic clip sequence. Keeping that name
uses automatic allocation at save time; editing it requests that exact custom
name. Range and format changes, compression, and Retry preserve that choice.
[REPLAY.md](REPLAY.md) owns the filename and counter rules.

Notifications use one outlined graphite pill at the bottom center of the window.
A new message replaces the current pill without a backlog or countdown bar.
Repeated messages refresh the same pill. Success messages last two seconds.
Other routine messages last 2.5 seconds. Warnings start at four seconds and
errors at five seconds. Longer messages get up to six seconds of reading time.
Each pill has a dismiss button. Errors use an alert announcement and a muted
red outline. Message text wraps within the window.

Hover or keyboard focus can defer removal while the window is active.
This does not move the deadline. Backgrounding the window releases that hold.
Notifications expire while Redunar is hidden or unfocused, including during
system sleep. Returning to the window removes expired messages immediately,
even if the browser delayed their timers.

Pills remain above draft actions and inside an open dialog's top layer.
Opening or closing a dialog moves an existing pill to the correct layer.
Dismissal restores keyboard focus when necessary. Pills enter over 140 ms
with a 4 px rise. Dismissal is immediate. Reduced motion disables the entrance.

Settings places Software updates first, followed by a Preferences card with
the same plain rows, short descriptions, right-aligned toggles, and quiet
separators as Session behavior. Debug logging omits the off status and its
empty space; restart instructions, active status, and failures remain visible.

## Shared controls and layout

- Secondary buttons use quiet grey fills; primary buttons use a muted red fill
  and a brighter border. Hover and press change the fill over 150 ms, without
  glow, shadow, or glyph movement. Destructive actions remain explicit.
- Toggles use a graphite track and solid light handle. Enabled tracks use muted
  red; handles slide over 260ms with clear disabled, hover, press, and keyboard
  focus states. Auto-saved labels share the Overlay & metrics 4px corner radius.
- Sliders keep readable values, units, bounds, keyboard movement, and disabled
  states. Settings sliders share a wide control column and fill the row on
  narrow windows. Playback volume grows within the player controls; timelines
  and export sliders fill their available width. Percentage and microphone-level
  sliders use 5px tracks, 18px handles, and 44px input areas. Exact-value fields
  commit on Enter or blur, revert unfinished edits on Escape, and respect the
  original bounds and steps. Pointer values update immediately; only hover and
  press feedback animate. Timeline and trimming geometry stays independent.
- Short fixed choices use the same rounded switcher as Layout, with a moving
  graphite selection plate and no red underline. This includes Position,
  information presets, recording mode, quality, formats, and game overrides. Palette colors use the
  same frame and selection motion. Arrow keys, Home, End, focus restoration,
  and disabled states remain available; select-backed switchers retain typeahead.
  Native selects retain the form values and existing change/save behavior.
  Filters, sorting, game lists, microphone inputs, session comparisons, and
  the eight replay durations keep dropdowns with keyboard, dismissal, and
  viewport placement.
- Avoid hover tooltips for controls with visible labels. Keep a native title only
  where an icon-only action needs a plain-language cue.
- Keep at least 12 px between buttons, 16 px around standalone settings rows,
  and 24 px around save and discard areas.
- Page headers expose relevant actions without a page title or description.
  Keep supporting explanations beside the controls they explain, and keep page
  names available through navigation and the document title.
- History catalog footers use full-width separators, 16px space
  above the note, 12px text with 20px line height, and a first-line information
  icon.
- Tab groups use a rounded frame with an inset graphite selection and a red
  accent. Keep the same padding across page and editor tabs.
- Show Save/Discard only when drafts exist. Identify whether the draft belongs
  to shortcuts, global settings, or a game profile.

## Overview

Give the frame graph more space than the active-session banner. Keep the timer
beside End session and show session settings, saved clips, and feature choices
in a separate status area. Use Recent captures and System metrics as labels.
Replay status shows seconds buffered and audio activity.
Overview shows capture failures and cleanup warnings with any available
recovery action.

Group CPU and GPU load, temperatures, RAM, and VRAM when available. Missing
readings remain unavailable and retain their row height so monitor interruptions
do not move the scrollbar. Overview shows Add your first game only after a
successful empty catalog load; loading and failed reads do not look empty.

## Library and Steam

Give the selected game the full width of the Library. Place Switch game to the
right of Game settings and Game detection. Open a searchable list with its own
scrollbar. Keep the list open while scrolling or dragging the scrollbar. Escape
returns focus to Switch game. Show saved custom settings and unsaved changes in
the list. Start each search with all games and scroll to the selected game.

Show the launcher in Switch game and Game detection. Omit the launcher badge
from the game banner. Place the three profile tabs below the game selector.
Show a warning beside a setting when the computer lacks the required capability.
Keep separate drafts for each game. Switching tabs preserves the selected game,
artwork, Steam setup and drafts. Preserve the game, profile and cached artwork
after uninstall. Use neutral fallbacks for missing artwork.
A failed Library refresh keeps the last catalog, selected game and drafts. Show
the error beside the retained content and keep Refresh library available.

**Scan installed games** opens **Add games to library**. Select all applies
to eligible new entries. Limit each import to 64 games and the remaining
space in the 256-game catalog. Show saved games without importing them again.
For native Steam games, ask **Restart Steam to apply launch options?** or,
when Steam is closed, **Set up Steam launch options?** Default to **No**,
which adds the games without scheduling setup. Make any restart explicit in
the action bar. In **Manage Steam integration**, offer **Restart Steam now**
and **When Steam closes** (the default while Steam runs).

Show a dot on **More** and offer **Steam launch options** only for a native
Steam game with an empty saved field and no pending change. Hide both when
setup is confirmed, custom, pending or unknown. Keep the command available
through launch settings for manual review.

Keep **Manage Steam integration** in the Library actions menu. Also offer it
from **More → Edit launch settings**
for one game. Preserve the underlying form when returning from management.
Show the action switcher only when multiple actions apply. Offer setup for
unconfigured games, removal for configured games and cancellation for queued
changes. Removing integration keeps the game and its settings in the Library.
In both dialogs, show Select all for multiple eligible games without a selection count. Custom launch
options require manual review. Keep the exact copyable command and retry
in launch settings. A saved command does not establish capture readiness.

Automatic startup may keep Redunar hidden in the tray. Opening Redunar removes
the temporary icon without changing Close to tray. If Close to tray is off, an
automatically started instance exits after game exit and successful cleanup
when the window was never used. Cleanup failures show the window for attention.

## History

A searchable session browser stays beside the selected session on desktop.
Search, game, and date filters limit the list. The session summary, timeline,
and selected readings use separate rounded graphite cards. Summary values use
one flat row, while selected readings are grouped into frame, CPU, and GPU values.

The graph preserves recorded points, gaps, scales, red traces, and area fills.
Quiet grid lines and compact axis labels keep attention on the data. The timeline
and its wide slider stay aligned, including during keyboard input. The graph
switcher uses Overview's compact control size. Comparison
requires an explicit session from the same game. Older sessions retain their
frame-data explanation and missing-reading states. Narrow windows stack the
browser above the detail cards.

## Overview settings and overlay

Global settings own frame metrics, overlay visibility and appearance, recording
configuration, replay folder and menu preferences, and optional shortcuts.
Game settings use an outer Game settings/Game detection selector and three inner
tabs: Overlay & metrics, Instant replay, and Keyboard shortcuts. The inner tabs
use an underline; the outer selector keeps the shared pill design. Per-game
controls reuse the Global controls and options.

**Record session metrics** controls which frame measurements History saves.
Redunar uses the effective game setting at launch. Changes apply to the
next session. When recording is off, History keeps the session details
and available hardware readings but omits FPS, frame times, intervals and
frame summaries. The overlay and Instant Replay can still use live frames.
Changing this setting leaves previous records intact.

Reload defaults keeps unsaved fields and updates unchanged fields after a
conflict. If recording preferences cannot load, the affected controls offer a retry.

Players can edit inherited values directly on all three tabs. Changing a
setting creates a draft for that game. Save applies the changes. Discard
restores the saved profile. Untouched settings continue to follow Global settings.
Keep both pages free of availability bars and per-setting inheritance labels.
More → Reset to Global settings asks for confirmation, then resets all three
tabs for the selected game. Save applies the reset. Discard restores the saved
profile. Launch settings stay unchanged. Disable reset during a session if it
would clear saved recording or shortcut overrides.
Inherited values follow later Global changes,
including cleared shortcuts. Manually returning a setting to its saved value
restores its saved inheritance or override and clears that pending change.
Save/Discard preserves unrelated game drafts.

In both shortcut editors, click a field or press Enter to start listening.
While listening, Tab and Shift+Tab can be assigned. Escape cancels the edit.
Delete or Backspace clears the binding. Once recording ends, Tab and Shift+Tab
move focus again.

Per-game settings include overlay visibility and appearance, displayed metrics,
session metrics collection, recording FPS and quality, initial save duration,
microphone capture and level, and the eight duration-specific save shortcuts.
The replay-menu shortcut, output format, replay folder, microphone device, and
outside-click dismissal remain Global.
Show overlay uses the settings draft and Save/Discard both when idle and
during a session. Changing a setting updates the draft. Save applies visibility,
appearance, and displayed metrics to a supported running overlay. Per-game
visibility overrides still apply.

The overlay preview uses the same geometry, metric order, palette roles, and
dimensions as the in-game renderer. The sample stays centered and scales down
to fit the preview when needed. Position controls the saved in-game corner.
Edge spacing sets the distance from both edges of that corner in game pixels.
It defaults to 12 px and can be reduced automatically in small game windows.
Edge spacing, scale, and opacity sliders mark their default values.
Palette colors remain visible inside the sample while the surrounding controls
retain graphite surfaces. Overlay & metrics follows the shared settings surfaces
used by the other global tabs. The preview and runtime
controls share one card, with two aligned session rows beside the preview.
A separate full-width card contains the content-sized Appearance and Metrics
tabs and their controls. Appearance uses one setting per row with labels on the
left and controls aligned on the right. Metrics groups frame and hardware
measurements into two lists. Narrow windows stack the sections and controls.
Supported palettes are Redunar, Glacier, Ember, Mint, Mono, Amethyst, Solar,
and Rose.

Layout choices use a small content-sized rounded switcher matching Overview,
with a moving graphite selection plate and no red underline. Arrow keys, Home,
and End select a layout.

Telemetry is the default layout. Ribbon places the same metrics in a horizontal
strip. FPS only shows the frame rate without a panel. It keeps the layout
switcher available and disables the information presets, metric toggles and
branding. Switching back to Ribbon or Telemetry restores the previous
information preset during the current app session. A fresh Global settings
session uses Compact when leaving a saved FPS-only layout; a game profile uses
its inherited panel preset unless it has a custom preset. The metric selection and branding
remain saved. Existing Grid settings open in Telemetry with the same metric
selection and appearance settings.

Ribbon and Telemetry offer Compact, Detailed and Custom information presets.
The metric toggles are enabled for Custom. A saved Custom selection must
include at least one metric. Detailed adds GPU power and CPU power to Compact: FPS,
frame time, GPU load, GPU temperature, GPU power, CPU load, CPU temperature,
and CPU power. All 17 metrics remain selectable in Custom, including frame lows,
graphics API, CPU/GPU model and clock, RAM, and VRAM. Preset changes preserve the remembered Custom
selection. Frame metrics and Hardware metrics are separate full-width sections
with two columns. GPU and CPU controls align across the hardware columns.
Load controls are labeled GPU load and CPU load. Only Graphics API has a short
explanation below its label.
The overlay displays frame metrics and API first, then GPU metrics with VRAM,
then CPU metrics with RAM. Hardware groups show model, load, temperature, power,
and clock in that order.
Hardware names use bounded display labels. RAM and VRAM show system/device
usage in MiB. Graphics API identifies Vulkan or OpenGL capture, not the original
DirectX API under Proton. Frame time is the latest presentation interval, while
FPS and lows summarize recent frame history. No in-game graph is shown.
Missing new hardware readings display unavailable placeholders rather than zero.

Automatic replay has no global or per-game Off selector. Recording and quality
settings are capability-gated and remain locked through launch, recording, and
teardown. A visibility-only change must not be blocked by recording state.

## Instant Replay and audio

The clip rail ends with a slim capacity bar and free-space label. Whole-drive
usage and recording size remain available in accessible details; low-space and
exceeded-budget warnings remain visible when applicable. Playback and trimming
share one filmstrip scrubber so the player does not present a second seek track.
A selected Redunar recording has five direct 40px icon actions: Edit filename, Favorite,
Compress, Open externally, and Move to trash bin. Existing confirmations and
export behavior apply. Imported clips support playback, trimming, compression,
export and external opening. Their source files remain read-only.
The playback percentage field sits beside the transport
buttons, before the speaker and volume slider; Play, Back, and Forward share
its 40px height. Rail cards enlarge by 1.2% around their center on hover without
shifting position.

The empty player uses one bounded graphite surface, the Replay icon, and short
guidance. Loading and inventory failures stay distinct from an empty clip list;
failures retain their technical details and offer a retry.

Inactive Replay guidance explains that a supported game must be started.
Recording mode supports 60 FPS and Variable FPS. Variable mode follows
accepted game presents within hardware and resource limits; it is not a
display-scanout measurement.

At the storage limit, the app and overlay explain why saving paused. Replay
keeps buffering while supported. Saving resumes when enough space is available.
The Replay button shows the active session’s saved shortcut.

The MKV/MP4 choice applies to future saves. Menu and save shortcuts may be
cleared. The microphone toggle and recording level are separate from system
voice-chat volume. A microphone test lasts six seconds, requires explicit
activation, and remains temporary. Stop, clear, navigation, focus loss, game
launch, and shutdown cancel its capture session.

Input discovery starts when the settings tab opens and keeps controls disabled
until it completes. Refreshing inputs must preserve unrelated drafts. Missing
input and discovery errors use a separate feedback row.

## Session lifecycle and safety

Closing the window during a live game returns it to the tray and preserves
Replay and session ownership. Explicit Quit ends the Redunar session without
ending the game. Launch arguments are validated as literal arguments with an
explicit working directory; never assemble a shell command from user input.

The webview requests actions from native services. It does not own permissions,
recovery, arbitrary paths, or privileged operations. Native services own
session and profile state, startup and shutdown, capability checks, cleanup,
and error recovery.

## Accessibility and validation

Keep text readable during motion, with reduced motion, while a page is hidden,
and after a failed resource load. Preserve labels, keyboard focus, Escape,
focus restoration, native control semantics, and visible unavailable states.

For UI changes, inspect the effective stylesheet order and run the production
Tauri build plus the relevant UI checks. Verify the affected navigation,
drafts, startup and shutdown, unsupported hardware, errors, cancellation, and
cleanup paths. Do not claim hardware or real-game support from synthetic data.

## Clip trash and completed history

Trash offers Restore and Delete permanently beside each recording and Clear bin
for the current collection. Permanent actions use a neutral initial focus and
an explicit confirmation listing the target filenames and total size. Partial
failures remain visible. Empty bins omit destructive actions.

History retains its existing layout, controls and copy. Whole-session statistics
use completed native measurements. Unavailable or legacy incomplete summaries
use the existing dash without an added explanation. Timeline sampling and the
live Overview window remain independent of completed summary calculations.
