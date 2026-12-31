# Developing Redunar

Redunar is open-source software licensed under GPL-3.0-or-later. Forks, bug
reports, and feature suggestions are welcome. Contributions to the official
repository are invitation-only.

## Bug reports and feature suggestions

Search [existing issues](https://github.com/shukzi/Redunar/issues) before opening
a new one. Use the [issue forms](https://github.com/shukzi/Redunar/issues/new/choose)
for bug reports and feature suggestions.

For bugs, include your Redunar version, system details, steps to reproduce, and
the expected and actual behavior. If you cannot reproduce a problem reliably,
describe what happened and how often. For suggestions, explain the problem you
want to solve, your current workaround, and the outcome you would find useful.

Reports are public. Share only relevant, redacted diagnostics. Omit personal
data, tokens, private recordings, and local filesystem paths. Report suspected
security vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

Pull requests are restricted to invited collaborators. If you are not an invited
collaborator, describe proposed improvements in an issue rather than submitting
a patch. Forking and developing your own version remain permitted under the
project license. A feature suggestion does not guarantee implementation or a
delivery date.

## Invited contributors

Work from the repository root. Read
[ARCHITECTURE.md](docs/ARCHITECTURE.md) and the affected product guide before editing.

## Redunar Engineering Standard

Every change needs a clear purpose, evidence that it works and a way to
recover if it fails. Apply the [review requirements](#checks-and-review)
to the behavior affected, even when the diff is small.

- **Keep one owner for each decision.** The UI keeps unsaved drafts. Native
  commands validate requests. Shared services own session and profile state.
  Trace a change from its production entry point through storage and cleanup.
  Preserve global defaults, per-game overrides and existing saved data.
- **Make failures recoverable.** Identify who owns each worker, file and device.
  Define what happens on cancellation, partial failure, retry and shutdown.
  Report missing data and unsupported capabilities honestly. Never discard a
  recording or a newer edit to make recovery easier.
- **Keep game work bounded.** Keep blocking work off presentation paths.
  Specify queue and memory limits and what happens under pressure. Measure
  changes against the relevant [performance targets](docs/PERFORMANCE.md).
- **Protect native boundaries.** Validate permissions and paths outside the
  webview. Pass literal process arguments. Explain why unsafe operations are
  valid, including lifetimes and thread ownership. Keep sensitive data out
  of diagnostics and review material.
- **Keep changes easy to review.** Give modules one clear responsibility.
  Separate unrelated cleanup and independently reversible changes. Explain
  why a new dependency is needed and check its source, license, advisories
  and update path. Keep required notices current.
- **Test the outcome.** For a fix, reproduce the failure on the base when
  practical and show that the same case passes after the change. For a new
  safeguard, show that valid input passes, invalid input fails and a missing
  prerequisite cannot produce a pass. A source text check alone cannot
  establish runtime behavior.

## One task, one branch

Keep `main` ready for integration. Start a focused `fix/`, `feat/`, `refactor/`,
`chore/`, or `spike/` branch from current `main`. Use short-lived branches; split
large features into independently reviewable steps. A spike ends with findings
and a separate decision about production work. Do not add a permanent develop
branch. Create a release stabilization branch only when concurrent work needs it.

Use the [task brief](docs/templates/TASK.md) to record the intended result,
scope and checks. Verify the target commit before branching. A local branch
named `main` may be stale. If the remote is unavailable, record the last
verified commit and recheck it before integration. Preserve unrelated work.

With a current `origin/main`, start from the repository root in a clean checkout.

```sh
git status --short
git rev-parse --verify origin/main
git switch --no-track -c fix/descriptive-name origin/main
```

For concurrent work, use separate worktrees and assign separate files to
each task. From `source/`, use this command instead of switching branches.

```sh
git worktree add --no-track -b fix/descriptive-name ../worktrees/descriptive-name origin/main
```

Run commands from the new worktree. Use Node.js 22.18 or later in the 22.x
series to match CI and satisfy the locked frontend dependencies.
Bootstrap locked dependencies with `npm ci`
in `output/tauri-redunar` and `cargo fetch --locked` for both Cargo manifests
before running the offline checks. These bootstrap commands download dependencies.
Never link another checkout's mutable build outputs into the worktree.

Native OpenGL capture also compiles a small C allocator against the Vulkan
headers. Install the distribution's C compiler, archiver and Vulkan development
package before building (vulkan-headers on Fedora, libvulkan-dev on Debian).
The helper loads the installed Vulkan driver at runtime; no CUDA toolkit or
separate NVIDIA SDK is needed for the Vulkan Video path.

## Prepare release images

Before the first release build, run this command with network access as the
same user who will run rootless Podman during qualification.

```sh
tools/bootstrap-release-images.sh
```

This caches the compatibility build layers and pulls the pinned Arch image.
Repeat the command if either image pin or the Containerfile changes, or if
Podman loses the cached images or layers. The compatibility build and Arch
packaging disable image pulls and container networking. Quick and full
validation do not require these images.

## Build and state isolation

| Output | Checkout-relative location |
| --- | --- |
| Validation targets | `.redunar-build/checks/root` and `checks/tauri` |
| Host native targets | `.redunar-build/native` |
| Debian compatibility targets | `.redunar-build/linux/native` |
| Source snapshot and binary manifests | `.redunar-build/linux` |
| Verification logs | `.redunar-build/reports` |
| Immutable candidate directories | `.redunar-build/candidates/<tag>-<commit>` |

The compatibility builder copies Git-visible working files into a temporary
snapshot, including uncommitted edits and non-ignored new files. It excludes
ignored caches/private files, refuses source symlinks, and never deletes host
Cargo targets. Its source manifest hashes the actual copied files. Locks allow
only one compatibility build and one validation run per checkout.
Frontend builds also record the working-source and asset hashes for the UI
fixture runner. Rebuild after changing source before running those fixtures.
In the exported container snapshot, `REDUNAR_SOURCE_MANIFEST` identifies the
manifest whose declared files and executable modes are verified before and after
the frontend build. Ordinary checkout builds use Git to enumerate source files.
Independent worktrees have independent outputs. Each container runs the exact
image ID produced by its own build; cancellation stops its container before
removing the source snapshot. Dependency download caches may be shared; mutable
frontend/build/package outputs must not be shared.

Keep the working tree fixed during acceptance. Do not run validation and native
frontend builds simultaneously in one checkout: both produce `ui/dist`. Use
another worktree for concurrent changes. Existing cache symlinks remain compatible;
do not share their mutable targets between worktrees. Direct ad hoc Cargo commands
are outside the validation wrapper's lock.

Ordinary tests use fake hardware and private fixture state. The local app runner
uses real user state; launch it deliberately as a manual check. Use the isolated
constructors/probes in [TESTING.md](docs/TESTING.md) for runtime investigations. Run only one hardware acceptance session at a time.
Never install a development package as an incidental build step.

## Checks and review

All changes to `main`, including maintainer and documentation changes, require
a pull request from a task branch. Direct pushes to `main` are not permitted.
Keep the branch up to date with `main` and wait for the **Validate source**
check from GitHub Actions to pass before merging. These protections apply to
administrators and block force pushes and branch deletion. Local validation
and review are still required.

```sh
tools/validate.sh quick   # syntax, formatting, both Cargo checks, frontend build and UI tests
tools/validate.sh full    # also both Rust test suites and strict Clippy
tools/validate.sh release # also compatibility build and package/release gate
```

Dependencies must already be available; Cargo validation is locked and offline.
CI runs [online advisory checks](SECURITY.md#dependency-advisories) during
setup. Dependency updates are deliberate changes. Locked builds do not check
for newer releases. For Tauri updates, compare the official stable Rust and JavaScript
releases, update the native manifest and both lockfiles, regenerate the license
inventory, and retain a known-good build for comparison. Validate the actual
native window, playback and cleanup in addition to the frontend. Rendering
comparisons must keep UI inputs, renderer flags and display backend matched;
an update alone is not evidence of improved frame pacing.

### Evidence for each change

Use `quick` during development. Run `full` before merging any implementation
change. The [validation workflow](.github/workflows/validate.yml) runs
`full` on pull requests, then runs the [integration checks](docs/TESTING.md#integration-checks).
These cover selected socket, media and WebKit fixtures. Run any other affected
suites separately. Hardware checks, endurance runs and release qualification
remain separate.

Apply every relevant row below. See [Testing](docs/TESTING.md) for commands and
fixture requirements.

| Change | Evidence to include |
| --- | --- |
| Documentation only | Check links, commands and consistency with the implementation. |
| Code or tooling | Test the intended result, a relevant failure and adjacent behavior that must stay unchanged. |
| UI | Build the production frontend, run relevant Node and WebKit suites and inspect the result visually. Check keyboard access and pending, failed and reverted edits where relevant. |
| Settings or storage | Test existing data, global and per-game behavior, interrupted writes, restart and recovery. State whether downgrade is safe. |
| Session, native or hardware paths | Test unavailable capabilities, cancellation, duplicate actions and cleanup. Document the actual hardware and driver for any [hardware claim](docs/HARDWARE-SUPPORT.md). |
| Replay buffering, retention, pressure recovery or packet accounting | Test byte and memory bounds, rollover, ordering and injected stalls. Run the paced endurance check and record retained duration, segment resyncs and sampled RSS. |
| Performance-sensitive work | Compare equivalent workloads and report measured costs, missing measurements and any missed target. |
| Packaging or updates | Check affected packages, contents, permissions and upgrade behavior. Distinguish package inspection from installed runtime tests. |
| Release candidate | Run `release` on the integrated candidate and follow the [release procedure](docs/RELEASING.md). |

### Check the pull request

Use the [PR template](.github/pull_request_template.md). Keep the three
headings in order. Complete each verification field on its own line.

- **Revision** identifies the tested branch commit. Use at least the first
  12 characters of its SHA. Update the evidence after pushing new commits.
- **Checks** names the commands or scenarios you ran.
- **Results** describes what happened. For a fix, explain the original failure.
- **Limitations** lists failed, skipped or unavailable checks. Write
  `None` if there are no known limits.

To check a draft locally, replace `PR_BODY_FILE` with the path to the
description outside the checkout. Use a verified target ref.

```sh
python3 tools/check-pr.py --base origin/main --body PR_BODY_FILE
```

On pull requests, **Validate source** checks the event’s target and branch
commits against the merge checkout before building. The branch must contain
the target commit and its tree must match the merge result. The check rejects
empty changes, whitespace errors and conflict markers reported by
`git diff --check`. It also checks the description for missing fields,
common placeholders and an outdated revision. Editing the PR reruns validation.

A passing check establishes that the fields are present. Reviewers must
confirm the evidence supports the change and resolve any reported failures.
Keep branch protection current so a newer target commit requires another
check.

### Review and merge decision

Review the complete change against its recorded base, including new files.
After committing, run `git diff --check BASE HEAD` with the recorded commit
in place of `BASE`. Use the [review record](docs/templates/REVIEW.md) and
summarize the result in the [pull request](.github/pull_request_template.md).
Keep local paths, private logs and identifying details out of the PR.

Each implementation needs an independent review of the final change.
Features and high-risk changes also need an independent check of the
acceptance criteria. Treat lifecycle, Replay, privilege, updater, package
and persisted-format changes as high risk. Test what a user would observe,
including what remains after a restart or failure.

Hold the merge if required evidence is missing, a required check fails,
or a material risk to users, data, permissions or recovery remains unresolved.
Resolve review findings with a fix and retest or explain why the evidence
rules them out. After substantive edits or conflict resolution, repeat the
affected reviews and required checks on the final candidate.

A maintainer may accept a pre-existing local failure only after confirming
it on the base and documenting its impact, the reason to proceed and who
will follow up. Record skipped and failed checks as such. An exception cannot
waive a required GitHub check. For deferred work, record the remaining risk,
owner and a specific condition for revisiting it.

Keep commits small and descriptive. Merge an accepted pull request into `main`,
retaining its useful history or using one reviewed squash commit. Do not
force-push shared history. Revert a faulty integration with a new commit.
Persisted data may need a separate compatible recovery path. Remove a
branch/worktree only after checking
for uncommitted work and confirming its result is retained.

## Documentation and releases

Update facts in their owning guide. Keep current guides concise and neutral.
Release notes may summarize user-visible changes; dated test evidence belongs
with the private qualification record and does not certify a later commit.

Follow the [release procedure](docs/RELEASING.md) to qualify candidates, configure
release controls, and publish reviewed packages.
