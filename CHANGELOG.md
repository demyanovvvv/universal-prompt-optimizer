# Changelog

## Unreleased

## 5.21 — 2026-12-11
Release summary: v5.21 adds first-class OMP plugin-manager distribution, aligns native OMP and Pi runtime behavior, and strengthens evaluation integrity, adapter conformance, and release documentation.

- Registered Prompt Optimizer in the OMP plugin manager with `omp plugin link ./adapters/omp`; the Python installer continues to support project and global standalone extensions.
- Added opt-in OMP experiments for zero-addition AUTO PASS on precisely scoped read-only requests, shorter LIGHT and FULL guidance, and shared guidance across recognized models.
- Added offline task-outcome fixtures and OMP hook coverage for prompt delivery, native system sections, and system prompt size.
- Aligned model resolution across native adapters so exact IDs and aliases take priority over shortened fallbacks.
- OpenCode reads each configuration layer once per settings resolution; OMP and Pi reread configuration safely when content changes.
- Added exact fixture-byte digests, provider retry handling, OMP package conformance, and runtime coverage for the new distribution path.
- Refreshed English and Russian installation, compatibility, usage, and release documentation.

Release: [v5.21.0](https://github.com/demyanovvvv/universal-prompt-optimizer/releases/tag/v5.21.0).

## 5.20 — 2026-11-29
Release summary: v5.20 expands exact routing for recent GPT-6 and Gemini models, clarifies local-only prompt shaping and host approval boundaries, and refreshes installation and adapter documentation.

- OMP exposes native `/prompt` and `/prompt-only` commands. `/prompt` uses the normal execution turn and PREVIEW policy; `/prompt-only` returns a side-turn rewrite from the active model without forcing a tool-free transport.
- Added exact GPT-6.1 Terra, access-controlled GPT-6 Cyber, and Gemini 3.5 Flash-Lite profiles with synchronized routing across all adapters.
- Unified PASS/LIGHT/FULL guidance across the canonical skill and native Pi, OMP, Gemini CLI, and DeepSeek Harness paths; precise requests remain unchanged under PASS.
- Added the Gemini 4 Neon profile alongside Hydrogen, Carbon, and Argon, with exact routing and model-specific guidance kept separate from host/API controls.
- Refreshed English and Russian product descriptions, installation guidance, model counts, compatibility notes, and release metadata.
- Synchronized package, skill, adapter, runtime, and documentation version markers at v5.20.0.
- OMP and Pi select prompt guidance by the canonical registry profile, so supported aliases and snapshot IDs receive the same model-specific shaping.
- Installer removal now distinguishes recorded ownership from conservative legacy detection, repeated Gemini installs clean nested managed hooks, and rollback restores saved file modes.
- OpenCode rereads session settings each turn, normalizes legacy boolean quality gates, and reserves `/prompt-optimizer` for server commands. `/po` opens settings and `/po-status` reports local configuration.
- Pi and OMP cache validated configuration snapshots by file metadata, avoiding repeated JSON parsing while detecting edits and atomic replacements on subsequent turns.
- Real-provider evaluation uses production OMP shaping. Unapproved PREVIEW runs fail without provider calls; matrix comparisons require a fixture digest and explicitly report missing price data. Failed runs retain diagnostic artifacts.
- OpenCode pinned PASS leaves recognized precise requests unchanged and adds only minimal guidance otherwise. Added an offline OMP PASS/FULL system-prompt size comparison that does not call a provider.

## 5.18 — 2026-11-20
- Refreshed the shared Gemini 4 prompting recommendations without importing Gemini 3.8 Flash's quality gate.
- Synchronized package, skill, adapter, runtime, and documentation version markers at v5.18.0.

## 5.17 — 2026-11-20
- Added exact Gemini 4 Neon routing with dedicated prompt and host/API notes. Gemini 4 profiles now reflect Google's shared recommendations for clear objectives, relevant context, useful structure, conflict-free instructions and iterative evaluation without importing Gemini 3.8 Flash's quality gate.
- Synchronized package and adapter version markers at v5.17.0; the shared registry now contains 37 profiles.


## 5.16 — 2026-11-14
- Fixed duplicate package-name display in DeepSeek Harness: the component row now uses `prompt-optimizer` while package and dependency IDs remain `universal-prompt-optimizer`.
- Synchronized version markers and package metadata at v5.16.0; refreshed plugin descriptions, model counts, and Harness installation instructions.

## 5.15 — 2026-11-13
- Global DeepSeek Harness uninstall now removes the native registration, payload and legacy overlay only when valid installation inventory records ownership; untracked profile entries and backups remain untouched.
- Fixed global DeepSeek Harness uninstall to execute deferred native-tree cleanup, remove stale bundle selections after an owned dependency was removed, and preserve conflicting foreign dependencies. Transactional writes now track created parent directories, and failed first installs release profile locks before pruning newly created directories; malformed `null` dependency entries are rejected.

- Global Python/Bash installation now auto-detects locally available agents by default, adds newly detected adapters to recorded installations, preserves current settings, and reports read-only discovery through `--list-agents`. Explicit selection and project update behavior remain available; empty detection never silently installs every adapter.
- Detect Windows-registered DeepSeek Harness Desktop installations at their actual path, even outside PATH or the default directories; verify the registered executable without scanning drives or changing the application, registry, PATH or Harness data root.
- Added DeepSeek Harness as the tenth adapter: native Cordis prompt-section integration, exact per-step model routing from the canonical skill, AUTO/PREVIEW/OFF and durable first-turn scope, project/global installation, detection, dry-run and removal. Global automatic installation registers a native Desktop bundle with an icon and host-selected English/Russian metadata; project CLI installation uses an explicit `--patch` overlay. Existing user plugins, profile patches, approvals, reasoning and network settings are preserved; PREVIEW is textual/advisory.
- Added seven distinct profiles for Gemini 4 Hydrogen/Carbon, Claude Fable 5.2, GLM-5.3-FlashX, Kimi K3.1 Pro, MiniMax M3.1 Flash and Muse Wonder, bringing the shared registry to 34 profiles across ten adapters at v5.16. The unreleased GPT-6.2 profiles bring it to 36.
- Refreshed Gemini 4 Argon and DeepSeek V4.1 Flash guidance from current primary sources; added the user-requested `-1017` snapshot alias to the V4.1 Flash profile and corrected outdated DeepSeek V4 Pro redirection and Argon cache-threshold notes.
- Separated model-specific prompt advice, inherited family practices and derived heuristics from host/API reasoning, sampling, caching and tool-history requirements; documented source and effectiveness limits without adding model calls or changing host settings.
- Extended executable routing/hook contracts and deterministic evaluation fixtures for the new variants and snapshot. The mock baseline is intentionally extended for those fixtures; it is not evidence of measured model-answer quality.
- Added a native OMP (Oh My Pi) adapter with exact runtime-model routing, host-native schemas, session controls, advisory PREVIEW approval, and managed project/global installation and removal.
- Added the exact `gemini-4-argon` profile across supported adapters, using Google's Argon developer guide and clearly labeled shared prompting practices; separated runtime/API notes and preserved fallback for other Gemini variants.
- Adapted project instructions, all project-local skills, and reusable FULL/PREVIEW briefs for OMP system/session precedence and real file tools; documented version-matched Orca CLI discovery, embedded-page-only automation, native computer-use verification, and read-only research boundaries without changing user-global skills or runtime configuration.
- Synchronized package, skill, registry, adapter, runtime, and documentation versions at v5.15.0. Python and Bash installers use the shared `VERSION` and retain saved settings when updating in the same scope.

## 5.14 — 2026-10-12

- Improved Python installer output to list current resources with their purpose and individual command paths; cleanup operations are no longer reported as installed resources, and dry runs use `would install`.
- Reinstallation removes obsolete OpenCode command `.md.prompt-optimizer.bak` copies only when their content matches known package templates, preserving custom replacements and backups of current commands.
- Documented the shared OpenCode skill, three universal Markdown commands, native `/po-status`, and legacy cleanup behavior; added installer regression coverage.
- Synchronized current package, skill, registry, adapter, runtime, and documentation versions at v5.14.0.

Release: [v5.14.0](https://github.com/demyanovvvv/universal-prompt-optimizer/releases/tag/v5.14.0).

## 5.13 — 2026-10-11

- Added local/project and global/current-user scope selection to Python installation and both uninstall launchers, with explicit scope and `--yes` for automation.
- Added `uninstall.py` and `uninstall.sh` entry points for complete, repeatable removal in the selected scope.
- Track installed version, adapters, settings and package file ownership in local metadata; reinstall updates from the current release folder and removes recorded obsolete files transactionally.
- Preserve saved settings on Python/non-wizard Bash updates and remove installer-created JSON scaffolding, nested Gemini hooks, runtime ignore blocks, runtime locks, metadata and empty directories on uninstall.
- Added English and Russian usage guides with first-task examples, manual commands, configuration, updates, removal, and troubleshooting.
- Refreshed README introductions and project metadata around adaptive model-aware optimization, intent preservation, and no extra LLM calls; corrected Python scope-selection instructions.
- Removed the obsolete standalone migration guide and replaced historical onboarding with current usage instructions.
- Synchronized current package, skill, registry, adapter, runtime, and documentation versions at v5.13.0.
- Fixed Russian CLI output in redirected Windows streams and normalized Windows path assertions in installer tests.

Release: [v5.13.0](https://github.com/demyanovvvv/universal-prompt-optimizer/releases/tag/v5.13.0).

## 5.12 — 2026-10-10

- Reworked OpenCode controls into a native command-palette menu with current setting values, settings, and status; `/po-status` opens a native TUI dialog.
- Fixed migration cleanup for stock Opus/Fable command templates. OpenCode installs only universal `/prompt`, `/prompt-only`, and `/prompt-optimizer` command files, while custom instructions and third-party commands are preserved.
- Added project/global migration, dry-run, repeat-installation, preservation, and transactional rollback coverage for legacy command cleanup.
- Hardened OpenCode turn tracking, duplicate detection, and configuration override precedence to prevent stale context and session leakage across turns.
- Added structured prompt plans and modular analysis, risk, policy, and turn tracking while preserving user intent, exact-model routing, approval boundaries, and local-only operation.
- Made reinstall/uninstall lifecycle behavior consistent and corrected Gemini routing and preflight eligibility handling.
- Rewrote the English and Russian README introductions around current capabilities, universal commands, and installation; moved release history to this changelog and refreshed the project description.
- Synchronized package, skill, registry, adapter, runtime, and documentation version markers for v5.12.0.

Release: [v5.12.0](https://github.com/demyanovvvv/universal-prompt-optimizer/releases/tag/v5.12.0).

## 5.11 — 2026-09-29

- Added exact routing and a dedicated prompt profile for GPT-6.1 Sol (`gpt-6.1-sol`).
- Added exact routing and a dedicated prompt profile for Claude Sonnet 5.5 (`claude-sonnet-5.5`, alias `claude-sonnet-5-5`).
- Updated the shared Claude family guidance and existing Claude profiles using Anthropic's current prompting best practices.
- Propagated model-aware guidance across OpenCode, Pi, Gemini CLI, Cursor, Claude Code, Codex, GitHub Copilot CLI, and Windsurf.
- Extended Gemini CLI model observation to resolve supported OpenAI and Claude profiles while keeping unknown and ambiguous IDs on the neutral fallback path.
- Added routing and installer tests for exact IDs, aliases, latest suffixes, and unsupported near-matches.
- Increased the canonical registry to 26 profiles and updated package hygiene/version checks.

Release: [v5.11.0](https://github.com/demyanovvvv/universal-prompt-optimizer/releases/tag/v5.11.0).

## 5.10 — 2026-09-28

- Added a compact, color-coded OpenCode TUI status chip for AUTO, PREVIEW, OFF,
  GENERIC, and invalid-configuration states.
- Added native `Ctrl+P` → `Prompt Optimizer · Settings` controls with
  session, project, and global save targets.
- Added atomic, symlink-aware configuration writes that preserve unknown JSON
  fields and keep malformed configuration fail-safe.
- Added a per-session settings bridge shared by the TUI and OpenCode server
  plugin without triggering an extra model turn.
- Added `README.ru.md` and expanded OpenCode configuration documentation.

## 5.9 — 2026-09-27

- Reduced the user-facing command surface to `/prompt`, `/prompt-only`, and
  `/prompt-optimizer` for OpenCode.
- Removed model-specific OpenCode slash commands and manual model skills from
  user installations; model profiles remain available internally for exact
  automatic routing.
- Consolidated Pi session controls into `/prompt-optimizer auto|preview|off|status`.
- Made the neutral structured fallback the default for unknown or unavailable
  models, without guessing a vendor-specific profile.
- Added safe migration cleanup for unchanged legacy model commands and skills
  while preserving user-modified and third-party files.
- Updated installer, compatibility, README, and conformance documentation.

## 5.8 — 2026-09-27

- Fixed OpenCode server-plugin registration for nested local plugins so the
  native integration is loaded by OpenCode v1 while preserving user plugins.
- Fixed non-automatic installs so they do not silently install or register the
  native OpenCode server/TUI integration.
- Hardened uninstall for OpenCode plugin entries with options and separated
  server-plugin cleanup from owner-aware TUI cleanup.
- Added the `/prompt-optimizer` settings command, stable plugin IDs, bounded GPT-6 Sol
  repository-analysis guidance, and explicit advisory PREVIEW documentation.
- Added installer, lifecycle, metadata, runtime, and OpenCode regression tests.
- Reduced user-facing commands to general-purpose controls and removed model-specific
  slash commands and skills from installations. Exact model profiles remain internal
  routing data; unknown or unavailable models use the neutral structured fallback.
- Pi now exposes one `/prompt-optimizer auto|preview|off|status` settings command.
- Completed the v5.8 version alignment across capability metadata, manual
  profile skills, installer expectations, and adapter documentation so Ubuntu
  and Windows CI verify the same release contract.

## 5.7 — 2026-09-24

- Added the DeepSeek V4.1 Flash profile (`deepseek-v4.1-flash`, `deepseek-flash`)
  with official thinking/tool-call/JSON/vision guidance, generation-safe
  OpenCode/Pi routing ahead of the legacy V4 Flash regex, eval coverage, and a
  manual override skill/command. Preserved V4 Flash and V4 Pro profiles and
  aliases for compatibility.

## 5.6 — 2026-09-24

- Rebuilt the installer around a single declarative planner/executor shared by
  every adapter for project and global scopes, split into the `installer` package
  (`planning`, `executor`, `lifecycle`, `content`, `transaction`, `locking`,
  `catalog`).
- Made `uninstall` declarative via `build_uninstall_plan` and fully transactional,
  so a failure rolls back partial removals instead of leaving a half-removed
  installation; `doctor` gained authoritative config and managed-block diagnostics
  backed by the same managed-path map.
- Consolidated package verification into `tools/selfcheck.py` with thin bash and
  Node entry points, and reported corrupted managed JSON as a localized error
  instead of a raw traceback.
- Added the Claude Opus 5.5 profile, exact `claude-opus-5-5` routing, Claude Code best-practice guidance, and separate Opus 5.5 manual/OpenCode overrides while preserving Opus 5 compatibility.

- Added GPT-6 Sol and GPT-6 Luna as the standard `sol`/`luna` profiles and
  updated their prompting guidance from the GPT-6 family guide. Preserved
  versioned GPT-5.6 Sol/Luna profiles and aliases for compatibility, added
  generation-safe OpenCode/Pi routing, and documented GPT-6 runtime settings.

- Added versioned deterministic/provider/matrix/comparison report schemas and a
  dependency-free saved-report validator.
- Added deterministic required/forbidden phrase rubrics, quality pass rates,
  bounded token/cost metrics, p50/p95 latency, and regression gates for quality,
  reliability, latency, cost, and fixture changes.
- Added recursive report redaction, an explicit OpenAI-compatible opt-in adapter,
  a local mock provider matrix command, and a manual mock-provider CI workflow.
- Consolidated package verification into the canonical Node 22 CI workflow,
  prevented Python bytecode from breaking archive hygiene, and aligned runtime
  TypeScript tests with the Node16 module resolver.
- Tightened OpenCode model routing to registry aliases only, preserving approved
  suffixes while refusing near-version and provider-name false matches.
- Preserved all ordered text parts from multipart user messages and delayed
  `scope=first` consumption until a supported model turn is actually processed.
- Added consequence-aware task signals for destructive/external work, plan-only
  intent, English/Russian migration and security terms, and explicit verification
  requests.
- Kept `qualityGate` string semantics consistent across native and legacy adapters;
   added executable decision contracts to the runtime evaluation suite.
- Added structured eval coverage reports and strict safety coverage checks to the
  package verification path and Linux/Windows GitHub Actions workflow.
- Added a separate native OpenCode TUI plugin with compact status indicators,
  command-palette/slash controls, and `Ctrl+Shift+P` on-demand access.
- Added OpenCode task-aware `adaptive`, `pass`, `light`, and `full` quality gates
  with legacy boolean compatibility.
- Added privacy-safe bounded OpenCode session state, aggregate metrics, duplicate
  event protection, explain/status output, and ephemeral session overrides.
- Hardened installer TUI lifecycle cleanup and preserved legacy adapter boolean
  configuration while OpenCode receives the richer quality gate value.
- Added executable OpenCode runtime behavior tests for model resolution, task and
  quality-gate decisions, idempotent hook execution, scope, and bounded state.
- Added exact/pattern/unsupported model-resolution diagnostics, capped OpenCode
  process-local session state, explicit advisory PREVIEW reporting, and a TUI
  ownership marker for safe uninstall.

## 5.5 — 2026-09-11

- Added Linux/Windows GitHub Actions verification and a pinned npm/TypeScript
  development toolchain.
- Added safe `--doctor`/`--status` diagnostics and conservative `--uninstall`
  with dry-run, managed-hook cleanup, user-field preservation, and transactional
  rollback.
- Added configuration `schemaVersion: 1` and a public JSON Schema while keeping
  unrelated future/user fields intact.
- Added registry conformance, installer unit tests, and a deterministic 35-case
  eval runner with ambiguous-model, injection, destructive-action, and secret
  handling cases.
- Bounded Cursor and Gemini runtime state and added 30-day stale-session cleanup.
- Added MIT license, security/contribution guidance, and structured GitHub issue
  templates.

## 5.4 — 2026-09-06

- Consolidated all v5.0–v5.3 functionality into one fully audited release.
- Centralized package version in `VERSION`; removed stale v5.2/v5.3 runtime hook/plugin identifiers.
- Hardened `install.sh` auto-detection for Windows/Git Bash and refreshed detected-agent selection when project location changes.
- Installer now preserves unrelated/future fields in existing JSON configuration while updating Prompt Optimizer keys.
- Made Pi `scope=first` state session-scoped for parallel/resumed sessions.
- Reworked Gemini CLI routing so it never assumes Gemini 3.8 Flash: an observation-only `BeforeModel` hook records the resolved model, while `BeforeAgent` uses only trustworthy model identity and respects SKIP/GENERIC when unknown.
- Added review-screen warnings for agent-specific PREVIEW/FIRST/global-Cursor limitations.
- Added `verify.sh` package self-check and archive-hygiene checks.
- Removed the PowerShell installer from the final package; `install.sh` is the canonical interactive entry point.

## 5.3 — 2026-09-06

- Added full Russian localization for the `install.sh` visual wizard.
- `./install.sh --ru`, `./install.sh ru`, `-ru`, and `--lang ru` now launch/use Russian UI.
- Russian mode covers auto-detection, manual/all agent selection, settings, review, errors, and backend installation summary.
- English remains the default; `--en` / `--lang en` explicitly select English.

## 5.2 — 2026-09-06

- Reworked `install.sh` into a fully visual console wizard; CLI flags are no longer required for normal installation.
- Agent auto-detection now runs as the first interactive step. Detected agents are shown with `[x]` and are the default Enter action.
- Added explicit choices for **detected agents**, **ALL supported agents**, **manual multi-select**, and **re-scan**.
- If auto-detection finds nothing, the wizard automatically offers manual multi-select or ALL instead of failing.
- All installer settings are exposed interactively: project/global location, automatic/native integration, AUTO/PREVIEW/OFF, all/first prompt scope, PASS/LIGHT/FULL quality gate, unknown-model policy, backups, and dry-run.
- Added final review dashboard with the ability to return to agent selection, settings, or installation location before writing files.
- Kept optional CLI flags only for CI/repeatable automation.

## 5.1 — 2026-09-06

- `install.sh` is now the primary installer and launches an interactive setup wizard with no arguments.
- Agent selection supports auto-detect, all agents, or manual multi-select.
- Added installer-time settings for AUTO/PREVIEW/OFF, all/first scope, PASS/LIGHT/FULL quality gate, unknown-model fallback, backups, and dry-run.
- Added non-interactive flags (`--detect-agents`, `--agents`, `--quality-gate`, `--no-auto`, etc.) for scripts/CI.
- `qualityGate` is now persisted to shared/OpenCode config and honored by OpenCode, Pi, Cursor, Gemini CLI, and shared rule adapters.

## 5.0 — 2026-09-06
- Rebuilt optimizer around developer-guidance-first model profiles.
- Added Claude Fable 5.1 and refreshed all previously supported profiles.
- Added PASS/LIGHT/FULL positive-value quality gate.
- Replaced first-turn default with AUTO/all (first remains optional).
- Added AUTO / PREVIEW / OFF behavior.
- PREVIEW uses native confirmation where the agent exposes it and never assumes approval.
- Separated prompt shaping from reasoning/thinking/history/sampling/cache/tool-loop harness settings.
- Added exact runtime model routing for OpenCode and Pi; Cursor gets a per-generation exact-model state bridge.
- Added provenance registry and official-source inventory.
- Added v5 installer and migration guide.
- Expanded eval cases for prompt inflation, scope drift, required verification, preview safety and router precedence.
