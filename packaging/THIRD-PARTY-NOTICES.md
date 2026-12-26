# Third-party notices

Redunar application code, Vulkan layer code, shaders, protocol, tests, and
packaging metadata are maintained as original project work. Changing copied
code would not remove its original license obligations, so clean-room work is
the project rule.

The application bundles selected Lucide SVG icons from
[Lucide 1.70.0](https://github.com/lucide-icons/lucide/tree/1.70.0/icons), with
six shapes retained from
[Lucide 0.468.0](https://github.com/lucide-icons/lucide/tree/0.468.0/icons).
Group uses the unchanged artwork last revised in
[Lucide 0.209.0](https://lucide.dev/icons/group).
The desktop artwork is indexed in `output/tauri-redunar/ui/lucide-artwork.json`.
The SVG geometry comes from that release; rendering, sizing, and interaction
motion are implemented locally. Lucide uses ISC, with MIT terms for artwork
inherited from Feather. The full notices are retained in
`packaging/LICENSE-Lucide.txt` and must ship in every distribution containing
these icons. Packaging stages them under `usr/share/doc/redunar/`; frontend
builds also include the same text at `assets/LICENSE-Lucide.txt`.

The in-game overlay embeds bounded antialiased subsets generated from Noto
Sans Mono Regular and Noto Sans Regular (Copyright 2013 Google LLC). The
subsets are modified font software under the SIL Open Font License 1.1.
The overlay subset asset does not include its source TTF; the Tauri UI separately
embeds unmodified TTFs as described below. Redunar does not use these names as
its product name. The required notice and license are retained verbatim at
`crates/redunar-core/src/LICENSE-Noto-Sans-Mono.txt` and must accompany every
binary distribution that ships either subset.

The existing GTK3 stack uses a vendored MIT-licensed GLib 0.18.5 with the
upstream RUSTSEC-2024-0429 iterator repair. `vendor/glib/REDUNAR-PATCH.md`
records the archive checksum, upstream fix, modifications and regression
command. Its unchanged upstream license and copyright are included in the
generated dependency inventory shipped by every package.

Redunar also builds two MIT-licensed gtk-rs macro crates from their published
sources. The following SHA-256 digests identify the original archives.

- [glib-macros 0.18.5](https://crates.io/crates/glib-macros/0.18.5)
  `0bb0228f477c0900c880fd78c8759b95c7636dbd7842707f49e132378aa2acdc`
- [gtk3-macros 0.18.2](https://crates.io/crates/gtk3-macros/0.18.2)
  `52ff3c5b21f14f0736fed6dcfc0bfb4225ebf5725f3c0209edeec181e4d73e9d`

Each directory under `vendor/` for these crates retains the library sources,
both published manifests, `LICENSE` and `COPYRIGHT`. Redunar changes the active
manifest to use `proc-macro-error3` with Syn 2 support and adds a crate alias
in `src/lib.rs` to preserve the original imports. The upstream file hashes in
each directory cover the retained files before these changes.

Rust, JavaScript, and system-library dependencies retain their own licenses.
`DEPENDENCY-LICENSES.md` is generated from both exact locked Cargo workspaces
for the supported x86_64 Linux target and from the Tauri npm lockfile. It
includes the dependency metadata and license files present in downloaded
packages. Regenerate and review it for each release; packages whose published
archive omits a standalone license file remain explicitly listed for manual
upstream verification.

Native webview configuration directly uses `webkit2gtk` 2.0.2's supported
settings getter/setter. This MIT-licensed binding was already in the locked
production Tauri dependency graph and the generated inventory above retains
its license text. The direct dependency edge introduces no new crate or copied
upstream source.

The private Steam launch bridge uses the `nix` crate's safe `SO_PEERCRED`
wrapper. `nix` is MIT-licensed; its upstream copyright and license text must be
included by that generated release dependency inventory.

The Tauri workspace embeds unmodified Noto Sans and Noto Sans Mono TTFs under
SIL OFL 1.1; the included Noto notice also covers these original fonts.

The embedded web frontend uses `@tauri-apps/api` under its Apache-2.0 OR MIT
license choice. Both upstream license texts are retained under
`output/tauri-redunar/licenses/tauri-api` and accompany the binary packages.

The local artwork reader directly uses the already locked `libc` 0.2.189 crate
for Linux no-follow/nonblocking file-open flags. Its MIT / Apache-2.0 license
choice is compatible with GPL-3.0-or-later. Both upstream texts are retained in
`output/tauri-redunar/licenses/libc` and included in this local RPM. No upstream
source was copied or modified. This does not replace the full release inventory.

Steam artwork is read automatically at runtime from the user's existing local
cache when available and preserved in Redunar's private artwork store for later
display, including after uninstall. These remain user-local third-party game
assets, not newly licensed bundled artwork.
No game posters, banners, or fictional game images are included in the package;
missing, unsupported, or oversized artwork falls back to Redunar's neutral icon.

Media preparation/export invokes externally installed FFmpeg/FFprobe. Embedded
WebKit playback uses the distribution's GStreamer libav plugin. These are runtime
package requirements, not copied/bundled source or codec binaries. The reviewed
Fedora/RPM Fusion FFmpeg/freeworld providers declare GPL-3.0-or-later/GPLv3+;
the installed GStreamer libav provider declares LGPLv2+, compatible with this
GPL-3.0-or-later project. The providers retain their own packaged notices. Other
distributions' selected providers must be reviewed rather than inheriting this
specific package inventory as a universal license statement.
