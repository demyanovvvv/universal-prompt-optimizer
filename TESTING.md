# Testing and verification

The repository uses a layered test strategy. Select the narrowest checks that cover the changed subsystem, then run the complete CI-equivalent sequence before a release or broad cross-cutting change.

## Change matrix

| Change type | Required focused checks |
|---|---|
| Python installer, filesystem, or lifecycle | `python -m unittest discover -s tests -v`; relevant installer/lifecycle tests; `npm run verify` |
| TypeScript plugin or runtime | `npm run verify:ts`; `npm run test:runtime` |
| Model registry or routing | `npm run generate:model-registry` when canonical data changes; `npm run check:model-registry`; `npm run test:registry`; relevant routing tests |
| Adapter implementation or manifest | `npm run test:adapters`; `npm run test:registry`; relevant installer/configuration tests |
| Prompt profile, evaluation case, or scoring | `npm run test:evals:strict`; `npm run test:evals:mock`; `npm run test:evals:baseline` |
| Configuration contract | Python installer tests; `npm run verify:ts`; `npm run test:runtime`; project/global and malformed-config coverage |
| Verification scripts or CI | `npm run verify`; `npm run verify:bash`; all directly affected checks |
| Documentation-only change | `npm run verify` when repository checks inspect the changed files |

Focused checks do not replace additional checks required by the specific change or by CI.

For task-outcome evaluation changes, run `python -B -m unittest discover -s tests -p test_task_outcomes.py -v` to check the acceptance rules against reference, failing, and unavailable observations.

## Interactive installer

- Bare `./install.sh` starts the English visual wizard.
- `./install.sh --ru`, `./install.sh ru`, `-ru`, and `--lang ru` select Russian; `--en` / `--lang en` force English.
- Agent auto-detection is the first step and detected agents are the default Enter selection.
- Zero-detection fallback automatically offers manual multi-select or ALL.
- Manual selection supports multiple numbers, `a` (all), `n` (none), `d` (reset to detected), and re-scan.
- Project/global location, automatic/native integration, AUTO/PREVIEW/OFF, all/first scope, quality gate, SKIP/GENERIC, backups, and dry-run are all configurable in-console.
- Final Review can return to agent selection, settings, or location before installation.
- Python install/uninstall and `bash ./uninstall.sh` ask for project/global scope when run in a terminal without `--scope` or `--yes`; project choice asks for its path. `q` cancels without writes.
- `--uninstall --interactive` uses the removal location/confirmation flow, not installation settings.
- Non-wizard Bash and Python updates preserve saved settings unless overridden; global defaults union locally detected and recorded adapters, while project defaults retain recorded adapters. The full Bash wizard applies its reviewed choices.

## Versioned install/uninstall lifecycle

`tests/test_install_cli.py` and `tests/test_install_state.py` cover scope selection,
automation, version reporting, current-config preservation, inventories in both
scopes, obsolete-file deletion, repeated complete removal, dry-run, rollback,
and rejection of inventory paths outside package-owned destinations.

`tests/test_agent_detection.py` covers PATH/home/application discovery without
launching agents and separation of global detection from project-local directories.
Global CLI checks cover fresh detected-only installs, adding newly detected adapters
on update, explicit selection, empty detection, read-only listing and config preservation.

`tests/test_windows_harness_detection.py` covers nonstandard registered Desktop
paths, quoted icon paths, stale registrations and missing Windows registry support.
Detection fixtures isolate the machine registry so local Desktop installs cannot
change test selection or cause writes to user application directories.

Run `python -m unittest discover -s tests -v`, `npm run verify`,
`bash -n install.sh uninstall.sh` and `npm run verify:bash` for launcher/lifecycle changes.
On Windows with WSL's `bash` unavailable, invoke Git Bash explicitly.

## Package/runtime checks

The managed adapter list lives in `adapters/manifest.json`; Python managed
configuration rules live in `config_contract.py`, with an equivalent pure
TypeScript contract in `adapters/opencode/plugin/config-contract.ts`.
`npm run check:model-registry` checks that OpenCode, Pi, and OMP routing data
was generated from `.agents/skills/prompt-optimizer/references/model-registry.json`.
It also checks the installed OMP runtime mirror against the canonical Pi runtime;
edit `adapters/pi/extensions/prompt-optimizer/runtime.ts`, then regenerate with
`npm run generate:model-registry` rather than editing the OMP copy.

The CI-equivalent local sequence is:

```bash
npm ci
npm run check:model-registry
npm test
npm run verify:ts
npm run test:registry
npm run test:adapters
npm run test:evals:strict
npm run test:evals:mock
npm run test:evals:baseline
npm run verify          # portable: Node + Python only
npm run verify:bash     # canonical bash script (Linux/macOS/Git Bash)
```

Both `verify.mjs` and `verify.sh` are thin launchers over a single source of
truth, `tools/selfcheck.py`, which holds every cross-platform check. Each
launcher only adds its environment-specific step: the Node launcher adds the
TypeScript build and OpenCode runtime tests, the Bash launcher adds `bash -n`.
`npm run verify` therefore runs identically on Windows without WSL; bash-only
checks are skipped with a warning when bash is unavailable and run under
`npm run verify:bash`. Shared checks can also be run directly, for example
`python tools/selfcheck.py installer-lifecycle`.

The canonical `CI` GitHub Actions workflow runs the same checks on Ubuntu and
Windows. It sets `PYTHONDONTWRITEBYTECODE=1` before Python checks so archive
hygiene remains deterministic. Windows runs the portable self-check; Linux runs
both the portable and bash self-checks.

## Evaluation baseline policy

Use deterministic cases and mock providers for repeatable local checks. A baseline
may be updated only when the intended behavior or scoring contract changed and
the new result has been reviewed. Never update a baseline only to hide an
unexplained regression; record the behavioral reason alongside the change.

## Reporting results

Record the exact command, environment when relevant, and pass/fail result. If a
check cannot run because a dependency or host tool is unavailable, report that
limitation explicitly and do not describe the overall verification as complete.

- Bash syntax: `install.sh`, `verify.sh`.
- Python syntax: installer, Cursor hook, Gemini CLI hook.
- JSON and JSONL syntax: every package file.
- TypeScript compile check: OpenCode plugin, Pi extension, and OMP extension via the pinned local `tsc`
  when dependencies are installed, or a compatible global `tsc`.
- Registry alignment: model profiles and native routing artifacts match the registry; user installs contain only the canonical optimizer skill and general commands.
- Archive hygiene: no `__pycache__` / `.pyc`.
- Stale runtime IDs from v5.2/v5.3 rejected.
- All-supported-agent installation dry-run.

## Provider evaluation workflow

The manual mock workflow produces a validated `matrix.json` artifact without
network access or secrets. It then compares that matrix against the committed
golden baseline (`evals/baselines/matrix.json`) with `evals.baseline_gate`, so a
regression in fixture coverage, mode joining, quality scoring, or report assembly
fails the workflow. Because the mock matrix is deterministic, the baseline stores
a duration-free fingerprint: per case and mode it keeps status, quality counts,
and a SHA-256 of the response instead of the response text, plus the aggregate
run/quality/metrics/trace blocks and the fixture digest. Regenerate it only for
intentional changes with `npm run update:evals:baseline`.

The manual real-provider workflow accepts that artifact name and its workflow run
ID as the baseline, compiles the OMP runtime, and verifies offline production
shaping before spending provider calls. Each mode then sends the same fixture
request with mode-specific production system guidance, and the candidate report
is written to the same `matrix.json` path before comparing the selected mode with
a required matching fixture digest. Cost thresholds are not claimed: the HTTP
adapter reports no price, so comparisons show `costCoverage`/`costUnavailable`
and only a provider with real priced `metrics.cost` can opt into
`--require-cost-metrics`. Both provider workflows upload their reports with
`if: always()` so a failed run still exposes the matrix, baseline-gate, or
comparison artifact.
- Real project-scope installation for all ten adapters.
- Existing Prompt Optimizer JSON plus unrelated custom fields survives an update.
- Cursor `scope=first`: first generation active, second inactive.
- Pi session state is keyed by session ID.
- Gemini CLI `scope=first`: first BeforeAgent active, subsequent user turn suppressed.
- Gemini CLI model observation: BeforeModel stores the exact `llm_request.model` without returning an `llm_request` override; a later BeforeAgent in the same session applies Gemini 3.8 Flash rules only on an unambiguous exact match.
- Gemini CLI unknown-model SKIP produces no optimizer context; GENERIC opts into neutral context.
 - OpenCode router precedence covers all canonical profiles, GPT-6 `sol`/`luna`, versioned GPT-5.6 Sol/Luna, Opus 5.5 before Opus 5, Fable 5.1 before Fable 5, GLM Flash before GLM 5.3, and no guess for bare `deepseek-v4`.
 - November 2026 routing coverage keeps all 40 profiles distinct, including GPT-6.2 Astra/Sol, GPT-6.1 Terra and access-controlled GPT-6 Cyber as exact IDs, Gemini 3.5 Flash-Lite, Gemini 4 Hydrogen/Carbon/Neon/Argon, Fable 5.2 before older Fable profiles, GLM FlashX separate from Flash, Kimi K3.1 Pro separate from K3, MiniMax M3.1 Flash, and Muse Wonder separate from Spark/Full. The requested DeepSeek V4.1 Flash `-1017` snapshot shares its existing profile. OpenCode, Pi, OMP and Gemini CLI hook checks cover exact/provider-qualified IDs and unsupported near-matches; prompt-profile checks do not claim host transport compatibility for signed histories.
 - Registry conformance covers canonical profiles, shared skills, universal OpenCode commands,
  OpenCode profile/hint maps, Pi model tokens, and canonical skill references.
- Deterministic Python unit tests cover project/global lifecycle,
  managed blocks/hooks, modified
  file preservation, custom JSON
  preservation, schema versions, registry consistency, and eval fixtures.
 - The static eval runner validates the current fixture set, including GPT-6 defaults and versioned
  GPT-5.6 compatibility, Astra completion, zero-context PASS, progressive disclosure,
  the November 2026 models, and required adversarial coverage. Executable OpenCode and Pi hook tests verify
  generation separation, supported aliases and `-latest`, and rejection of
  unknown variants and provider-name matches.
- The runtime eval suite executes machine-checkable routing, task-signal, gate,
  and action contracts for the adversarial fixtures through the OpenCode runtime;
  it does not claim to score provider model answers.
- `--doctor` is read-only; uninstall and uninstall dry-run are exercised after a
  real multi-agent installation and preserve surrounding user content.
- Cursor/Gemini runtime session maps are bounded and expire stale entries.
- OpenCode TUI install/uninstall preserves user plugins and unrelated `tui.json`
  fields; uninstall dry-run leaves the config and managed tree unchanged while
  reporting the planned cleanup.
- Shared and OpenCode quality gates preserve exact `adaptive/pass/light/full` values;
  legacy booleans remain accepted.
- Hook command planning covers global Gemini script location and Windows quoting.
- Gemini routing covers every canonical alias and supported profile output.
- Project Windsurf uninstall removes rules recorded in the installation inventory
  (including edited copies) and leaves a same-named rule that was never installed.
- Uninstall without installation metadata claims only byte-identical package
  copies or marker-owned TUI/plugin content; unrelated same-named files and
  user-owned sibling directories outside the package subtree survive.
- DeepSeek Harness checks deploy self-contained native bundles with canonical skills. Global automatic installation registers the Desktop dependency and bundle selection; project CLI installation retains its explicit overlay. Cover preserved disabled state, unrelated profile fields/patch text, malformed manifests, foreign-package collisions, rollback, locks, symlinks and dry-run in `tests/test_deepseek_harness_desktop.py` and the existing installer tests. Runtime tests exercise the installed JavaScript with captured model selection, all canonical aliases, unknown/generic routes, AUTO/PREVIEW/OFF, exact quality gates, malformed global/project configuration and durable first-turn scope across tool steps and resume. Icon and English/Russian display metadata use the host's package/locale APIs. The adapter uses no provider or telemetry clients; actual Desktop/host-service checks must be reported separately from deterministic service-contract tests.
- OpenCode session duplicate protection does not discard a new turn merely because
  its text matches the previous turn; the current prompt is reserved before the
  context hook and only committed as processed after the decision.

## One-command self-check

```bash
./verify.sh
./verify.sh --ru
```

## Representative installer checks

```bash
./install.sh --help
./install.sh --list-agents
./install.sh --detect-agents --dry-run --yes
./install.sh --agents opencode,cursor,pi --behavior preview --quality-gate adaptive --dry-run --yes
./install.sh --agents all --behavior auto --prompt-scope all --quality-gate adaptive --dry-run --yes
./install.sh --scope project --project . --doctor
./install.sh --scope project --project /tmp/upo-test --uninstall --dry-run --yes
npm test
npm run verify:ts
python -B evals/run.py
```
