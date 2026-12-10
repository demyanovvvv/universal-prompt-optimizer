# Universal Prompt Optimizer v5.21

**Language:** English · [Русский README](README.ru.md)

**Quick links:** [Usage guide](USAGE.md) · [Installation](#installation) · [Commands](#universal-commands) · [OpenCode settings](#opencode-tui-controls) · [Compatibility](COMPATIBILITY.md) · [Configuration guide](DECISION-GUIDE.md) · [Changelog](CHANGELOG.md)

Local, model-aware prompt shaping for coding agents. The active adapter selects
concise guidance for the resolved model while preserving user intent, constraints,
required checks, requested output, and approval boundaries.

Write a natural request. Clear requests stay unchanged or lean; complex tasks
receive only the task-relevant structure needed for reliable execution. The
optimizer works in the active agent turn, without a separate optimizer LLM call.

It is local by design: no hidden network calls, no telemetry, and no raw prompt
persistence as metrics. Host permissions and user constraints remain authoritative.

## Core capabilities

- **Adaptive preflight:** PASS keeps precise requests lean, LIGHT adds a missing
  boundary, and FULL builds a concise brief for complex tasks.
- **Exact model routing:** 40 internal profiles cover supported OpenAI, Claude,
  DeepSeek, GLM, Gemini, and other models. Unknown or ambiguous IDs follow the
  configured `generic` or `skip` policy without guessing a model variant.
- **AUTO / PREVIEW / OFF:** choose silent adaptation, review before execution,
  or disabled automatic optimization. PREVIEW guarantees depend on the host;
  OpenCode v1 provides advisory confirmation.
- **OpenCode controls:** a compact status indicator, a native command-palette
  menu with current setting values, and session/project/global save targets.
- **Local-only operation:** no telemetry or hidden network calls; prompt text is
  not persisted as metrics. Host permissions and user constraints remain authoritative.
- **Repeatable installation:** project/global installs, atomic writes, rollback,
  read-only diagnostics, and cleanup of stock legacy model commands while
  preserving custom instructions and unrelated commands.

## Supported agents

OMP (Oh My Pi), OpenCode, Pi, DeepSeek Harness, Gemini CLI, Cursor, Claude Code, OpenAI Codex,
GitHub Copilot CLI, and Windsurf. Native model visibility and PREVIEW capabilities vary by adapter;
see the [compatibility matrix](COMPATIBILITY.md).

See the [OMP adapter guide](adapters/omp/README.md) for package installation, commands, and approval limitations.

For DeepSeek Harness, `--scope global --agents deepseek-harness --auto` (alias `dsh`) installs and registers a native Desktop plugin with an icon and English/Russian display text. In the Components list it uses the short ID `prompt-optimizer`; the installed package and profile dependency remain `universal-prompt-optimizer`. Project-scope CLI launches retain the explicit `.dsh/prompt-optimizer.patch.yml` overlay. Uninstall removes only Harness entries recorded as installer-owned. See the [DeepSeek Harness guide](adapters/deepseek-harness/README.md).

## Universal commands

| Command | Purpose |
|---|---|
| `/prompt <task>` | Detect the active model, optimize the request, and execute the task. |
| `/prompt-only <task>` | Return only the optimized reusable prompt. |
| `/prompt-optimizer` | Inspect or change optimizer settings. |

OpenCode installs only these three general-purpose command files. Native TUI
controls also expose `/po` and `/po-status`. Separate Opus, Fable, and other
model-specific commands are unnecessary: profiles are selected internally.

## Quick start

```bash
chmod +x install.sh verify.sh
./install.sh          # English wizard
./install.sh --ru     # Russian wizard
./verify.sh --ru      # optional package self-check
```

For OMP's user-wide plugin, run `omp plugin link ./adapters/omp` from the release folder and restart OMP. Verify with `omp plugin list`. It appears as `universal-prompt-optimizer`. The [OMP guide](adapters/omp/README.md) covers project-only installation and migration from the standalone extension.

### First task

With automatic integration enabled, send an ordinary request:

```text
Fix the failing login test. Preserve the public API and run the relevant tests.
```

In OMP and OpenCode, use `/prompt-only <task>` to obtain a reusable prompt without
executing the task, or `/prompt <task>` for manual optimization and execution.
In OMP, `/prompt-optimizer status` inspects the extension and
`/prompt-optimizer auto|preview|off` changes the mode for the current session.
Use `/po-status` to inspect native integration and `/po` to open settings.
Commands vary by host; see the [usage guide](USAGE.md) for examples, configuration,
updates, removal, and troubleshooting.

## Models

GPT-6.2 Astra (`gpt-6.2-astra`), GPT-6.2 Sol (`gpt-6.2-sol`), GPT-6 Astra, GPT-6.1 Sol (`gpt-6.1-sol`), GPT-6.1 Terra (`gpt-6.1-terra`), GPT-6 Cyber (`gpt-6-cyber`, access-controlled), GPT-6 Sol (`gpt-6-sol`, short alias `sol`), and GPT-6 Luna (`gpt-6-luna`, short alias `luna`). GPT-6.2 uses exact versioned IDs; the older `astra` and `sol` aliases continue to select GPT-6, not GPT-6.2. GPT-5.6 Terra remains `terra`; legacy GPT-5.6 Sol/Luna remain available as `gpt-5.6-sol` / `gpt-5.6-luna`, with `gpt-5.6` preserved as a GPT-5.6 Sol alias.

Model aliases are internal routing data. Unknown or ambiguous models follow
`unsupportedModel=skip|generic`; they are never assigned a guessed vendor profile.

### Z.ai / GLM
GLM-5.2; GLM-5.3; GLM-5.3-Flash; GLM-5.3-FlashX (`glm-5.3-flashx`, separate from Flash).

### DeepSeek
DeepSeek V4.1 Flash; DeepSeek V4 Flash; DeepSeek V4 Pro.

V4.1 Flash uses one profile for `deepseek-v4.1-flash`, `deepseek-flash`, and `deepseek-v4.1-flash-1017`. The `-1017` spelling is an optimizer snapshot alias; the official API serves the current snapshot as `deepseek-flash`. Historical V4 Flash and V4 Pro IDs retain their separate optimizer profiles; provider-side retirement or redirection does not silently change that routing contract. A bare `deepseek-v4` is ambiguous and follows the configured unsupported-model policy.

### Anthropic / Claude
Claude Fable 5.2 (`claude-fable-5.2` / vendor spelling `claude-fable-5-2`); Fable 5.1; Fable 5; Opus 5.5; Opus 5; Opus 4.8; Sonnet 5.5; Sonnet 5.

### Other
Kimi K3.1 Pro (`kimi-k3.1-pro`); Kimi K3; MiniMax M3.1 Flash (`minimax-m3.1-flash`); Muse Wonder (`muse-wonder`, vendor ID `muse-wonder-1.0`); Muse Spark 1.3; Hy4-preview; Qwen3.8-Max (including 0902/dated aliases); Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`); Gemini 3.8 Flash; Gemini 4 Hydrogen, Carbon, Neon and Argon (`gemini-4-hydrogen`, `gemini-4-carbon`, `gemini-4-neon`, `gemini-4-argon`); Grok 4.6.

The 40 profiles share the same canonical registry across all ten supported adapters. Provider-qualified IDs such as `openai/gpt-6.2-astra` resolve by their exact model leaf where the host exposes it. GPT-6.2 Astra/Sol, GPT-6.1 Sol/Terra, GPT-6 Cyber, GPT-6 variants, Gemini 3.5/3.8 and Gemini 4 variants, GLM FlashX/Flash, Kimi K3.1 Pro/K3 and Muse Wonder/Spark remain distinct; aliases and unknown variants are never guessed. The optimizer selects prompt guidance, not the host's model, provider access or API settings. Profiles distinguish model-specific sources, inherited family practices and derived heuristics; see [source provenance](SOURCES.md). Thinking, sampling, caching and tool-history requirements stay in separate harness notes.

## Modes

Shared config (project):

`.prompt-optimizer.json`

### AUTO — recommended
```json
{
  "schemaVersion": 1,
  "behavior": "auto",
  "scope": "all",
  "qualityGate": "adaptive",
  "unsupportedModel": "generic"
}
```

### PREVIEW
```json
{
  "schemaVersion": 1,
  "behavior": "preview",
  "scope": "all",
  "qualityGate": "adaptive",
  "unsupportedModel": "generic"
}
```

### OFF
```json
{
  "schemaVersion": 1,
  "behavior": "off",
  "scope": "all",
  "qualityGate": "adaptive",
  "unsupportedModel": "generic"
}
```

`scope: "first"` restores first-user-turn-only behavior from v4.

Shared `.prompt-optimizer.json` and OpenCode config preserve the selected
`qualityGate=adaptive|pass|light|full`. Legacy boolean `true` remains accepted
as adaptive and `false` as PASS. Instruction adapters read current project
settings before global settings, with installer defaults as fallback. Gemini
automatic preflight requires a per-turn hook eligibility signal. Global Gemini
hooks execute the home-installed script independently of project cwd.

For OpenCode, `adaptive` selects PASS for precise prompts, LIGHT for incomplete
or planning/research work, and FULL for complex, security-sensitive, migration,
or consequential work. Pinned `pass` leaves precise prompts unchanged and uses
only minimal normalization for incomplete requests; `light` and `full` select
those exact gate levels.

### OpenCode TUI controls

When automatic integration is enabled for OpenCode, the installer adds the
server plugin under `.opencode/plugins/prompt-optimizer/`, the native TUI plugin
under `.opencode/plugins/prompt-optimizer-tui/`, and registers the latter in
`.opencode/tui.json`. Global installation uses the corresponding paths under
`~/.config/opencode/`.

- The local TUI chip shows `● PO AUTO`, `◐ PO PREVIEW`, `○ PO OFF`, or
  `! PO CONFIG` for an invalid configuration and safe OFF fallback. A trailing
  `*` marks settings saved to the Session target in the TUI.
- `/prompt-optimizer status` shows resolved settings and privacy-safe counters.
- `/prompt-optimizer explain` shows the latest action and reason without prompt
  text or hidden reasoning.
- `/prompt-optimizer on|off|preview|first|all|pass|light|full|adaptive|reset`
  changes only the current OpenCode session; edit JSON explicitly for persistent
  configuration.
- `Ctrl+P` opens the OpenCode command palette, where the `Prompt Optimizer`
  group provides a structured menu, settings, and status. Each menu row shows the
  current value of that setting as a subtitle.
  `Ctrl+Shift+P` opens the settings dialog directly. Behavior, scope, quality gate, and
  unsupported-model handling can be saved to the current session, the project,
  or the global OpenCode configuration.

## How AUTO behaves

```text
natural user request
      ↓
resolved active model (where harness exposes it)
      ↓
quality gate: PASS / LIGHT / FULL
      ↓
model developer practices + task needs
      ↓
minimal optimized execution brief
      ↓
execute in the SAME model turn
```

No second “prompt rewriting model” call is required.

## Installation

### Commands at a glance

| Task | Linux / macOS | Windows PowerShell | Notes |
|---|---|---|---|
| English installation | `./install.sh` | `py -3 install.py --agents all --auto` | Choose local/project or global/current-user installation |
| Russian installation | `./install.sh --ru` | `py -3 install.ru.py --agents all --auto` | Same installer API and adapter contents |
| Non-interactive installation | `./install.sh --scope project --agents all --auto --yes` | `py -3 install.py --scope project --agents all --auto --yes` | Suitable for CI and scripts |
| Preview / dry-run | `./install.sh --agents all --dry-run --yes` | `py -3 install.py --agents all --dry-run --yes` | Shows planned changes without writing |
| Uninstall | `bash ./uninstall.sh` | `py -3 uninstall.py` | Choose local/global; removes package files, backups, state and managed blocks |
| Verification | `./verify.sh` | `py -3 tools/selfcheck.py` | Full project self-check; see checks below |
| OMP plugin (user-wide) | `omp plugin link ./adapters/omp` | `omp plugin link ./adapters/omp` | Keep the linked release folder in place |

Python 3.10 or newer is required. On Linux and macOS, the shell launcher is
the recommended interactive entry point; on Windows, Python installation and
uninstallation ask for local/global scope and the project path. Explicit
`--scope project|global` or `--yes` skips that question; without a terminal the
default is project scope. To use the full settings wizard on Windows, run
`./install.sh` from Git Bash. Add `--lang ru` to `install.py` when a script
needs to select the Russian UI without using the dedicated wrapper.

### Updating and removing an installation

Re-run the installer from the new release folder in the **same scope** to update
to that folder's `VERSION`. It displays the previous and target versions and
replaces package files, including obsolete files recorded by earlier installs.
Python and non-wizard Bash runs retain native integration and current shared-config
settings unless explicitly overridden. Global installation without `--agents`
auto-detects agents from PATH and known home/application directories and adds them
to previously installed adapters. Registered Windows DeepSeek Harness desktop
installations are also found at their actual install location, even outside PATH.
Project updates retain the recorded adapter set.
Use `--agents` for an explicit selection or `--agents all` for all supported adapters.
If no agents are detected or recorded, no files are installed. `--list-agents` shows
the read-only detection results; `--detect-agents` also enables detection explicitly
in project scope. The full Bash wizard applies its reviewed choices. No release is downloaded.

Installation metadata contains version, adapters, settings and package file
paths, never prompts: `.prompt-optimizer-install.json` in projects, or
`~/.config/prompt-optimizer/install.json` globally. Older installs without this
metadata are supported; their version is reported as not recorded until reinstall.

```bash
# Update the global installation from this release folder
bash ./install.sh --scope global --yes
# Remove the global installation without questions
bash ./uninstall.sh --scope global --yes
# Preview removal from a particular project
python install.py --uninstall --scope project --project /path/to/project --dry-run
```

On Windows use `py -3 install.py --scope global` to update and
`py -3 uninstall.py --scope global` to remove. Add `--lang ru` for Russian output.
Uninstall removes modified package-owned files, registrations, managed blocks,
installer backups, runtime state/locks, metadata and empty installation directories.
Only files recorded in the inventory for the selected installation are removed
after edits; a same-named file that was never installed is retained, and a legacy
install without metadata is cleaned only where a byte-identical package copy or
the TUI ownership marker establishes ownership. Unrelated files, hooks, JSON
fields and text outside managed blocks are preserved. Files created by the
installer that contain only JSON scaffolding are removed; pre-existing shared
configuration files are retained. Repeated removal is safe.

### Normal installation — no flags

```bash
chmod +x install.sh
./install.sh
```

The wizard performs agent auto-detection first. A typical screen is:

```text
1/4  Agent auto-detection
------------------------------------------------------------
  [x] OpenCode               detected
  [ ] OpenAI Codex           not detected
  [x] Cursor                 detected
  [ ] Pi                     not detected
  [x] Claude Code            detected
  ...

Found: OpenCode, Cursor, Claude Code

  1) Install for detected agents  [recommended / Enter]
  2) Install for ALL supported agents
  3) Choose agents manually (multi-select)
  4) Re-scan
  q) Cancel
>
```

So the common case is just **Enter**: all agents actually found on the machine are preselected automatically. If no supported agent is detected, the installer does not fail; it immediately offers manual multi-select or installation for all supported agents.

The launcher checks Python and the adapter manifest before the wizard presents
adapter detection/selection, installation location, settings and final review.
Installation then prints a result summary. Cancellation
at a prompt exits without applying changes. Re-running the installer is
idempotent: managed entries are merged without duplicating them and unrelated
user content is preserved. Use `--dry-run` to preview either a first or repeat
installation.

### Manual multi-select

```text
1) [x] OpenCode
2) [ ] OpenAI Codex
3) [x] Cursor
4) [ ] Pi
5) [ ] Claude Code
6) [ ] Gemini CLI
7) [ ] GitHub Copilot CLI
8) [ ] Windsurf

a) Select ALL
n) Clear ALL
d) Reset to auto-detected
Enter) Continue with checked agents
```

You can toggle several numbers at once, for example `1 3 5 8`.

### All settings are available inside `install.sh`

The console wizard exposes all current installer settings:

1. **Installation location** — Project / Global and project path.
2. **Agent set** — detected / ALL / manual multi-select / re-scan.
3. **Automatic/native integration** — ON or OFF (skills/commands only).
4. **Behavior** — AUTO / PREVIEW / OFF.
5. **Prompt scope** — every user turn / first user turn only.
6. **Quality gate** — Adaptive (`PASS → LIGHT → FULL`), Pass (preserve precise requests; minimal normalization otherwise), Light, or Full.
7. **Unknown model** — SKIP model-specific adaptation / use GENERIC neutral profile.
8. **Backups** — ON / OFF.
9. **Dry-run** — write normally / show changes without writing.

The final review screen shows the complete configuration and lets you return to **agent selection**, **settings**, or **installation location** before pressing Enter to install.

### AUTO / PREVIEW / OFF

- **AUTO** — adapt silently only when useful, then execute.
- **PREVIEW** — show the optimized prompt first and request confirmation where the agent exposes a confirmation UI. This is a host-enforced execution barrier only when the selected agent explicitly provides one; otherwise it is model-guided and must be treated as advisory. OpenCode v1 currently uses the advisory form.
- **OFF** — keep the adapter installed but disable automatic optimization.

This is separate from **Automatic/native integration = OFF**, which installs only the shared skills/commands and does not install automatic hooks/plugins/rules at all.

### Optional advanced/CI flags

Normal users do not need these. They are retained for repeatable automation and CI only:

```bash
./install.sh --detect-agents --auto --behavior auto --yes
./install.sh --agents opencode,cursor,pi --behavior preview --yes
./install.sh --agents all --quality-gate adaptive --yes
```

Run `./install.sh --help` for the automation interface.

`install.py` provides the backend and interactive scope selection;
`install.sh` provides the full settings wizard. Use explicit scope and `--yes`
for unattended runs.
On Windows, `install.ru.py` is a localized direct entry point to the same API.

### Diagnose and uninstall

```bash
./install.sh --scope project --project . --doctor
./install.sh --scope project --project . --uninstall --dry-run --yes
./install.sh --scope project --project . --uninstall --yes
```

Uninstall removes installer-owned files even when their contents were edited,
including installer backups. Only artifacts recorded in the installation
inventory for the selected scope are claimed: a same-named file that was never
installed (for example an unrelated project Windsurf rule) is left alone. A
legacy install without metadata is cleaned only where a byte-identical package
copy or the TUI ownership marker establishes ownership. Managed Markdown blocks
and hook entries are removed without deleting surrounding user content or
unrelated JSON fields. Ambiguous pre-existing config containers such as a
version-only `settings.json` are retained. The OpenCode TUI copy carries a local
ownership marker so uninstall does not claim a pre-existing plugin at the same
conventional path. Re-running install updates managed files to the current
package version.

### Development checks

CI checks routing, adapter compatibility, installer lifecycle, and strict safety coverage
for synthetic prompt-injection, destructive-action, and secret-preservation fixtures.
See [TESTING.md](TESTING.md) for the full verification matrix.

```bash
npm ci
npm run verify        # portable self-check (Node + Python, no bash/WSL needed)
npm run verify:bash   # canonical bash self-check (Linux/macOS/Git Bash)
npm test
npm run verify:ts
npm run test:runtime
python -B evals/run.py
```

### Choosing a configuration

See `DECISION-GUIDE.md` for a task-oriented guide to picking the agent,
behavior, quality gate, scope, and unknown-model policy, plus troubleshooting.
The machine-readable adapter contract is `adapters/capability-matrix.json`.

## Automatic model routing

Model profiles are selected automatically from the exact active model when the adapter exposes it. Unknown or unavailable models use the neutral structured fallback; they are never guessed into a vendor-specific profile. User installations expose only the general-purpose `prompt`, `prompt-only`, and `prompt-optimizer` commands.

## Developer-practice principle

Profiles follow `official model-specific > official family > official API/harness > explicitly marked derived heuristic`. See `SOURCES.md` and each profile. A model's reasoning effort or cache/history setting is not faked with prompt phrases; use the `harness-*.md` files.

## Agent capability details

See `COMPATIBILITY.md` and each `adapters/<agent>/README.md`.
