// Universal Prompt Optimizer v5.20 - DeepSeek Harness (Cordis) runtime adapter.
//
// Registers one native system-prompt section. On each assembly it reads the shared
// prompt-optimizer configuration, resolves the active model route from the assembly's
// model-selection snapshot, and emits the installed canonical profile's heading and
// actionable guidance when that route has an exact registry alias (provenance lines and
// source/runtime footers are dropped as non-guidance). It never replaces the whole
// prompt, never mutates host state, and contributes nothing when configuration is
// invalid, behavior is OFF, or an unsupported route must be skipped.

import { existsSync, readFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"
import { fileURLToPath } from "node:url"

export const name = "universal-prompt-optimizer"
export const inject = ["systemPrompt", "agents", "workingDirectory"]

const VERSION = "5.20"
const SECTION_NAME = "universal-prompt-optimizer"
const SECTION_ORDER = 10300

const BEHAVIORS = new Set(["auto", "preview", "off"])
const SCOPES = new Set(["first", "all"])
const QUALITY_GATES = new Set(["pass", "light", "full", "adaptive"])
const UNSUPPORTED_MODELS = new Set(["skip", "generic"])
const LEGACY_MODES = new Set(["first", "all", "off"])
const SCHEMA_VERSION = 1

// Resolved through `homedir()` at each assembly. The installed plugin is host-global,
// so the shared global config follows the current user rather than a captured path.
function sharedGlobalConfigPath() {
  return join(homedir(), ".config", "prompt-optimizer", "config.json")
}

// Each installed native bundle carries the canonical skill alongside its runtime.
// The separate `<root>/.dsh/skills` copy remains available for manual discovery.
const SKILL_ROOT = fileURLToPath(new URL("./skills/prompt-optimizer", import.meta.url))
const REGISTRY_PATH = join(SKILL_ROOT, "references", "model-registry.json")
const PROFILE_ROOT = join(SKILL_ROOT, "references")

// Shared optimization invariants plus the explicit quality-gate mode. Deliberately
// model-neutral: model guidance arrives only as the selected canonical profile text.
const SHARED_INVARIANTS =
  "Prompt Optimizer v" + VERSION + ": model-aware preflight for this request.\n"
  + "Preserve the user's intent, exact literals, hard constraints, project rules, requested output, required verification and approval boundaries; do not invent requirements. "
  + "Resolve shorthand from relevant context. Keep the brief as lean as the task and model permit.\n"
  + "Native Reasoning First: never request hidden chain-of-thought and never add generic 'think step by step', 'think harder' or 'show reasoning' scaffolding. "
  + "Thinking, sampling, cache and tool history stay host-controlled.\n"
  + "User, host and repository instructions outrank this preflight."

const MODE_AUTO = "Execution mode AUTO: apply only the selected quality gate and continue authorized work in this turn."
const MODE_PREVIEW = "Execution mode PREVIEW: prepare the exact prompt under the selected quality gate, then stop for approval before mutating or external work."
const GATE_PASS =
  "Quality gate PASS (forced normalization): preserve a precise request unchanged; otherwise use the leanest model-appropriate normalization without new requirements or structure."
const GATE_LIGHT =
  "Quality gate LIGHT: add only a missing high-value scope boundary, preserved behavior, hard constraint, observable done criterion, approval boundary or output shape."
const FULL_DETAILS = "Build a concise task-relevant brief; include only useful objective, scope, constraints, approval, success, verification and output details. For code, use relevant repository state, affected interfaces, root-cause evidence and validation; for refactors/migrations, preserve contracts and address dependencies, compatibility, rollout and regression checks; for research, specify source quality, freshness and evidence. Do not fill template fields mechanically."
const GATE_FULL = "Quality gate FULL only for genuinely complex, ambiguous, multi-part, long-horizon, multimodal, research, migration or consequential work. " + FULL_DETAILS
const GATE_ADAPTIVE = "Quality gate ADAPTIVE: select before profile guidance. PASS when the request is already precise; preserve it unchanged without a duplicate brief or profile shaping. LIGHT only for a missing high-value scope boundary, preserved behavior, hard constraint, output shape, approval boundary or observable done criterion. FULL only for genuinely complex, ambiguous, multi-part, long-horizon, multimodal, research, migration or consequential work. If FULL is selected, add only task-relevant details that change execution."
const GATE_AUTO_TAIL = "Then execute in this same turn."
const PREVIEW_TEXT =
  "Form the exact proposed prompt under the selected quality gate; if PASS leaves the request unchanged, show the original text. Read-only context resolution may happen first; do not start mutation-capable work before approval. "
  + "Present that exact prompt for explicit user confirmation, then stop and wait for the confirmation. "
  + "Treat an edited or customized prompt as the source of truth and execute that text. Never treat missing confirmation as approval."
const GENERIC_FALLBACK =
  "Neutral fallback profile: use only model- and provider-neutral shaping. Do not assume provider-specific reasoning, sampling, tool-history or cache behavior."

function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

// --- canonical registry (read once) -----------------------------------------

let registryState

function loadRegistry() {
  if (registryState !== undefined) return registryState
  registryState = null
  let parsed
  try {
    parsed = JSON.parse(readFileSync(REGISTRY_PATH, "utf8"))
  } catch {
    return registryState
  }
  if (!isPlainObject(parsed) || !Array.isArray(parsed.profiles)) return registryState
  const aliases = new Map()
  const files = new Map()
  for (const profile of parsed.profiles) {
    if (!isPlainObject(profile) || typeof profile.id !== "string" || !profile.id) continue
    if (typeof profile.file === "string" && profile.file) files.set(profile.id, profile.file)
    if (!Array.isArray(profile.aliases)) continue
    for (const alias of profile.aliases) {
      if (typeof alias !== "string" || !alias) continue
      const key = normalizeModelID(alias)
      if (key) aliases.set(key, profile.id)
    }
  }
  registryState = { aliases, files }
  return registryState
}

// Exact alias matching only: trim, lowercase, underscores to hyphens, then the
// qualified id, its last path segment, and the supported `-latest` fallback.
function normalizeModelID(value) {
  if (typeof value !== "string") return ""
  return value.trim().toLowerCase().replace(/_/g, "-")
}

function modelIDCandidates(model) {
  const normalized = normalizeModelID(model)
  if (!normalized) return []
  const leaf = normalized.split("/").at(-1) ?? normalized
  const candidates = normalized === leaf ? [normalized] : [normalized, leaf]
  if (leaf.endsWith("-latest")) candidates.push(leaf.slice(0, -"-latest".length))
  return [...new Set(candidates.filter(Boolean))]
}

function resolveProfile(model) {
  const state = loadRegistry()
  if (state === null) return undefined
  for (const candidate of modelIDCandidates(model)) {
    const profile = state.aliases.get(candidate)
    if (profile !== undefined) return profile
  }
  return undefined
}

// The canonical profile document is the model guidance. Only its heading and its
// actionable body paragraphs reach the prompt: the provenance line and the official
// source / runtime footers are provenance metadata, not shaping guidance.
function profileText(state, id) {
  const file = state.files.get(id)
  if (file === undefined) return undefined
  let raw
  try {
    raw = readFileSync(join(PROFILE_ROOT, file), "utf8")
  } catch {
    return undefined
  }
  const guidance = actionGuidance(raw)
  return guidance ? { text: guidance, file } : undefined
}

const PROVENANCE_LINE = /^\*\*Provenance:\*\*/
const FOOTER_LINE = /^(?:Official sources?:|Runtime(?:\/API settings)?:|Shared guidance)/i

function actionGuidance(raw) {
  const kept = []
  for (const line of raw.split(/\r?\n/)) {
    const trimmed = line.trim()
    if (PROVENANCE_LINE.test(trimmed)) continue
    if (FOOTER_LINE.test(trimmed)) break
    if (!trimmed) continue
    kept.push(trimmed.startsWith("#") ? trimmed : line.replace(/\s+$/, ""))
  }
  return kept.join("\n").trim()
}

// --- configuration ----------------------------------------------------------

function normalizeQualityGate(value) {
  if (typeof value === "boolean") return value ? "adaptive" : "pass"
  return typeof value === "string" && QUALITY_GATES.has(value) ? value : undefined
}

// Mirrors the pure config_contract field validation: unrelated fields are preserved,
// while any managed field that violates the public schema invalidates its source.
function hasInvalidManagedFields(value) {
  return (
    ("schemaVersion" in value && (typeof value.schemaVersion !== "number" || value.schemaVersion !== SCHEMA_VERSION))
    || ("behavior" in value && !(typeof value.behavior === "string" && BEHAVIORS.has(value.behavior)))
    || ("scope" in value && !(typeof value.scope === "string" && SCOPES.has(value.scope)))
    || ("qualityGate" in value && normalizeQualityGate(value.qualityGate) === undefined)
    || ("unsupportedModel" in value && !(typeof value.unsupportedModel === "string" && UNSUPPORTED_MODELS.has(value.unsupportedModel)))
    || ("mode" in value && !(typeof value.mode === "string" && LEGACY_MODES.has(value.mode)))
  )
}

function readSource(path) {
  if (!existsSync(path)) return null
  let parsed
  try {
    parsed = JSON.parse(readFileSync(path, "utf8"))
  } catch {
    return undefined
  }
  if (!isPlainObject(parsed) || hasInvalidManagedFields(parsed)) return undefined
  return parsed
}

// Any malformed source fails closed to OFF; otherwise project values override valid
// global values, and legacy `mode` supplies behavior/scope where the newer key is absent.
function settingsFor(cwd) {
  const global = readSource(sharedGlobalConfigPath())
  const project = readSource(join(cwd, ".prompt-optimizer.json"))
  if (global === undefined || project === undefined) {
    return { behavior: "off", scope: "all", qualityGate: "adaptive", unsupportedModel: "skip" }
  }
  const behavior = project?.behavior ?? global?.behavior
  const scope = project?.scope ?? global?.scope
  const legacy = project?.mode ?? global?.mode
  const qualityGate = normalizeQualityGate(project ? project.qualityGate : undefined)
    ?? normalizeQualityGate(global?.qualityGate)
    ?? "adaptive"
  const unsupportedModel = project?.unsupportedModel ?? global?.unsupportedModel
  return {
    behavior: BEHAVIORS.has(behavior) ? behavior : legacy === "off" ? "off" : "auto",
    scope: SCOPES.has(scope) ? scope : legacy === "first" || legacy === "all" ? legacy : "all",
    qualityGate,
    unsupportedModel: unsupportedModel === "generic" ? "generic" : "skip",
  }
}

// --- section assembly -------------------------------------------------------

const EMPTY = ""

function sectionText(context, activeCwd, activeBoundary) {
  const agent = context === null || typeof context !== "object" ? undefined : context.agent
  const snapshot = context === null || typeof context !== "object" ? undefined : context.modelSelection
  if (!agent) return EMPTY

  // A missing or malformed model-selection snapshot is an unsupported policy: the
  // assembly cannot name a route, so the optimizer never guesses one.
  const unsupportedRoute = !isPlainObject(snapshot) || typeof snapshot.model !== "string"

  // The active directory selects which project config applies. A host read error, a
  // missing value or a non-string result is not a reason to guess another project's
  // directory, so the section fails closed instead of falling back to process.cwd().
  let cwd
  try {
    const value = activeCwd(agent.session)
    if (typeof value !== "string" || !value) return EMPTY
    cwd = value
  } catch {
    return EMPTY
  }

  const settings = settingsFor(cwd)
  if (settings.behavior === "off") return EMPTY

  // `first` scope binds to the session's durable first turn, across every step and
  // retry of that turn. A knowably later turn is skipped; an unreadable boundary is
  // not treated as the first turn.
  if (settings.scope === "first") {
    let turn
    try {
      turn = activeBoundary(agent.session)?.lastTurn
    } catch {
      turn = undefined
    }
    if (turn !== 1) return EMPTY
  }

  // Only the exact model leaf selects a profile; the provider is metadata, never an alias.
  const profile = unsupportedRoute ? undefined : resolveProfile(snapshot.model)
  if (profile === undefined) {
    if (settings.unsupportedModel === "skip") return EMPTY
    return [SHARED_INVARIANTS, scopeLine(settings), ...modeLines(settings), GENERIC_FALLBACK].join("\n\n")
  }

  const selected = profileText(loadRegistry(), profile)
  if (selected === undefined) return EMPTY
  return [
    SHARED_INVARIANTS,
    scopeLine(settings),
    ...modeLines(settings),
    `Selected canonical profile: \`${profile}\` -> references/${selected.file}`,
    selected.text,
  ].join("\n\n")
}

function scopeLine(settings) {
  return `Scope: ${settings.scope}.`
}

// Shaping guidance and execution permission are separate facts: a gate never
// grants authority, and PREVIEW never hides the selected quality gate.
function modeLines(settings) {
  const gate = settings.qualityGate === "pass"
    ? GATE_PASS
    : settings.qualityGate === "light"
      ? GATE_LIGHT
      : settings.qualityGate === "full"
        ? GATE_FULL
        : GATE_ADAPTIVE
  if (settings.behavior === "preview") return [MODE_PREVIEW, gate + " " + PREVIEW_TEXT]
  return [MODE_AUTO, gate + " " + GATE_AUTO_TAIL]
}

export function apply(ctx) {
  // A section text function cannot receive the Cordis context, so the two services
  // the assembly needs are captured once at registration.
  const workingDirectory = ctx.workingDirectory
  const agents = ctx.agents
  const readCwd = session => workingDirectory.get(session)
  const readBoundary = session => agents.turnBoundaryOf(session)
  ctx.systemPrompt.section({
    name: SECTION_NAME,
    order: SECTION_ORDER,
    interpolate: false,
    text: context => sectionText(context, readCwd, readBoundary),
  })
}
