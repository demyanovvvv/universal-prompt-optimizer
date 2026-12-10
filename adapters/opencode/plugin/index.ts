import { classifyTask } from "./task-classifier"
import { buildPromptPlan, renderPromptPlan } from "./prompt-builder"
import { resolveSettings, configSourceLabel } from "./config"
import { decide } from "./decision-engine"
import { emptyMetrics, hashPrompt, incrementMetrics, pruneSessions } from "./session-state"
import { EXACT_MODEL_ALIASES } from "./model-registry"
import { clearSessionSettings, loadSessionSettings } from "./tui-config"
import { TurnStore } from "./turn-store"
import type { ModelResolution, Profile, SessionOverride, SessionState } from "./types"

// Universal Prompt Optimizer v5.20

type Settings = import("./types").Settings

function normalizeModelID(value: string): string {
  return value.trim().toLowerCase().replace(/_/g, "-")
}

function modelCandidates(modelID: string): string[] {
  const normalized = normalizeModelID(modelID)
  const leaf = normalized.split("/").at(-1) ?? normalized
  const candidates = [normalized, leaf]
  if (leaf.endsWith("-latest")) candidates.push(leaf.slice(0, -"-latest".length))
  return candidates.filter((candidate, index) => candidate && candidates.indexOf(candidate) === index)
}

export function resolveOverrideProfile(override: SessionOverride): Profile | "generic" | undefined {
  if (override.profile === "generic") return "generic"
  return override.profile && override.profile !== "auto" ? override.profile : undefined
}

export function skipsUnsupportedModel(profile: Profile | undefined, overrideProfile: Profile | "generic" | undefined, settings: Settings): boolean {
  return !profile && !overrideProfile && settings.unsupportedModel === "skip"
}

function matchedModel(modelID: string, aliases: Record<string, Profile>): { profile: Profile; alias: string } | undefined {
  for (const candidate of modelCandidates(modelID)) {
    const profile = Object.hasOwn(aliases, candidate) ? aliases[candidate] : undefined
    if (profile) return { profile, alias: candidate }
  }
  return undefined
}

export function detectProfile(_providerID: string, modelID: string): Profile | undefined {
  // Only the model ID is authoritative. Provider names are not model aliases.
  return matchedModel(modelID, EXACT_MODEL_ALIASES)?.profile
}

export function resolveModel(_providerID: string, modelID: string, aliases: Record<string, Profile> = EXACT_MODEL_ALIASES): ModelResolution {
  const normalizedModelID = normalizeModelID(modelID)
  const exactMatch = matchedModel(modelID, aliases)
  if (exactMatch) {
    return {
      profile: exactMatch.profile,
      confidence: "high",
      source: exactMatch.alias === normalizedModelID ? "exact-id" : "pattern",
      modelID: normalizedModelID,
      matchedAlias: exactMatch.alias,
    }
  }
  return {
    confidence: "low",
    source: "unsupported",
    modelID: normalizedModelID,
  }
}

export function formatModelResolution(resolution: ModelResolution): string {
  const profile = resolution.profile ?? "none"
  const alias = resolution.matchedAlias ? `, alias=${resolution.matchedAlias}` : ""
  return `${profile} (${resolution.source}, confidence=${resolution.confidence}${alias})`
}

function stateKey(sessionID: string): string {
  return `prompt-optimizer/session/${sessionID}`
}

function sessionIDOf(value: unknown): string {
  return typeof value === "string" && value.trim() ? value : "__default__"
}

export function promptText(event: any): string | undefined {
  const parts = Array.isArray(event?.parts)
    ? event.parts
      .filter((part: any) => part?.type === "text" && typeof part.text === "string" && part.text.trim())
      .map((part: any) => part.text.trim())
    : []
  if (parts.length) return parts.join("\n\n")

  const candidates = [event?.prompt, event?.text, event?.message?.content, event?.message?.text]
  const value = candidates.find(item => typeof item === "string" && item.trim())
  return typeof value === "string" ? value.trim() : undefined
}

function mergeState(previous: SessionState | undefined, patch: Partial<SessionState>): SessionState {
  return {
    userPromptCount: previous?.userPromptCount ?? 0,
    candidateUserPromptCount: previous?.candidateUserPromptCount,
    active: previous?.active ?? false,
    lastSeenAt: previous?.lastSeenAt,
    lastResolution: previous?.lastResolution,
    metrics: previous?.metrics ?? emptyMetrics(),
    ...previous,
    ...patch,
  }
}

type RuntimeSession = {
  state: SessionState
}

function settingLine(name: string, value: string, source: string): string {
  return `${name}: ${value} (${source})`
}

function statusText(settings: ReturnType<typeof resolveSettings>, state: SessionState | undefined, model?: { providerID?: string; id?: string }): string {
  const metrics = state?.metrics ?? emptyMetrics()
  const resolution = model?.providerID && model.id ? resolveModel(model.providerID, model.id) : state?.lastResolution
  const profile = resolution?.profile
  return [
    "Prompt Optimizer",
    "",
    settingLine("Status", settings.behavior === "off" ? "OFF" : "ENABLED", settings.invalidConfig ? "invalid config" : "resolved"),
    settingLine("Mode", settings.behavior.toUpperCase(), configSourceLabel(settings.sources.behavior)),
    settingLine("Scope", settings.scope.toUpperCase(), configSourceLabel(settings.sources.scope)),
    settingLine("Quality gate", settings.qualityGate.toUpperCase(), configSourceLabel(settings.sources.qualityGate)),
    settingLine("Model", model?.providerID && model.id ? `${model.providerID}/${model.id}` : "not resolved", "OpenCode"),
    settingLine("Profile", profile ?? (settings.unsupportedModel === "generic" ? "GENERIC" : "NONE"), profile ? `${resolution?.source ?? "registry"}${resolution?.matchedAlias ? `:${resolution.matchedAlias}` : ""}` : "fallback"),
    settingLine("Preview", "advisory (model-guided)", "OpenCode v1"),
    resolution ? settingLine("Resolution", formatModelResolution(resolution), "diagnostic") : "",
    "",
    `Session: ${metrics.processed} processed · ${metrics.optimized} optimized · ${metrics.skipped} skipped`,
    `Gates: PASS ${metrics.pass} · LIGHT ${metrics.light} · FULL ${metrics.full}`,
    settings.invalidConfig ? "Warning: invalid managed configuration forced safe OFF mode." : "",
  ].filter(Boolean).join("\n")
}

export function formatDecision(decision: ReturnType<typeof decide>, settings: ReturnType<typeof resolveSettings>, state?: SessionState): string {
  const metrics = state?.metrics ?? emptyMetrics()
  return [
    "Prompt Optimizer decision",
    "",
    `Action: ${decision.action.toUpperCase()}`,
    `Mode: ${decision.behavior.toUpperCase()}`,
    `Profile: ${decision.profile.toUpperCase()}`,
    `Task: ${decision.taskType}`,
    `Quality gate: ${(decision.gate ?? decision.qualityGate).toUpperCase()}`,
    `Confidence: ${decision.profileConfidence}`,
    `Reason: ${decision.reason}`,
    state?.lastResolution ? `Model resolution: ${formatModelResolution(state.lastResolution)}` : "",
    "Preview enforcement: advisory (OpenCode v1 model-guided flow)",
    decision.warning ? `Warning: ${decision.warning}` : "",
    `Session totals: ${metrics.processed} processed, ${metrics.optimized} optimized, ${metrics.skipped} skipped`,
    settings.invalidConfig ? "Config status: invalid; safe OFF fallback is active." : "Config status: valid",
  ].filter(Boolean).join("\n")
}

const server = async (ctx: any, options?: Record<string, unknown>) => {
  const projectRoot = typeof ctx?.directory === "string" ? ctx.directory : process.cwd()
  const sessions = new Map<string, RuntimeSession>()
  const turns = new TurnStore()
  const loadSettings = () => resolveSettings(projectRoot, options)
  const getSession = (key: string): RuntimeSession =>
    sessions.get(key) ?? { state: { userPromptCount: 0, active: false, metrics: emptyMetrics() } }
  const effectiveOverride = (sessionID: string, state: SessionState): SessionOverride => ({
    ...loadSessionSettings(sessionID),
    ...state.override,
  })
  const touchSession = (key: string, session: RuntimeSession): void => {
    session.state.lastSeenAt = Date.now()
    sessions.set(key, session)
    pruneSessions(sessions)
  }

  return {
    "chat.message": async (input: any, output: any) => {
      const sessionID = sessionIDOf(input.sessionID)
      const key = stateKey(sessionID)
      const current = getSession(key)
      const stored = current.state
      const messageID = typeof input.messageID === "string" ? input.messageID : undefined
      if (messageID && (stored.lastProcessedEventId === messageID || turns.resolve(key, messageID))) return
      const priorCount = stored.userPromptCount
      const prompt = promptText({ message: output?.message, parts: output?.parts })
      const settings = loadSettings()
      const override = effectiveOverride(sessionID, stored)
      const effectiveBehavior = settings.invalidConfig ? "off" : override.behavior ?? settings.behavior
      const effectiveScope = override.scope ?? settings.scope
      const inScope = effectiveScope === "all" || (effectiveScope === "first" && priorCount === 0)
      const next = mergeState(stored, {
        candidateUserPromptCount: priorCount + 1,
        active: effectiveBehavior !== "off" && inScope,
        lastSeenAt: Date.now(),
        pendingPromptHash: prompt ? hashPrompt(prompt) : undefined,
      })
      if (prompt && next.active) turns.admit(key, { messageID, prompt })
      touchSession(key, { state: next })
    },

    "experimental.chat.system.transform": async (input: any, output: any) => {
      const sessionID = sessionIDOf(input.sessionID)
      const key = stateKey(sessionID)
      const current = getSession(key)
      const stored = current.state
      const pending = turns.resolve(key)
      const prompt = pending?.prompt
      if (!stored.active || !prompt) {
        if (stored.active === false) turns.clear(key)
        return
      }
      if (pending?.messageID && stored.lastProcessedEventId === pending.messageID) return

      const settings = loadSettings()
      const override = effectiveOverride(sessionID, stored)
      const effectiveSettings: Settings = {
        ...settings,
        ...override,
        behavior: settings.invalidConfig ? "off" : override.behavior ?? settings.behavior,
      }
      if (effectiveSettings.behavior === "off") {
        turns.clear(key)
        return
      }
      const scopeEligible = effectiveSettings.scope === "all" || stored.userPromptCount === 0
      if (!scopeEligible) {
        turns.clear(key)
        return
      }
      const model = {
        providerID: String(input.model?.providerID ?? ""),
        modelID: String(input.model?.id ?? input.model?.modelID ?? ""),
      }
      const overrideProfile = resolveOverrideProfile(override)
      const resolution = overrideProfile && overrideProfile !== "generic"
        ? { profile: overrideProfile, confidence: "high" as const, source: "exact-id" as const, modelID: model.modelID }
        : resolveModel(model.providerID, model.modelID)
      const profile = resolution.profile
      const task = classifyTask(prompt)
      const decision = skipsUnsupportedModel(profile, overrideProfile, effectiveSettings)
        ? { action: "skip" as const, behavior: effectiveSettings.behavior, scope: effectiveSettings.scope, qualityGate: effectiveSettings.qualityGate, taskType: task.type, profile: "none" as const, profileConfidence: "low" as const, reason: "model is not in the registry" }
        : decide({
          settings: effectiveSettings,
          scopeEligible,
          model,
          profile,
          sessionOverride: override,
          taskType: task.type,
          risk: task.risk,
          executionIntent: task.executionIntent,
        }, prompt)
      const nextMetrics = incrementMetrics(stored, decision.action, decision.profile, decision.gate)
      const processed = decision.action !== "skip"
      const nextUserPromptCount = processed ? stored.userPromptCount + 1 : stored.userPromptCount
      const nextState = mergeState(stored, {
        userPromptCount: nextUserPromptCount,
        active: effectiveSettings.scope === "all" || nextUserPromptCount === 0,
        lastModel: model,
        lastResolution: resolution,
        lastTaskType: task.type,
        metrics: nextMetrics,
        lastProcessedEventId: pending?.messageID ?? stored.lastProcessedEventId,
        lastPromptHash: hashPrompt(prompt),
        pendingPromptHash: undefined,
        lastDecision: decision,
      })
      turns.consume(key, pending?.messageID)
      touchSession(key, { state: nextState })
      if (decision.action === "skip") return

      // An adaptive PASS means the user's prompt is already sufficient. Keep the
      // decision observable without spending model context restating it.
      if (decision.behavior === "auto" && effectiveSettings.qualityGate === "adaptive" && decision.gate === "pass") return

      const plan = buildPromptPlan({
        prompt,
        profile: decision.profile === "none" ? "generic" : decision.profile,
        behavior: decision.behavior,
        qualityGate: effectiveSettings.qualityGate,
        gate: decision.gate ?? "light",
        taskType: decision.taskType,
        settings: effectiveSettings,
      })
      const rendered = renderPromptPlan(plan)
      if (rendered) output.system.push(rendered)
    },

    "command.execute.before": async (input: any, output: any) => {
      const command = String(input.command ?? "").replace(/^\/+/, "").toLowerCase()
      if (command !== "prompt-optimizer") return
      const sessionID = sessionIDOf(input.sessionID)
      const key = stateKey(sessionID)
      const current = getSession(key)
      const argument = String(input.arguments ?? "").trim().toLowerCase()
      const tokens = argument.split(/\s+/).filter(Boolean)
      const operation = tokens[0] ?? "status"
      const override: SessionOverride = { ...(current.state.override ?? {}) }
      if (operation === "reset") {
        current.state.override = undefined
        turns.clear(key)
        clearSessionSettings(sessionID)
      }
      else if (operation === "on" || operation === "auto") override.behavior = "auto"
      else if (operation === "off") {
        override.behavior = "off"
        turns.clear(key)
      }
      else if (operation === "preview") override.behavior = "preview"
      else if (operation === "first" || operation === "all") override.scope = operation
      else if (operation === "pass" || operation === "light" || operation === "full" || operation === "adaptive") override.qualityGate = operation
      else if (!["status", "explain"].includes(operation)) return
      if (operation !== "status" && operation !== "explain" && operation !== "reset") current.state.override = override
      if (operation === "status") {
        const model = current.state.lastModel ? { providerID: current.state.lastModel.providerID, id: current.state.lastModel.modelID } : undefined
        const settings = loadSettings()
        const active = settings.invalidConfig ? {} : effectiveOverride(sessionID, current.state)
        const sources = { ...settings.sources }
        if (active.behavior) sources.behavior = "session"
        if (active.scope) sources.scope = "session"
        if (active.qualityGate) sources.qualityGate = "session"
        if (active.unsupportedModel) sources.unsupportedModel = "session"
        output.parts.push({ type: "text", text: statusText({ ...settings, ...active, sources }, current.state, model) })
      } else if (operation === "explain") {
        const decision = current.state.lastDecision
        output.parts.push({ type: "text", text: decision ? `Prompt Optimizer decision\n\nAction: ${decision.action.toUpperCase()}\nProfile: ${decision.profile.toUpperCase()}\nGate: ${(decision.gate ?? "not selected").toUpperCase()}\nReason: ${decision.reason}` : "Prompt Optimizer has no decision for this session yet." })
      } else {
        touchSession(key, current)
        output.parts.push({ type: "text", text: `Prompt Optimizer session override: ${operation}. Persistent configuration was not changed.` })
      }
    },
  }
}

export default { id: "prompt-optimizer", server }
