// Shared runtime mirrored from the Pi adapter; keep behavior changes synchronized.
import { readFileSync, statSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"
import { resolvePiProfile, type Profile } from "./model-registry"

export type RuntimeContext = {
  cwd: string
  model?: { id?: string; provider?: string }
  hasUI: boolean
  sessionManager?: { getSessionId?(): string }
  ui: {
    notify(message: string, level: string): void
    confirm(title: string, prompt: string, options?: { signal?: AbortSignal }): Promise<boolean>
    editor(title: string, prompt: string, options?: { signal?: AbortSignal }): Promise<string | undefined>
  }
}
export type RuntimeStartEvent = {
  systemPrompt: RuntimeSystemPrompt
  prompt?: string
  reason?: "prompt" | "revive"
  images?: readonly unknown[]
}
type PreviewFailure = "cancelled" | "stale" | "unavailable" | "rejected" | "duplicate"
type RuntimeResult = { content: { type: string; text: string }[]; details: { approved: boolean; prompt?: string; status?: PreviewFailure } }
export type RuntimeTool = { name: string; label: string; description: string; parameters: unknown; execute(id: string, params: { optimized_prompt: string }, signal: AbortSignal | undefined, update: unknown, ctx: RuntimeContext): Promise<RuntimeResult> }
export type RuntimeCommand = { description: string; handler(args: string, ctx: RuntimeContext): Promise<void> }
export type RuntimeSystemPrompt = string | string[]
export type RuntimeAPI = {
  on(name: string, handler: (event: RuntimeStartEvent, ctx: RuntimeContext) => Promise<{ systemPrompt: RuntimeSystemPrompt } | void>): void
  registerTool(tool: RuntimeTool): void
  registerCommand(name: string, command: RuntimeCommand): void
}
type Behavior = "auto" | "preview" | "off"
type Scope = "first" | "all"
type QualityGate = "pass" | "light" | "full" | "adaptive"
type ShapingExperiment = "auto-pass" | "brief-light" | "brief-full" | "shared-guidance"
type PreviewTurn = { used: boolean; cancelDialog?: () => void }
export type OptimizerSettings = { behavior: Behavior; scope: Scope; qualityGate: QualityGate; unsupportedModel: "skip"|"generic"; invalid: boolean }
export type ManualOptimizer = {
  manualGuidance(ctx: RuntimeContext): string | undefined
  markManualPrompt(ctx: RuntimeContext): void
  cancelManualPrompt(ctx: RuntimeContext): void
}
const BASE_COMMON = `Preserve intent, exact literals, hard constraints, project rules, required verification and approval boundaries; do not invent requirements. Keep prompts as lean as the task/model permits. Native Reasoning First: no hidden-CoT requests or generic 'think step by step'. User instructions override this preflight.`
const BASE_GATE = `Prompt Optimizer v5.20: apply the selected PASS/LIGHT/FULL gate. ${BASE_COMMON}`
const FULL_ELIGIBILITY = `genuinely complex, ambiguous, multi-part, long-horizon, multimodal, research, migration, or consequential work.`
const FULL_DETAILS = `Build a concise brief from task-relevant context; include only useful objective, scope, constraints, approval, success, verification, and output details. For coding, use relevant repository state, affected interfaces, root-cause evidence, and validation. For refactors/migrations, preserve contracts and address dependencies, compatibility, rollout, and regression checks. For research, specify source quality, freshness, and evidence. Do not fill template fields mechanically.`
const ADAPTIVE_GATE = `Adaptive quality gate: select before profile guidance. PASS when the request is already precise; keep it unchanged without a duplicate brief or profile shaping. LIGHT only for a missing high-value scope boundary, preserved behavior, hard constraint, output shape, approval boundary, or observable done criterion. FULL only for ${FULL_ELIGIBILITY} If FULL is selected, use only task-relevant context and details that change execution.`
const LIGHT_GATE = `Selected quality gate: LIGHT. Add only a missing high-value scope boundary, preserved behavior, hard constraint, output shape, approval boundary, or observable done criterion.`
const FULL_GATE = `Selected quality gate: FULL. Use a full brief only for ${FULL_ELIGIBILITY} ${FULL_DETAILS}`
const BRIEF_LIGHT_GATE = "Selected quality gate: LIGHT. Fill only a missing detail that changes execution."
const BRIEF_FULL_GATE = "Selected quality gate: FULL. For a genuinely complex task, use a concise brief with relevant scope, constraints and verification."
const SHARED_GUIDANCE = "Use clear objectives and observable results."
const PASS_GATE = `Selected quality gate: PASS. Keep a precise request unchanged; otherwise use only the leanest model-appropriate normalization without new requirements or unnecessary structure.`
const PREVIEW = `PREVIEW MODE: form the exact prompt under the selected quality gate and call prompt_optimizer_preview exactly once for this user-turn before mutating/external work. Read-only context resolution may happen first. If PASS leaves the request unchanged, show the original text. After explicit approval, execute the approved or edited prompt; do not preview again this turn.`
const AUTO = `AUTO MODE: apply the selected quality gate, then execute authorized work in this turn.`

const GLM_53_HINT = "GLM-5.3 or GLM-5.3-Flash: outcome/context/hard constraints/acceptance/autonomous end-to-end; avoid microstep scaffolding."
const hints: Record<Profile, string> = {
  "claude-fable-5.2": "Claude Fable 5.2: complete authorized work within scope; diagnose ordinary obstacles and report deliberate blockers. Preserve host/user approvals and style constraints; do not add broad code-ownership wording, think-less lines, hard style caps or token-budget scaffolding. Use self-contained final evidence; effort and signed history remain host-controlled.",
  "claude-fable-5.1": "Claude Fable 5.1: end-to-end authorized work; targeted edits; batch independent tools; bounded scope/test coverage; preserve constraints in compaction; useful progress only; XML/examples/long-context ordering conditionally; verify behavior, not only tests.",
  "claude-fable-5": "Claude Fable 5: objective/context/boundaries/acceptance; high autonomy; tool-grounded progress; labeled long-context sources; examples/XML conditionally; strong scope guard and behavior verification; no legacy microsteps/reasoning extraction.",
  "claude-opus-5.5": "Claude Opus 5.5: complete task and observable done criteria; continue authorized reversible work; preserve checks; targeted evidence and concrete scope/review criteria; label long-context sources; verify behavior and mark unconfirmed findings; no generic think-hard scaffolding.",
  "claude-opus-5": "Claude Opus 5: complete task spec upfront; strong scope; keep required checks without generic review loops; label long-context sources and verify behavior rather than only tests.",
  "claude-opus-4.8": "Claude Opus 4.8: literal explicit scope propagation; require evidence when needed; concrete frontend direction and review criteria; label long-context sources and verify behavior rather than only tests.",
  "claude-sonnet-5.5": "Claude Sonnet 5.5: bounded objective/scope/deliverable with explicit initiative and stop conditions; continue authorized work without premature check-ins; batch independent tools; verify coding changes; use examples/XML only when useful; report completed, verified and unconfirmed work; runtime controls effort.",
  "claude-sonnet-5": "Claude Sonnet 5: direct task, explicit affected scope/constraints/acceptance; inspect relevant patterns; concrete completion/review evidence; examples/XML only when useful; no legacy thinking-budget/CoT.",
  "glm-5.3-flashx": "GLM-5.3 FlashX: Goal/Context/Constraints/Done-when brief; plan before executing genuinely complex work; for visual/render/Office/CAD deliverables compare actual rendered output against requirements and report verified results and remaining risks. Keep native thinking and tool history host-controlled; no manual CoT.",
  "glm-5.3": GLM_53_HINT,
  "glm-5.3-flash": GLM_53_HINT,
  "glm-5.2": "GLM-5.2: inspect architecture/dependencies/interfaces; short plan if useful; implement and run relevant validation.",
  "deepseek-v4.1-flash": "DeepSeek V4.1 Flash: compact task/context/exact literals/hard constraints/required verification/done; authorized end-to-end work; explicit output/tool-schema/JSON/image asks only when needed; no manual CoT.",
  "deepseek-v4-flash": "DeepSeek V4 Flash: compact direct task/context/constraints/required verification/done; no manual CoT.",
  "deepseek-v4-pro": "DeepSeek V4 Pro: complete objective/context/scope/non-negotiable constraints/acceptance; autonomous debug/validation; no manual CoT.",
  "kimi-k3.1-pro": "Kimi K3.1 Pro: compact objective, decisive context, exact constraints and acceptance; outline task steps or add delimiters/examples only where useful. Ground reference-based answers in supplied evidence and report missing information. Preserve authorized autonomy; native thinking, sampling, tool discovery and history are host concerns, not added prompt commands.",
  "kimi-k3": "Kimi K3: compact objective/context/constraints/acceptance, end-to-end autonomy; reasoning history is harness-only.",
  "muse-spark-1.3": "Muse Spark 1.3: why/inputs/objective/deliverable/structure/audience/quality, not tool choreography; genuine questions/consequential confirmation.",
  "muse-wonder": "Muse Wonder: explicit optimizer heuristic, not a dedicated vendor prompt template: describe outcome, relevant artifacts, constraints, deliverable and observable completion rather than tool choreography. Preserve host/user approvals, verify required behavior and report unresolved evidence. Do not borrow Muse Spark or Wonder Full behavior; endpoint/reasoning continuity stays host-controlled.",
  "minimax-m3.1-flash": "MiniMax M3.1 Flash: explicit optimizer heuristic, not a dedicated vendor prompt template: compact outcome, decisive context, exact literals, hard constraints, requested output and completion criteria. No brittle scaffolding or requests to expose reasoning; native adaptive thinking, sampling and complete assistant-history replay remain host-controlled.",
  "hy4-preview": "Hy4-preview: direct goal/boundaries/done/stop; suppress overthinking and repeated generic verification.",
  "qwen3.8-max": "Qwen3.8-Max: goal/context/constraints/acceptance + autonomous tool-feedback loop; no repeated manual decomposition; clear tools.",
  "gemini-3.8-flash": "Gemini 3.8 Flash: concise/direct; use PASS/LIGHT aggressively; for long context put source data first and the specific task at the end; avoid verbose templates.",
  "gemini-4-argon": "Gemini 4 Argon: state the objective, relevant context, constraints and requested output; use structure/examples for ambiguity or non-obvious formats, and state scope/dependencies/verification for complex multi-file work. Delimit untrusted source material. Iterate recurring prompts against representative inputs. Keep context relevant and leave output headroom; reasoning and API controls stay host-managed; no manual CoT.",
  "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite: keep high-throughput prompts compact and explicit; state objective, relevant inputs, hard constraints, requested output and only needed validation. For extraction define fields, schema and handling of missing or ambiguous values; keep thinking, sampling and API controls host-managed.",
  "gemini-4-hydrogen": "Gemini 4 Hydrogen: state the objective, relevant context, constraints and requested output; use structure/examples for ambiguity or non-obvious formats, and state scope/dependencies/verification for complex multi-file work. Delimit untrusted source material. Iterate recurring prompts against representative inputs. Keep context relevant and leave output headroom; reasoning and API controls stay host-managed; no manual CoT.",
  "gemini-4-carbon": "Gemini 4 Carbon: state the objective, relevant context, constraints and requested output; use structure/examples for ambiguity or non-obvious formats, and state scope/dependencies/verification for complex multi-file work. For image/document input, name the needed extraction or comparison. Delimit untrusted source material. Iterate recurring prompts against representative inputs. Keep context relevant and leave output headroom; reasoning and API controls stay host-managed; no manual CoT.",
  "gemini-4-neon": "Gemini 4 Neon: state the objective, relevant context, constraints and requested output; use structure/examples for ambiguity or non-obvious formats, and state scope/dependencies/verification for complex work. For image/document input, name the needed extraction or comparison. Delimit untrusted source material. Iterate recurring prompts against representative inputs. Keep context relevant and leave output headroom in the unified context; reasoning and API controls stay host-managed; no manual CoT.",
  "grok-4.6": "Grok 4.6: direct objective/context/constraints/evidence-tool policy/acceptance; native reasoning handles depth.",
  astra: "GPT-6 Astra: lean scope and explicit done boundary; for authorized implementation/bugfix work continue through implementation, inspection, fixes caused by the change, and affected validation; avoid needless approval, repo-wide reading, and generic over-testing.",
  sol: "GPT-6 Sol: preserve decisive context, hard constraints, approval boundaries and observable completion; infer routine intent and follow through on authorized work with proportionate validation.",
  "gpt-6.2-astra": "GPT-6.2 Astra: concise/direct briefs; for code state repository conventions and caller behavior; when intent is clear, complete authorized work, and make long-task final answers self-contained. Specify audience, tone or visual style only when relevant.",
  "gpt-6.2-sol": "GPT-6.2 Sol: direct outcome/context/constraints/expected result and relevant coding conventions; allow reversible assumptions and authorized follow-through; make long-task final answers self-contained. Family starting point, not measured Sol-only behavior.",
  "gpt-6.1-sol": "GPT-6.1 Sol: lean outcome/decisive context/scope/approval boundaries/observable completion; continue authorized work through relevant validation; bounded current evidence for research; effort is runtime, not prompt text.",
  "gpt-6.1-terra": "GPT-6.1 Terra: state the visual or repository context that must be inspected, compared, extracted, or changed; preserve exact constraints, approval boundaries, requested output and correctness-critical validation. Keep reasoning effort, tools and image/API controls in the host runtime.",
  "gpt-6-cyber": "GPT-6 Cyber: state the authorized target/environment, security scope, constraints, evidence and acceptance criteria; keep testing bounded to approved systems and report verified findings, residual risk and unverified assumptions. Access, tools and safety controls remain host-managed.",
  luna: "GPT-6 Luna: compact bounded brief with one outcome, decisive context, hard constraints, exact output shape when needed, and correctness-critical validation.",
  "gpt-5.6-luna": "GPT-5.6 Luna: leanest bounded GPT-5.6 brief without losing correctness-critical context.",
  "gpt-5.6-sol": "GPT-5.6 Sol: lean outcome-focused brief, decisive context, autonomy/approval boundaries, success criteria, focused tools.",
  terra: "GPT-5.6 Terra: lean complete brief, one instruction once, autonomy/approval boundaries, focused tools, proportionate validation.",
}

function normalizeQualityGate(value: unknown): QualityGate | undefined {
  if (["pass", "light", "full", "adaptive"].includes(String(value))) return value as QualityGate
  if (typeof value === "boolean") return value ? "adaptive" : "pass"
  return undefined
}

function gateInstructions(gate: QualityGate): string {
  switch (gate) {
    case "pass": return PASS_GATE
    case "light": return LIGHT_GATE
    case "full": return FULL_GATE
    case "adaptive": return ADAPTIVE_GATE
  }
}

function hintFor(model: RuntimeContext["model"]): string | undefined {
  const profile = resolvePiProfile(model?.id)
  return profile ? hints[profile] : undefined
}

type ConfigFileSnapshot = { mtimeNs: bigint; ctimeNs: bigint; size: bigint; ino: bigint; data: Record<string, unknown>; invalid: boolean }
type ConfigSnapshot = { data: Record<string, unknown>; invalid: boolean }

const CONFIG_CACHE_LIMIT = 64

function readConfig(paths: string[], cache: Map<string, ConfigFileSnapshot>): ConfigSnapshot {
  let data: Record<string, unknown> = {}
  let invalid = false
  for (const path of paths) {
    let stat: { mtimeNs: bigint; ctimeNs: bigint; size: bigint; ino: bigint } | undefined
    try {
      stat = statSync(path, { bigint: true })
    } catch (error) {
      const code = (error as NodeJS.ErrnoException).code
      if (code === "ENOENT" || code === "ENOTDIR") {
        cache.delete(path)
        continue
      }
      cache.delete(path)
      invalid = true
      continue
    }
    try {
      let snapshot = cache.get(path)
      if (!snapshot || snapshot.mtimeNs !== stat.mtimeNs || snapshot.ctimeNs !== stat.ctimeNs
        || snapshot.size !== stat.size || snapshot.ino !== stat.ino) {
        let fileData: Record<string, unknown> = {}
        let fileInvalid = false
        try {
          const parsed: unknown = JSON.parse(readFileSync(path, "utf8"))
          if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
            fileInvalid = true
          } else {
            const value = parsed as Record<string, unknown>
            fileInvalid = ("behavior" in value && (typeof value.behavior !== "string" || !["auto", "preview", "off"].includes(value.behavior)))
              || ("schemaVersion" in value && (typeof value.schemaVersion !== "number" || value.schemaVersion !== 1))
              || ("scope" in value && (typeof value.scope !== "string" || !["first", "all"].includes(value.scope)))
              || ("qualityGate" in value && normalizeQualityGate(value.qualityGate) === undefined)
              || ("unsupportedModel" in value && (typeof value.unsupportedModel !== "string" || !["skip", "generic"].includes(value.unsupportedModel)))
            if (!fileInvalid) fileData = value
          }
        } catch {
          fileInvalid = true
        }
        snapshot = { mtimeNs: stat.mtimeNs, ctimeNs: stat.ctimeNs, size: stat.size, ino: stat.ino, data: fileData, invalid: fileInvalid }
        cache.set(path, snapshot)
        if (cache.size > CONFIG_CACHE_LIMIT) cache.delete(cache.keys().next().value as string)
      }
      data = { ...data, ...snapshot.data }
      invalid ||= snapshot.invalid
    } catch {
      cache.delete(path)
      invalid = true
    }
  }
  return { data, invalid }
}

export function registerOptimizer(
  pi: RuntimeAPI,
  parameters: unknown,
  selectExperiment?: (event: RuntimeStartEvent) => ShapingExperiment | undefined,
): ManualOptimizer {
const sessionBehaviors = new Map<string, Behavior>()
const sessionTurns = new Map<string, number>()
const manualPrompts = new Set<string>()
const previewTurns = new Map<string, PreviewTurn>()

const configCache = new Map<string, ConfigFileSnapshot>()

function boundSessions(sid: string): void {
  if (!sessionTurns.has(sid) && sessionTurns.size >= 200) {
    const oldest = sessionTurns.keys().next().value as string
    clearSession(oldest)
  }
}

function clearPreview(sid: string): void {
  const preview = previewTurns.get(sid)
  previewTurns.delete(sid)
  preview?.cancelDialog?.()
}

function clearSession(sid: string): void {
  clearPreview(sid)
  sessionBehaviors.delete(sid)
  sessionTurns.delete(sid)
  manualPrompts.delete(sid)
}

function previewResult(status: PreviewFailure, text: string): RuntimeResult {
  return { content: [{ type: "text", text }], details: { approved: false, status } }
}

function cfg(ctx: RuntimeContext): OptimizerSettings {
  const sid = String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
  const paths = [join(homedir(), ".config", "prompt-optimizer", "config.json"), join(ctx.cwd, ".prompt-optimizer.json")]
  const { data, invalid: invalidConfig } = readConfig(paths, configCache)
  return {
    invalid: invalidConfig,
    behavior: invalidConfig ? "off" : sessionBehaviors.get(sid) ?? (["auto", "preview", "off"].includes(String(data.behavior)) ? data.behavior as Behavior : "auto"),
    scope: ["first", "all"].includes(String(data.scope)) ? data.scope as Scope : "all",
    qualityGate: normalizeQualityGate(data.qualityGate) ?? "adaptive",
    unsupportedModel: data.unsupportedModel === "generic" ? "generic" : "skip",
  }
}

function guidance(ctx: RuntimeContext, settings: OptimizerSettings, experiment?: ShapingExperiment): string | undefined {
  if (settings.invalid) return
  const hint = hintFor(ctx.model)
  if (!hint && settings.unsupportedModel === "skip") return
  const gate = experiment === "brief-light" && settings.qualityGate === "light" ? BRIEF_LIGHT_GATE
    : experiment === "brief-full" && settings.qualityGate === "full" ? BRIEF_FULL_GATE
    : gateInstructions(settings.qualityGate)
  const profile = hint && experiment === "shared-guidance" ? SHARED_GUIDANCE : hint
  return `${BASE_GATE}\n${gate}\n${profile ?? 'Neutral model fallback: use model/provider-neutral shaping only.'}`
}
  pi.on("session_start", async (_event: unknown, ctx:RuntimeContext) => {
    const sid = String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
    boundSessions(sid)
    if (!sessionTurns.has(sid)) sessionTurns.set(sid, 0)
  })
  pi.on("session_shutdown", async (_event: unknown, ctx:RuntimeContext) => {
    const sid = String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
    clearSession(sid)
  })

  pi.registerTool({
    name: "prompt_optimizer_preview",
    label: "Prompt preview",
    description: "Show the exact optimized execution prompt for approval in Prompt Optimizer PREVIEW mode. Call once before mutating/external work when PREVIEW is active.",
    parameters,
    async execute(_id: string, params: { optimized_prompt: string }, signal: AbortSignal | undefined, _update: unknown, ctx:RuntimeContext) {
      const sid = String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
      const preview = previewTurns.get(sid)
      const settings = cfg(ctx)
      if (!preview || settings.behavior !== "preview" || (settings.unsupportedModel === "skip" && !hintFor(ctx.model))) {
        return previewResult("rejected", "PREVIEW_REJECTED: this turn is not eligible for Prompt Optimizer PREVIEW.")
      }
      if (preview.used) {
        return previewResult("duplicate", "PREVIEW_REJECTED: this user-turn already has a preview.")
      }
      const reject = "PROMPT_PREVIEW_REJECTED. Do not execute mutating/external work."
      if (signal?.aborted) return previewResult("cancelled", reject)
      if (!ctx.hasUI) {
        return previewResult("unavailable", "PREVIEW_UNAVAILABLE: no interactive UI. Print the optimized prompt and wait for explicit confirmation.")
      }

      const dialog = new AbortController()
      preview.used = true
      let cancel!: () => void
      const cancelled = new Promise<undefined>(resolve => {
        cancel = () => {
          resolve(undefined)
          dialog.abort()
        }
      })
      preview.cancelDialog = cancel
      const invalidation = () => {
        if (signal?.aborted) return previewResult("cancelled", reject)
        if (previewTurns.get(sid) !== preview
          || String(ctx.sessionManager?.getSessionId?.() ?? "__default__") !== sid
          || cfg(ctx).behavior !== "preview") {
          return previewResult("stale", "PROMPT_PREVIEW_STALE: this preview is no longer for the current user turn. Do not execute mutating/external work.")
        }
      }
      signal?.addEventListener("abort", cancel, { once: true })

      try {
        const confirmed = await Promise.race([
          ctx.ui.confirm("Prompt preview", params.optimized_prompt, { signal: dialog.signal }),
          cancelled,
        ])
        const afterConfirm = invalidation()
        if (afterConfirm) return afterConfirm
        if (confirmed) {
          return { content: [{ type: "text", text: `PROMPT_PREVIEW_APPROVED\n${params.optimized_prompt}` }], details: { approved: true, prompt: params.optimized_prompt } }
        }

        const edited = await Promise.race([
          ctx.ui.editor("Изменить prompt", params.optimized_prompt, { signal: dialog.signal }),
          cancelled,
        ])
        const afterEdit = invalidation()
        if (afterEdit) return afterEdit
        if (!edited?.trim()) return previewResult("rejected", reject)
        return { content: [{ type: "text", text: `PROMPT_PREVIEW_EDITED_AND_APPROVED\n${edited}` }], details: { approved: true, prompt: edited } }
      } catch {
        return invalidation() ?? previewResult("unavailable", "PREVIEW_UNAVAILABLE: dialog is unavailable. Print the optimized prompt and wait for explicit confirmation.")
      } finally {
        signal?.removeEventListener("abort", cancel)
        preview.cancelDialog = undefined
      }
    }
  })
  pi.registerCommand("prompt-optimizer", { description:"Prompt Optimizer settings: auto, preview, off, or status", handler: async (args:string,ctx:RuntimeContext)=>{
    const sid=String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
    boundSessions(sid)
    if (!sessionTurns.has(sid)) sessionTurns.set(sid, 0)
    const command=String(args ?? "").trim().toLowerCase()
    if (command === "auto" || command === "preview" || command === "off") {
      const previous = cfg(ctx).behavior
      sessionBehaviors.set(sid, command as Behavior)
      if (previous !== command) clearPreview(sid)
      ctx.ui.notify(`Prompt Optimizer: ${command.toUpperCase()}`, "info")
      return
    }
    if (command === "status" || !command) {
      const settings=cfg(ctx)
      ctx.ui.notify(`Prompt Optimizer: ${settings.behavior.toUpperCase()} (${settings.scope}, ${settings.qualityGate})`, "info")
      return
    }
    ctx.ui.notify("Usage: /prompt-optimizer auto|preview|off|status", "warning")
  } })
  pi.on("before_agent_start", async (event, ctx: RuntimeContext) => {
    const sid = String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
    clearPreview(sid)
    if (event.reason === "revive") return
    const settings = cfg(ctx)
    boundSessions(sid)

    const userTurn = (sessionTurns.get(sid) ?? 0) + 1
    sessionTurns.set(sid, userTurn)
    const manual = manualPrompts.delete(sid)
    if (!manual && (settings.behavior === "off" || (settings.scope === "first" && userTurn > 1))) return
    const experiment = !manual && settings.behavior === "auto"
      ? selectExperiment?.(event)
      : undefined
    if (experiment === "auto-pass" && settings.qualityGate === "adaptive") return
    const shaping = guidance(ctx, settings, experiment)
    if (!shaping) return
    const mode = settings.behavior === "preview" ? PREVIEW : AUTO
    if (settings.behavior === "preview") previewTurns.set(sid, { used: false })
    const instructions = `${shaping}\n${mode}`
    return { systemPrompt: Array.isArray(event.systemPrompt)
      ? [...event.systemPrompt, instructions]
      : `${event.systemPrompt}\n\n${instructions}` }
  })
  pi.on("agent_end", async (_event, ctx) => {
    clearPreview(String(ctx.sessionManager?.getSessionId?.() ?? "__default__"))
  })

  return {
    manualGuidance: (ctx: RuntimeContext) => guidance(ctx, cfg(ctx)),
    markManualPrompt: (ctx: RuntimeContext) => {
      const sid = String(ctx.sessionManager?.getSessionId?.() ?? "__default__")
      boundSessions(sid)
      manualPrompts.add(sid)
    },
    cancelManualPrompt: (ctx: RuntimeContext) => manualPrompts.delete(String(ctx.sessionManager?.getSessionId?.() ?? "__default__")),
  }
}
