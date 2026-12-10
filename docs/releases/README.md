# Release notes

Before tagging a release, add `<tag>.md` containing the reviewed notes
for that GitHub release. The title is exactly `<tag>`. Include changes, meaningful
limitations, and migration/recovery information. The publish job requires the file
at the qualified commit. Do not fabricate acceptance evidence or copy old results.
See [the release procedure](../RELEASING.md).

Use short bullets that describe what changed for the user. For a bug fix, name
the problem the release resolves:

```md
- Fix blank windows caused by missing WebKit audio plugins.
```

Start with a direct verb such as Fix, Add, or Improve. Explain the cause or
affected systems when that helps users understand the change. Preserve support
limits and any migration, recovery, or restart steps users need.
