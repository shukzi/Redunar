<p align="center">
  <img src="assets/branding/redunar-logo-256.png" width="96" height="96" alt="Redunar app icon">
</p>

<h1 align="center">Redunar</h1>

<p align="center"><strong>Instant replay and in-game metrics for Linux.</strong></p>

<p align="center">Save recent gameplay, trim your clips, and track performance.</p>

<p align="center">
  <a href="https://github.com/shukzi/Redunar/releases/latest"><img src="https://img.shields.io/github/v/release/shukzi/Redunar?label=release&amp;color=b93646" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0%2B-647379" alt="License: GPL-3.0-or-later"></a>
</p>

<p align="center">
  <a href="https://github.com/shukzi/Redunar/releases/latest">Download</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="https://discord.gg/n5UkDEMQMX">Discord</a> ·
  <a href="https://github.com/shukzi/Redunar/issues/new/choose">Report a bug</a>
</p>

[![Redunar Overview and Compact in-game overlay with sample readings](assets/branding/redunar-github-banner.png)](https://redunar.com/#install)

## Features

| Feature | Details |
| --- | --- |
| **Instant Replay** | save recent gameplay from a rolling buffer. |
| **In-game overlay** | view FPS, frame times, and system metrics. Customize colors, layout, and detail. |
| **In-app playback** | play back, trim, compress, and export clips. |
| **Session history** | compare frame pacing, temperatures, and load across each session. |
| **Game profiles** | use global defaults or customize settings for individual games. |

## Install

For x86_64 Linux with compatible AMD/RADV or NVIDIA graphics and native Steam.
See [hardware support](docs/HARDWARE-SUPPORT.md) for requirements and current limitations.

```sh
curl --proto '=https' --tlsv1.2 -fsSL https://redunar.com/install.sh | sh
```

The installer selects your distribution’s package format, verifies the
signed release manifest, and installs through your system package manager.
If Redunar is already installed, the terminal menu offers **Update Redunar**
and **Uninstall Redunar**.

With Wget:

```sh
wget --https-only -qO- https://redunar.com/install.sh | sh
```

When uninstalling, choose whether to keep or delete Redunar's configuration.
Deleting configuration also removes the game library and session history.
Both choices keep saved replays and their folder.

## Getting started

For a native Steam game:

1. Open Redunar and scan for installed games in Library.
2. Select your games. Choose **Yes** to set up launch options and restart
   Steam if it’s running. Choose **No** to add games without setting up Steam.
3. After setup, launch the game from Steam or Redunar.

Use **Library → ••• → Manage Steam integration** to set up more games, remove
integration or cancel pending changes. Choose **When Steam closes** to defer
setup without restarting Steam. If Redunar is closed when Steam exits,
open Redunar while Steam is closed to apply pending changes.

Automatic setup requires one native Steam account and leaves custom Launch
Options alone. If the saved field is empty, the dot on **More** points to
**Steam launch options**, where you can copy the command. You can also open **More → Edit launch settings** and
expand **Launch options**. Review any existing command in Steam under
**Properties → General → Launch Options** before pasting the Redunar command.

Replay and metrics depend on your GPU, game, and driver.
Flatpak Steam capture is currently unsupported.

## Documentation

- [Replay](docs/REPLAY.md) — recording, shortcuts, playback, and audio.
- [Hardware support](docs/HARDWARE-SUPPORT.md) — requirements and compatibility.
- [Redunar Engineering Standard](CONTRIBUTING.md#redunar-engineering-standard) — development, testing and pull request review.
- [Architecture](docs/ARCHITECTURE.md) — how Redunar works.
- [Interface design](docs/DESIGN.md) — controls, layout, and interaction.
- [Performance](docs/PERFORMANCE.md) — resource budgets and measurements.
- [Testing](docs/TESTING.md) and [real-game testing](docs/REAL-GAME-TESTING.md) — automated checks and live sessions.
- [Roadmap](docs/ROADMAP.md) — planned work.

## Feedback

Join the [Discord community](https://discord.gg/n5UkDEMQMX) for questions, ideas, and shared setups.

Bug reports and feature suggestions are welcome.
Use the [issue forms](https://github.com/shukzi/Redunar/issues/new/choose).

Contributions to the official repository are invitation-only.
See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## License

Redunar is licensed under [GPL-3.0-or-later](LICENSE).

See [third-party notices](packaging/THIRD-PARTY-NOTICES.md)
for dependency licenses and the [branding policy](TRADEMARKS.md)
for use of the Redunar name and logo.
