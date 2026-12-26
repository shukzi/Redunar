# Task brief

- What problem does the change solve? What observable result proves it?
- Which branch and worktree will you use? Record the target, verified base
  commit and any uncertainty about its freshness.
- What is in scope? What will wait?
- Which component owns the decision? Trace the production entry points.
- What must survive failure, cancellation, cleanup or restart?
- Which settings, hardware capabilities or permissions are affected?
- Which [checks and reviews](../../CONTRIBUTING.md#checks-and-review) apply?
  Include one failure case and one behavior that must stay unchanged.
- Which manual checks need hardware, installation or network access?
  Record their effects and any limits on running them.
- How can the change be reversed safely?
