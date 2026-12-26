# Security policy

## Reporting a vulnerability

Please do not open a public issue for a suspected security vulnerability.

Use [GitHub's private vulnerability reporting](https://github.com/shukzi/Redunar/security/advisories/new)
for this repository.

Include the affected Redunar version or source commit, reproduction steps,
impact, and any suggested mitigation. Avoid including personal data, private
recordings, account identifiers, tokens, or local filesystem paths.

## Supported versions

Redunar currently publishes 0.x releases. Security fixes target the latest source
on `main` and the most recent published release. See
[Releases](https://github.com/shukzi/Redunar/releases/latest) for the current
release.

## Dependency advisories

The [shared CI setup](.github/actions/setup/action.yml) runs online checks
for pull requests, pushes to `main`, manual validation and release candidates.
[Weekly maintenance](.github/workflows/maintenance.yml) also audits the default
branch when no code has changed. Its dedicated advisory job skips the desktop
build dependencies and frontend installation.
Cargo-deny checks the locked Rust workspace and Tauri dependency graphs for
x86-64 Linux. npm audits the frontend lockfile, including development tools.
The checks run before npm installs packages.

A failed scanner, an incomplete npm report or a reported npm vulnerability
blocks the job. Cargo-deny errors block the job. Review maintenance warnings
separately. A finding can affect an existing dependency even when a change
does not touch a lockfile.

For each finding, identify the affected version, dependency path and whether
the affected code runs during the build or in the application. Test a targeted
update against the original failure. If a local patch already addresses the
finding, verify the patch and regression test. The [GLib backport](vendor/glib/REDUNAR-PATCH.md)
retains its upstream version and has separate source checks.

Keep unresolved findings visible. Document the scope, evidence, responsible
maintainer and expiry of any proposed exception before review. A passing
scan covers known advisories at the time of the check. It cannot establish
the safety of local patches or system packages.

The GTK3 and GLib macro crates use a [local build dependency
patch](packaging/THIRD-PARTY-NOTICES.md) for RUSTSEC-2024-0370. Both use
`proc-macro-error3` for compiler diagnostics. The original crate and its
unmaintained successor `proc-macro-error2` must stay out of the Tauri graph.
Run `python3 -m unittest tools.tests.test_dependency_security` to check the
overrides, lockfile and retained sources when updating either macro crate.
