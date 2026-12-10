# Oh My Pi plugin

Run from the extracted release folder or repository root. `omp plugin link` is user-wide; OMP does not support project-scoped local links.

```sh
omp plugin link ./adapters/omp
omp plugin list
```

The command creates a user-wide link and lists it as `universal-prompt-optimizer`. Keep the release folder in place. To point the plugin at a new release, run the link command from that release folder; restart OMP after linking. Linking replaces an existing registration with the same package name. To remove the registration, run `omp plugin uninstall universal-prompt-optimizer`.

`install.py --agents omp --auto --scope project` deploys a standalone extension under `.omp/extensions/prompt-optimizer/`. Use `--scope global` to deploy it under `~/.omp/agent/extensions/prompt-optimizer/`. OMP discovers these extensions directly.

Before linking the user-wide plugin, back up and move any existing standalone copies outside OMP's extension search paths. Check `~/.omp/agent/extensions/prompt-optimizer/` and `.omp/extensions/prompt-optimizer/` in each project where you installed the extension. A project with both copies can load the optimizer twice. Keep your existing `.prompt-optimizer.json` and `~/.config/prompt-optimizer/config.json` settings.

The extension appends model-aware shaping instructions to the existing system prompt. It never replaces the user's task, changes thinking/runtime settings, or grants tool approvals. AUTO executes with shaping; OFF adds no shaping. `/prompt-optimizer auto|preview|off|status` changes only process-local session behavior. Configuration is read from `~/.config/prompt-optimizer/config.json` and the project `.prompt-optimizer.json`; malformed configuration fails closed to OFF even when a session override exists. Unsupported models default to skip; explicit `unsupportedModel: "generic"` enables neutral shaping. Provider names do not select model profiles.
Quality gates shape prompts, not permissions: PASS preserves a precise request unchanged and otherwise uses only lean normalization; LIGHT adds only a missing high-value element; FULL is reserved for genuinely complex work and uses relevant context only. Adaptive selects among them from the task. The Pi runtime is canonical; OMP's self-contained runtime is generated from that source.

Configuration files are checked for metadata changes on each turn and reparsed only after a change, so edits and atomic replacements are picked up without repeating JSON parsing on every turn.

Model aliases recognized by the registry receive the same guidance as their canonical profile, including supported snapshot IDs and provider-qualified spellings.

`scope: "first"` means the first submitted agent-start turn in the extension session, including turns skipped because the model is unsupported or behavior is OFF. A lifecycle start with reason `revive` invalidates a pending preview without consuming the first turn. Factory-local state prevents OMP child sessions from inheriting another factory's overrides or counters. Shutdown clears state and session tracking is bounded.

## Manual commands

| Command | Result |
|---|---|
| `/prompt <task>` | Optimize and execute in an idle session. Uses the normal OMP turn and its approvals, including Prompt Optimizer PREVIEW when selected. |
| `/prompt-only <task>` | Return the optimized prompt without executing the task. Uses an ephemeral side turn with the active model and current conversation; the request itself forbids task execution and tool calls. |
| `/prompt-optimizer auto\|preview\|off\|status` | Inspect or change the mode for the current session. |

Both task commands use the configured quality gate and model routing even when automatic shaping is off or its first-turn scope is exhausted. They do not run with invalid configuration or when `unsupportedModel: "skip"` excludes the active model. `/prompt-only` requires OMP's ephemeral-turn API and makes a model request using the host's configured provider. The result is displayed in the host transcript but excluded from later model context.

## PREVIEW boundary

PREVIEW asks the model to call `prompt_optimizer_preview` before mutating or external work. The tool displays the exact proposed prompt for confirmation; declining opens an editor, and submitting non-empty edited text approves that text. Cancelling the editor rejects execution. A turn receives at most one interactive preview. Without an interactive UI, the tool returns an unavailable result instructing the model to print the prompt and wait for explicit confirmation.

Approval belongs to the current turn. Starting or reviving a turn, disabling PREVIEW, cancelling the tool call, or ending the turn or session invalidates an in-flight dialog. The tool returns immediately on invalidation, even if the client leaves its dialog open. Missing or unavailable dialogs prompt the model to print the proposal and wait for explicit confirmation.

This is a model-mediated workflow, **not a mandatory tool-execution sandbox**: the extension does not classify or intercept every mutating/external tool, cancel the agent loop, or enforce that subsequent work follows the approved text. Existing OMP approval boundaries remain authoritative. `hasUI` does not guarantee every RPC/ACP client implements confirmation or editor dialogs; unavailable dialogs cannot provide approval.

## Shaping experiments

Start OMP with one `--prompt-optimizer-experiment` value to compare a candidate with the current guidance. The flags apply only to automatic AUTO turns that are already eligible for shaping.

| Value | Candidate |
|---|---|
| `auto-pass` | Skip the system addition on adaptive turns that explicitly ask for a read-only explanation of one literal file path. The OMP event must identify a new prompt and contain no images. |
| `brief-light` | Shorten guidance for an explicitly configured LIGHT gate. |
| `brief-full` | Shorten guidance for an explicitly configured FULL gate. |
| `shared-guidance` | Use shared guidance in place of a recognized model's profile text. |

Compare one experiment at a time on the same task and model. Offline measurements can quantify system prompt size. Task success, provider tokens and end-to-end latency require an OMP run.

## Privacy and maintenance

The extension adds no network client, telemetry, or raw-prompt filesystem storage. Automatic shaping and `/prompt` need no separate model request to rewrite the prompt. Preview text and command output may appear in ordinary host session history. Session bookkeeping tracks turn eligibility and pending dialogs without retaining prompt text.

The Pi adapter contains the canonical shared runtime. OMP carries a generated, self-contained copy for deployment; regenerate/check it together with model-registry outputs. Runtime behavior coverage lives in `tests/omp-runtime.test.ts`; run `npm run verify:ts`, `npm run test:runtime`, and `npm run check:model-registry` after integration.
