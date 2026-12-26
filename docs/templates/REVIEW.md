# Change review

Use the [engineering standard](../../CONTRIBUTING.md#redunar-engineering-standard)
to decide which checks apply. Keep private evidence separate from the
[public summary](../../.github/pull_request_template.md).

- Record the target, base, final commit or source digest and complete diff.
- Trace the changed behavior through its owner, callers, storage and cleanup.
- For each acceptance criterion, record the command or observation, date,
  environment, expected result, actual result and evidence location.
- Check relevant failure paths, stale or duplicate requests, cancellation,
  restart, compatibility and recovery. Include visual evidence for UI changes.
- Record independent findings, resolutions and retests on the final revision.
- Identify skipped or failed checks. For an accepted pre-existing failure,
  record base evidence, impact, maintainer decision and follow-up owner.
- Explain recovery, including any data a revert cannot restore.
- State whether the change is ready or blocked and why. Give each deferred
  issue an owner and a condition for revisiting it.
