# Claude Code Project Instructions

@AGENTS.md

## Claude Code Notes
- Keep this file concise; move path-specific rules into `.claude/rules/*.md` with `paths:` frontmatter so they load on demand.
- Put hard read/command exclusions in `.claude/settings.json` (`permissions.deny`) rather than relying on prose instructions alone.
- Prefer `/compact` (or `/clear` after saving a checkpoint with `session-handoff`) when context nears your budget ceiling.
