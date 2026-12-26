# Release notes

Before tagging a release, add the reviewed notes to `<tag>.md`. Use the tag
as the GitHub release title. The publish job reads the file from the qualified
commit. Keep the matching AppStream entry consistent with the notes.

Lead with the changes that matter most to someone using Redunar. Describe
what they can do now or which problem the update fixes. For example, “Fix
blank windows caused by missing WebKit audio plugins.”

Keep each bullet focused on one change. Name affected systems when the
distinction matters. State support limits and explain any steps needed to
migrate, restart, recover or downgrade. Put a warning before the action
that could cause data loss.

Only report checks performed on the release in question. See the
[release procedure](../RELEASING.md) for qualification and publication.
