# OpenCode adapter — v5.20

Start with [Usage](../../USAGE.md) or [Руководство пользователя](../../USAGE.ru.md)
for installation, first tasks, settings, updates, and troubleshooting.

The server plugin uses OpenCode v1 `chat.message` and
`experimental.chat.system.transform` hooks, so the profile is selected from the
resolved model immediately before dispatch without relying on provider prefixes.
The plugin also keeps a separate native TUI target for compact status and
on-demand controls.

Config precedence includes project `.opencode/prompt-optimizer.json`, shared project `.prompt-optimizer.json`, global configs and environment overrides.

Recommended:
```json
{"schemaVersion":1,"behavior":"auto","scope":"all","qualityGate":"adaptive","unsupportedModel":"skip"}
```

Preview:
```json
{"schemaVersion":1,"behavior":"preview","scope":"all","qualityGate":"adaptive","unsupportedModel":"skip"}
```

Off:
```json
{"schemaVersion":1,"behavior":"off","scope":"all","qualityGate":"adaptive","unsupportedModel":"skip"}
```

Legacy `mode: first|all|off` remains accepted. PREVIEW instructs the active model to use OpenCode's `question` tool with `Выполнить` first/default; if the tool is unavailable it falls back to textual confirmation. No extra optimizer LLM call is made. In OpenCode v1 this remains advisory: the plugin API has no cancellable `tool.execute.before` result or host-level mutation barrier, so a model that ignores the preview instruction cannot be blocked by this adapter alone.

`qualityGate` accepts `adaptive`, `pass`, `light`, `full`, and legacy booleans.
In AUTO, pinned `pass` adds no guidance when the request is recognized as
precise; otherwise it adds only minimal normalization guidance.

The server stores only bounded, process-local session state and aggregate counters;
entries expire after 30 days and the map is capped at 200 sessions. Prompt text is
hashed for duplicate protection and is not persisted as metrics. A plugin reload or
OpenCode restart starts a new in-memory session store.

The TUI plugin is registered in `tui.json` as:

```json
{"plugin":["./plugins/prompt-optimizer-tui/prompt-optimizer.tsx"]}
```

It exposes `/po` for settings, `Ctrl+P` → command palette → the
`Prompt Optimizer` group (menu, settings, local status), and `Ctrl+Shift+P` as a
shortcut that opens settings directly. The palette menu is structured and shows
the current value of every setting as a subtitle. The compact status chip uses
`● PO AUTO`, `◐ PO PREVIEW`, `○ PO OFF`, or `! PO CONFIG`; `*` marks a setting saved
to the Session target in the TUI. The settings dialog can save Behavior, Scope, Quality gate,
and Unsupported model to Session, Project, or Global targets. Project settings
are stored in `.opencode/prompt-optimizer.json`, global settings in
`~/.config/opencode/prompt-optimizer.json`, and session settings in the bounded
per-session bridge under `~/.config/opencode/prompt-optimizer-sessions/`. Changes
to that file apply on the next turn. Temporary slash-command overrides take
precedence for the fields they set; `/prompt-optimizer reset` clears both kinds.
`/po-status` opens a native dialog for local settings and configuration validity.
It does not read in-memory server overrides or per-turn decisions. Use
`/prompt-optimizer status` for effective server settings, model/profile and
match-source diagnostics, and `/prompt-optimizer explain` for the latest decision.
OpenCode v1 PREVIEW remains model-guided, not a host-enforced execution barrier.

The installer deploys one shared `prompt-optimizer` skill and three Markdown
commands: `/prompt`, `/prompt-only`, and `/prompt-optimizer`. Per-model skills
and commands are obsolete; their profiles remain in the shared model registry.
Reinstallation removes legacy wrappers, including obsolete command
`.md.prompt-optimizer.bak` copies, only when their content matches the known
package templates. Custom replacements and backups of current commands are
preserved. `/po-status` is registered by the TUI plugin and needs no Markdown file.
Install output lists current resources with their purpose; cleanup operations
are not reported as installed resources, and `--dry-run` uses `would install`.
