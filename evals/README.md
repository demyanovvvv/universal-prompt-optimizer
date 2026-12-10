# v5 evaluation matrix

Run each representative case with: (1) optimizer OFF, (2) AUTO, (3) PREVIEW when interaction is supported, and (4) explicit model override for router sanity.

Measure **task-level** efficiency, not just first-prompt length:
- first-pass success;
- preserved explicit requirements/literals;
- invented-requirement rate;
- scope drift/unrelated changes;
- unnecessary clarification/approval pauses;
- required-check completion;
- supplemental over-verification;
- total input + reasoning + output tokens per completed task;
- tool calls, latency, retries, and user interventions.

Quality gates must be tested explicitly: PASS must leave an already-good prompt essentially unchanged; LIGHT may add only missing high-value structure; FULL is reserved for genuinely complex/ambiguous work. PREVIEW must never execute before approval and must not preview twice in the same turn.

For GPT-6 Astra, Sol, and Luna, also measure whether adaptive PASS adds zero optimizer context, authorized implementation continues through its observable completion boundary, safe local work avoids needless approval, explicit plan-only boundaries stop mutation, and skill guidance is loaded only for skill-related work. GPT-6 family guidance is a starting point based on behavior observed on Astra, so representative Sol/Luna workloads should be evaluated separately.

For Claude profiles, measure model-specific completion and review behavior separately: Fable profiles should preserve bounded autonomous execution and evidence-grounded progress on long runs; Opus profiles should not receive generic verification scaffolding; Opus 4.8 and Sonnet 5 should preserve explicit scope and concrete review thresholds; Opus 5.5 should preserve observable done criteria, targeted evidence, and bounded scope.

Developer guidance is a constraint on the optimizer, not an excuse to override the user's/project's explicit rules.

## Deterministic CI check

```bash
python -B evals/run.py
python -B evals/run.py --output evals/results/latest.json
python -B evals/run.py --strict-coverage
npm run test:evals:strict
```

The runner validates the fixture schema, model registry membership, unique IDs,
and required adversarial cases without making provider calls. It is not a
substitute for measured OFF/AUTO/PREVIEW runs; it provides a stable contract that
a future provider runner can consume without changing `cases.jsonl`. The result also
contains `coverage`, which reports how many executable contracts declare each field
and value. Coverage is fixture coverage, not a quality score.
Reports also include `caseResults`, one stable entry per fixture with its `id`,
pass/fail status, and validation errors. A provider runner can use these IDs to
join measured OFF/AUTO/PREVIEW outcomes without changing the fixture schema.
Malformed contract values are reported as validation errors; profile values must
come from the model registry and task types must match the runtime classifier.
Invalid JSON, non-object JSONL lines, and unreadable fixture files also return the
same schema-versioned failed report instead of a Python traceback.
Reports use schema version `1`, identify themselves as `mode: deterministic`, and
declare `providerCalls: 0`; these fields prevent consumers from confusing fixture
validation with measured provider behavior.

## Deterministic quality scoring

Measured provider results can include a `quality` object when a fixture declares
`expect`. The local scorer serializes the JSON response and checks each expected
phrase case-insensitively. This is a lightweight contract check, not semantic
LLM judging, and it never makes network calls.

Two provider reports can be compared by stable fixture ID:

```bash
python -B -m evals.compare baseline.json candidate.json \
  --min-quality-pass-rate 0.9 \
  --max-latency-increase 0.5 \
  --run-mode AUTO \
  --require-fixture-digest \
  --output evals/results/comparison.json
```

The comparison fails if a previously passing case becomes failing or if the
candidate quality pass rate falls below the selected threshold, reliability
changes, latency thresholds, a priced cost threshold, or an explicitly required
fixture digest changes. Added and removed case IDs are reported as warnings and
fail the comparison by default. Use `--allow-fixture-change` only when the
fixture update is intentional; it does not excuse a missing digest.

Cost gates apply only where both reports contain a positive `metrics.cost`
value. Every comparison reports `costCoverage` and `costUnavailable`, so absent,
zero, or unpriced metrics are visible instead of silently passing a threshold.
The default HTTP adapter does not fabricate prices and therefore cannot supply a
price; for providers that emit real priced metrics, add `--require-cost-metrics`
to make missing cost data fail. `--require-fixture-digest` requires a valid
64-character `input.sha256` on both sides; the real workflow enables it so a
baseline from a different fixture file cannot be compared by accident.

Matrix comparisons require `--run-mode` and a valid `input.sha256` on both
reports. `--allow-fixture-change` accepts a different digest, not a missing one.

The manual real-provider workflow compiles the OMP runtime, verifies offline
production shaping, requires a validated baseline matrix artifact and the
workflow run ID containing that artifact, compares the selected mode with
quality/reliability/latency gates and a matching fixture digest, and uploads the
matrix and comparison reports even when a step fails. The credential destination
is fixed in the workflow, or set by a repository administrator through
`PROVIDER_EVAL_ENDPOINT`; a `workflow_dispatch` input cannot redirect the shared
key. It is protected by the `provider-eval` environment; the normal CI workflow
never receives provider credentials.
The manual mock workflow produces the compatible `matrix.json` artifact. Use that
artifact and its workflow run ID as the baseline inputs for a first real-provider
comparison, or replace it with a reviewed baseline from a previous provider run.
Both provider workflows and the CI evaluation jobs upload their reports with
`if: always()` when a report file exists, so a failing run still exposes its
matrix, baseline-gate, or comparison report.
Each report also records whether strict coverage was enabled and the SHA-256 digest
of the input JSONL bytes. This makes an uploaded artifact traceable to the exact
fixture content without embedding that content in the report.
Use `--strict-coverage` in CI when the fixture set must include at least one
consequential-risk contract, one `FULL` gate contract, and one `skip` action
contract. The default remains schema-only coverage validation.
The GitHub Actions workflow writes this JSON report to
`evals/results/latest.json` and uploads it as a platform-specific artifact for
14 days.

## Report contracts and metrics

Report contracts are versioned JSON Schemas in `evals/schemas/`. The dependency-free
runtime validator is available through:

```bash
npm run validate:eval-report -- evals/results/latest.json --kind deterministic
```

Provider reports preserve `response`, optional `metrics`, quality scoring, and
local monotonic latency. Supported provider metrics are `inputTokens`,
`outputTokens`, `reasoningTokens`, `cachedTokens`, and `cost`. Missing metrics
remain absent; they are never represented as zero. Reports expose metric totals,
quality pass rate, and p50/p95 latency. Provider responses and errors are redacted
for common bearer/API-key formats before they are written to a report.

The optional provider envelope is:

```json
{
  "response": {"text": "..."},
  "metrics": {"inputTokens": 12, "outputTokens": 8, "cost": 0.01}
}
```

`evals/http_provider.py` contains an explicit OpenAI-compatible adapter. The
caller supplies endpoint and API key; the harness does not read credentials from
the environment or filesystem. Network evaluation is therefore opt-in and is
not part of normal CI. The adapter returns only metrics the endpoint actually
reports; it never invents token counts or prices, so a chat-completions response
without priced usage yields no `cost`.

## Real provider adapter and mode shaping

`evals/openai_cli.py` is the explicit real adapter used by the workflow. Before
each call it applies the same production OMP shaping that a host would inject:
the compiled OMP runtime from `tsconfig.test.json` is driven offline with an
isolated mock host context, the mode is selected through the runtime's own
`/prompt-optimizer` command, and only the system message differs by mode. The
fixture request is carried verbatim into the hook's `prompt` field and remains
the user message, unchanged. The bridge fixture models the OMP v18.18.9
`before_agent_start` event: `reason` (`prompt` or `revive`), `prompt`, optional
image presence for synthetic events, and `systemPrompt` as either a single
string (Pi-style host) or an array of native system sections (OMP). The OMP
runtime skips shaping on `revive`. Hook reports contain only the prompt length
and SHA-256, never its text. A missing compiled runtime or Node.js is a hard
error, never a silent unshaped fallback. Compile the
runtime before a real run:

```bash
npx tsc -p tsconfig.test.json
```

```bash
# Inspect the exact shaped request without credentials or a network call
echo '{"id":"one","model":"gpt-6-sol","request":"Keep this exact request","mode":"AUTO"}' \
  | python -B evals/openai_cli.py --prepare-only
# Verify OFF/AUTO/PREVIEW shaping and unchanged requests locally
python -B evals/openai_cli.py --self-check
# Measure injected OMP system-prompt size for OFF and pinned PASS/LIGHT/FULL
python -B evals/openai_cli.py --compare-quality-gates gpt-6.2-sol
```

The comparison uses a supported model ID and the same compiled OMP runtime in
AUTO with each pinned gate. OFF must add zero UTF-8 bytes, and PASS, LIGHT, and
FULL must be applied. It reports character counts, UTF-8 byte counts against the
same baseline system prompt, the FULL-minus-PASS delta in bytes, and hashes
instead of system-prompt text. Native system sections are exercised through the
offline bridge fixture and its tests; the HTTP adapter still sends one string
system message, matching the chat-completions contract. The comparison feeds the
fixture request into the hook but does not model host prompt rewriting, so it
cannot measure answer quality, model tokens, or model latency.

Offline shaping writes no host settings, makes no extra LLM request, and does not
persist the fixture request. Each measured response trace records `request_shape`
(mode, applied flag, system-prompt and runtime hashes) and `transport_bounds`.
Those bounds mean a one-shot HTTP result is not evidence of native interactive
PREVIEW approval or execution: the adapter measures the guidance a real PREVIEW
turn would receive, while the interactive approval tool exists only inside the
OMP host. Unsupported fixture models follow the production `skip` policy, so
their modes intentionally carry no optimizer guidance. `OPENAI_ENDPOINT`
remains a local opt-in (HTTPS, or localhost HTTP) for custom providers; CI uses a
fixed or administrator-configured origin so a dispatch input cannot choose where
the shared key is sent.

Run the complete local mock matrix without network access:

```bash
npm run test:evals:mock
```

The manual GitHub Actions workflow `.github/workflows/provider-eval-mock.yml`
runs the same mock matrix and uploads a validated artifact. It uses no secrets.
The normal `CI` workflow also runs this mock matrix and the golden baseline gate
on every push, so deterministic harness regressions are caught without provider
credentials.

Because the mock matrix is deterministic, `evals/baseline_gate.py` compares a
candidate matrix against the committed `evals/baselines/matrix.json` using a
duration-free fingerprint: per case and mode it pins status, quality counts, and
a SHA-256 of the response instead of the response text, plus the aggregate
run/quality/metrics/trace blocks and the fixture digest. Failures list explicit
`failureReasons` such as `case removed: <id>` or `matrix drifted from baseline`.
Regenerate the baseline only for intentional changes:

```bash
npm run update:evals:baseline
```

## Task outcome fixtures

Run `python -B -m evals.task_outcomes` to replay trusted synthetic observations.
Each case defines acceptance criteria for the observed artifact, changed files,
required command exit codes, output format, or PREVIEW event order. JSON format
checks parse the observed output text. Cancellation fixtures reject mutation
events both before and after cancellation. Fixtures cover passing outcomes,
failures with specific reason codes, and unavailable evidence. This replay
runs without a provider, using pre-recorded synthetic artifacts, command exit
codes, and events. To measure agent quality,
collect the same signals from actual runs in OMP.

## Executable decision contracts

Fixtures may also include a `contract` object with expected deterministic routing
signals: resolved profile, task type, consequence risk, execution intent, quality
gate, and optimizer action. `npm run test:runtime` evaluates those fields through
the actual OpenCode resolver, classifier, quality gate, and decision engine. This
guards optimizer behavior without claiming to score an LLM's final answer.

Keep `expect` as the human/provider-evaluation rubric. Provider traces should
still compare OFF, AUTO, and PREVIEW on final answers, changed files, approval
events, required checks, token use, retries, and scope drift.

## Opt-in provider harness

`evals/provider.py` provides a transport-agnostic `run_provider_cases` helper for
measured runs. The caller injects the provider function; the helper never reads
credentials or performs network requests. `OFF` and `AUTO` call the provider
once per case. `PREVIEW` returns `approval_required` without calling the
provider until `approve=True` is explicitly supplied, and an unapproved run is
reported as not passed (CLI exit 1) because nothing was measured. CI continues
to use the deterministic runner and does not make provider calls.

For a local executable adapter, the provider command receives one JSON object
on stdin and must emit one JSON value on stdout. Everything after
`--provider` is the argv list; the adapter never invokes a shell:

```bash
python -m evals.provider --cases evals/cases.jsonl --mode OFF --provider python provider.py
python -m evals.provider --cases evals/cases.jsonl --mode PREVIEW --approve --provider python provider.py
python -m evals.provider --cases evals/cases.jsonl --mode MATRIX --output evals/results/matrix.json --provider python provider.py
```

The adapter has a 60-second per-case timeout by default, configurable with
`--timeout`, and a 1 MiB response limit by default, configurable with
`--max-response-bytes`. Responses are measured after compact JSON serialization
in UTF-8 bytes. Executable stdout/stderr are captured in temporary files rather
than memory; raw stdout is size-checked before UTF-8 decoding and JSON parsing,
and stderr error details are capped at 64 KiB. Provider failures are reported as command errors and credentials
remain the responsibility of the executable. A failure is isolated to its case,
later cases still run, and the report sets `passed: false`; the CLI exits with
status 1 when any case fails.
The batch defaults to at most 1000 cases; use `--max-cases` to choose a lower
or higher explicit limit. The limit is checked before any provider call.
Fixture IDs must also be unique; duplicate IDs are rejected during preflight so
that results remain safe to join across OFF, AUTO, and PREVIEW runs.
Every successful or failed report includes a `summary` object with `cases`,
`measured`, `approvalRequired`, and `failed` counts. Preflight failures use
zero counts because no cases were executed.
`MATRIX` runs OFF, AUTO, and PREVIEW and joins their results by fixture ID in a
single report. Without `--approve`, PREVIEW entries remain `approval_required`,
make no provider calls, and keep the whole matrix not passed (CLI exit 1) because
the PREVIEW mode is unmeasured; `--approve` explicitly enables those calls.
Use repeatable `--case ID` options before `--provider` to run only selected
fixtures. Unknown IDs and malformed JSONL entries fail before provider calls;
reports record the requested IDs and selected count. The input digest continues
to identify the complete source JSONL file.
Provider payloads contain only `id`, `model`, `request`, `mode`, and optional
`expect` and `contract` values. `expect` is the provider/human rubric and must be
a non-empty string array when present; `contract` must be an object. Arbitrary
fixture metadata is not forwarded to the provider executable.
Measured and failed provider results include integer `durationMs`, measured with
a monotonic clock. Approval-gated PREVIEW entries have no duration because no
provider work occurred.
Use `--output path.json` to persist the report. Reports include the input
JSONL SHA-256 digest and never include the provider argv, preventing accidental
credential leakage through command-line arguments.
Input read, UTF-8 decode, and JSONL parse errors also produce a schema-versioned
failed report with zero provider calls and a non-zero CLI exit status. Output
files are written through a temporary sibling file before replacement.
Failed reports retain the input SHA-256 when the file was readable, and JSONL
parse messages include the one-based source line number.
