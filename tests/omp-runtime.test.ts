import { test, type TestContext } from "node:test"
import assert from "node:assert/strict"
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, renameSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import omp from "../adapters/omp/extensions/prompt-optimizer/index"

import type { RuntimeContext, RuntimeTool, RuntimeCommand } from "../adapters/omp/extensions/prompt-optimizer/runtime"

// Exact IDs and registry aliases must inject the same canonical guidance.
const profileLabels = [
  ["gemini-4-hydrogen", "Gemini 4 Hydrogen"],
  ["google/gemini-4-hydrogen", "Gemini 4 Hydrogen"],
  ["gemini-4-carbon", "Gemini 4 Carbon"],
  ["gemini-4-neon", "Gemini 4 Neon"],
  ["google/gemini-4-neon", "Gemini 4 Neon"],
  ["claude-fable-5.2", "Claude Fable 5.2"],
  ["claude-fable-5-2", "Claude Fable 5.2"],
  ["glm-5.3-flashx", "GLM-5.3 FlashX"],
  ["z-ai/GLM_5.3_FLASHX-latest", "GLM-5.3 FlashX"],
  ["kimi-k3.1-pro", "Kimi K3.1 Pro"],
  ["moonshotai/kimi-k3-1-pro-latest", "Kimi K3.1 Pro"],
  ["minimax-m3.1-flash", "MiniMax M3.1 Flash"],
  ["muse-wonder", "Muse Wonder"],
  ["meta/muse-wonder-1.0", "Muse Wonder"],
  ["vendor/GLM_5_2-latest", "GLM-5.2"],
  ["vendor/MUSE_SPARK_1_3-latest", "Muse Spark 1.3"],
  ["proxy/qwen3.8-max-2026-09-02", "Qwen3.8-Max"],
  ["proxy/deepseek-v4.1-flash-1017", "DeepSeek V4.1 Flash"],
] as const

function harness(t: TestContext, config: unknown = {}) {
  const root = mkdtempSync(join(tmpdir(), "upo-omp-"))
  t.after(() => rmSync(root, { recursive: true, force: true }))
  t.mock.method(require("node:os"), "homedir", () => root)
  writeFileSync(join(root, ".prompt-optimizer.json"), JSON.stringify(config))
  type StartEvent = { systemPrompt: string | string[]; prompt?: string }
  const handlers: Record<string, (event: StartEvent, ctx: RuntimeContext) => Promise<{ systemPrompt: StartEvent["systemPrompt"] } | void>> = {}
  let tool!: RuntimeTool
  const commands: Record<string, RuntimeCommand> = {}
  const schema = { object: (shape: unknown) => shape, string: () => ({ describe: () => ({ type: "string" }) }) }
  const submitted = t.mock.fn<(text: string) => Promise<void>>(async () => {})
  const display = t.mock.fn()
  const sideTurn = t.mock.fn(async (_options: { promptText: string; dedupeReply: false }) => ({ replyText: "Reusable prompt" }))
  const notify = t.mock.fn()
  omp({ zod: schema, on: (name: string, fn: typeof handlers[string]) => { handlers[name] = fn }, registerTool: (value: RuntimeTool) => { tool = value }, registerCommand: (name: string, value: RuntimeCommand) => { commands[name] = value }, sendUserMessage: submitted, sendMessage: display })
  const ctx = { cwd: root, model: { id: "gpt-6-sol", provider: "test" }, hasUI: true, sessionManager: { getSessionId: () => "same-id" }, ui: { notify, confirm: async () => true, editor: async (): Promise<string | undefined> => undefined }, isIdle: () => true, hasPendingMessages: () => false, runEphemeralTurn: sideTurn }
  const startNative = (prompt = "") => handlers.before_agent_start({ systemPrompt: ["HOST POLICY", "HOST TOOLS"], prompt }, ctx)
  const start = async () => {
    const result = await startNative()
    if (result) {
      assert.ok(Array.isArray(result.systemPrompt))
      return { systemPrompt: result.systemPrompt.join("\n\n") }
    }
  }
  return { handlers, tool, command: commands["prompt-optimizer"], commands, ctx, root, start, startNative, submitted, display, sideTurn, notify }
}

test("OMP registers native zod tool and preserves host prompt with exact routing", async t => {
  const h = harness(t)
  assert.deepEqual(h.tool.parameters, { optimized_prompt: { type: "string" } })
  const result = await h.start()
  assert.ok(result)
  assert.match(result.systemPrompt, /^HOST POLICY\n\nHOST TOOLS\n\n/)
  assert.match(result.systemPrompt, /GPT-6 Sol/)
  h.ctx.model = { id: "unknown", provider: "sol" }
  assert.equal(await h.start(), undefined)
  h.ctx.model.id = "gpt-6-sol-extra"
  assert.equal(await h.start(), undefined)
})

test("invalid config remains OFF despite session AUTO override", async t => {
  const h = harness(t, { scope: "invalid" })
  await h.command.handler("auto", h.ctx)
  assert.equal(await h.start(), undefined)
  writeFileSync(join(h.root, ".prompt-optimizer.json"), "{broken")
  assert.equal(await h.start(), undefined)
})

test("OMP refreshes cached config after atomic replacement and still fails closed on malformed JSON", async t => {
  const h = harness(t, { qualityGate: "pass" })
  const configPath = join(h.root, ".prompt-optimizer.json")
  const initial = await h.start()
  assert.ok(initial)
  assert.match(initial.systemPrompt, /Selected quality gate: PASS/)

  const replacementPath = join(h.root, "replacement.json")
  writeFileSync(replacementPath, JSON.stringify({ qualityGate: "full" }))
  renameSync(replacementPath, configPath)
  const updated = await h.start()
  assert.ok(updated)
  assert.match(updated.systemPrompt, /Selected quality gate: FULL/)

  writeFileSync(configPath, "{broken")
  assert.equal(await h.start(), undefined)
})

test("first scope counts unsupported turns and OFF turns", async t => {
  const h = harness(t, { scope: "first" })
  h.ctx.model.id = "unknown"
  assert.equal(await h.start(), undefined)
  h.ctx.model.id = "gpt-6-sol"
  assert.equal(await h.start(), undefined)
  await h.handlers.session_shutdown({ systemPrompt: "" }, h.ctx)
  await h.command.handler("off", h.ctx)
  await h.start()
  await h.command.handler("auto", h.ctx)
  assert.equal(await h.start(), undefined)
})

test("generic fallback is explicit and state is factory-local", async t => {
  const a = harness(t, { unsupportedModel: "generic" })
  const b = harness(t, { unsupportedModel: "generic" })
  await a.command.handler("off", a.ctx)
  assert.equal(await a.start(), undefined)
  b.ctx.model.id = "unknown"
  const result = await b.start()
  assert.ok(result)
  assert.match(result.systemPrompt, /Neutral model fallback/)
})

test("PREVIEW approves exactly once and rejects noneligible calls", async t => {
  const h = harness(t, { behavior: "preview" })
  await h.start()
  const invoke = () => h.tool.execute("id", { optimized_prompt: "Exact prompt" }, undefined, undefined, h.ctx)
  assert.equal((await invoke()).details.approved, true)
  assert.equal((await invoke()).details.approved, false)
  await h.start()
  h.ctx.hasUI = false
  assert.match((await invoke()).content[0].text, /PREVIEW_UNAVAILABLE/)
  h.ctx.hasUI = true
  h.ctx.ui.confirm = async () => false
  h.ctx.ui.editor = async () => "Edited prompt"
  assert.equal((await invoke()).details.prompt, "Edited prompt")
  await h.command.handler("off", h.ctx)
  assert.equal((await invoke()).details.approved, false)
})

test("global invalid configuration cannot be masked by project settings", async t => {
  const h = harness(t, { behavior: "auto" })
  const dir = join(h.root, ".config", "prompt-optimizer")
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, "config.json"), JSON.stringify({ schemaVersion: 2 }))
  assert.equal(await h.start(), undefined)
})

test("OMP injects canonical guidance for exact model IDs and aliases", async t => {
  const h = harness(t, { qualityGate: "full" })
  for (const [id, label] of profileLabels) {
    h.ctx.model = { id, provider: "proxy" }
    const result = await h.start()
    assert.ok(result, id)
    assert.match(result.systemPrompt, /^HOST POLICY\n\n/, id)
    assert.ok(result.systemPrompt.includes(`${label}:`), `${id} must inject ${label} guidance`)
    assert.match(result.systemPrompt, /Preserve intent, exact literals, hard constraints/)
  }
})
test("OMP adaptive and pinned gates preserve the canonical PASS/LIGHT/FULL contract", async t => {
  const h = harness(t)
  const adaptive = await h.start()
  assert.ok(adaptive)
  assert.match(adaptive.systemPrompt, /PASS when the request is already precise; keep it unchanged/)
  assert.match(adaptive.systemPrompt, /LIGHT only for a missing high-value scope boundary/)
  assert.match(adaptive.systemPrompt, /FULL only for genuinely complex/)
  assert.match(adaptive.systemPrompt, /If FULL is selected, use only task-relevant context and details that change execution/)

  writeFileSync(join(h.root, ".prompt-optimizer.json"), JSON.stringify({ qualityGate: "pass" }))
  const pinnedPass = await h.start()
  assert.ok(pinnedPass)
  assert.match(pinnedPass.systemPrompt, /Selected quality gate: PASS\. Keep a precise request unchanged/)

  writeFileSync(join(h.root, ".prompt-optimizer.json"), JSON.stringify({ qualityGate: "full" }))
  const full = await h.start()
  assert.ok(full)
  assert.match(full.systemPrompt, /Selected quality gate: FULL/)
  assert.match(full.systemPrompt, /For coding, use relevant repository state, affected interfaces, root-cause evidence, and validation/)
  assert.match(full.systemPrompt, /Do not fill template fields mechanically/)
})

test("OMP PREVIEW retains its quality gate and keeps precise PASS requests unchanged", async t => {
  const h = harness(t, { behavior: "preview", qualityGate: "adaptive" })
  const output = await h.start()
  assert.ok(output)
  assert.match(output.systemPrompt, /PASS when the request is already precise/)
  assert.match(output.systemPrompt, /keep it unchanged/)
  assert.match(output.systemPrompt, /PREVIEW MODE/)
  assert.match(output.systemPrompt, /If PASS leaves the request unchanged, show the original text/)
  assert.doesNotMatch(output.systemPrompt, /AUTO MODE/)
})

test("OMP model aliases inject exactly their canonical profile guidance", async t => {
  const h = harness(t, { qualityGate: "full" })
  for (const [canonical, alias] of [
    ["claude-fable-5.1", "vendor/CLAUDE_FABLE_5_1-latest"],
    ["glm-5.2", "vendor/GLM_5_2-latest"],
    ["muse-spark-1.3", "vendor/MUSE_SPARK_1_3-latest"],
    ["qwen3.8-max", "proxy/qwen3.8-max-2026-09-02"],
    ["deepseek-v4.1-flash", "proxy/deepseek-v4.1-flash-1017"],
  ]) {
    h.ctx.model = { id: canonical, provider: "proxy" }
    const expected = await h.start()
    h.ctx.model = { id: alias, provider: "proxy" }
    const actual = await h.start()
    assert.ok(expected, canonical)
    assert.ok(actual, alias)
    assert.equal(actual.systemPrompt, expected.systemPrompt, `${alias} must use the exact ${canonical} guidance`)
  }
})

test("OMP leaves unknown variants to the unsupported-model policy", async t => {
  const h = harness(t)
  for (const id of [
    "gemini-4-hydrogen-extra", "gemini-4-hydrogens", "gemini-4-carbon-copy", "gemini-4-neon-extra", "gemini-4-neons", "gemini-40-neon", "gemini-4.0-neon", "glm-5.3-flashxx",
    "glm-5.3-flashh", "glm-5.3-flashx-legal", "glm-5.3-flashx-legals", "glm-5.30-flashx",
    "kimi-k3.1", "kimi-k3.10-pro", "kimi-k3-pro", "minimax-m3.1", "minimax-m31-flash",
    "muse", "muse-spark", "muse-wonder-1.1", "muse-wonder-extra", "muse-wonder-full", "muse-wonderful",
    "claude-fable-5.2-extra", "claude-fable-5.20", "deepseek-v4.1-flash-1018",
  ]) {
    h.ctx.model = { id, provider: "proxy" }
    assert.equal(await h.start(), undefined, id)
  }
  h.ctx.model = { id: "unknown", provider: "muse-wonder" }
  assert.equal(await h.start(), undefined)
})

test("OMP generic fallback stays model-agnostic for a newly supported leaf", async t => {
  const h = harness(t, { unsupportedModel: "generic" })
  h.ctx.model = { id: "muse-wonder-extra", provider: "meta" }
  const result = await h.start()
  assert.ok(result)
  assert.match(result.systemPrompt, /^HOST POLICY\n\n/)
  assert.match(result.systemPrompt, /Neutral model fallback/)
  assert.doesNotMatch(result.systemPrompt, /Muse Wonder/)
})

test("/prompt honors PREVIEW even after the automatic first turn", async t => {
  const h = harness(t, { behavior: "preview", scope: "first" })
  await h.startNative()
  const task = "Review `src/a.ts`.\nDo not edit files.  "
  await h.commands.prompt.handler(task, h.ctx)
  const [input] = h.submitted.mock.calls[0].arguments
  assert.equal(input, task)
  const result = await h.startNative(input)
  assert.ok(result && Array.isArray(result.systemPrompt))
  assert.deepEqual(result.systemPrompt.slice(0, 2), ["HOST POLICY", "HOST TOOLS"])
  assert.match(result.systemPrompt[2], /GPT-6 Sol/)
  assert.match(result.systemPrompt[2], /PREVIEW MODE/)
  const preview = () => h.tool.execute("id", { optimized_prompt: input }, undefined, undefined, h.ctx)
  assert.deepEqual((await preview()).details, { approved: true, prompt: input })
  assert.equal((await preview()).details.approved, false)
  assert.equal(await h.startNative("ordinary request"), undefined)
  assert.equal((await preview()).details.approved, false)
  assert.equal(h.sideTurn.mock.callCount(), 0)
})
test("/prompt works when automatic shaping is off but does not steer a live turn", async t => {
  const h = harness(t, { behavior: "off" })
  assert.equal(await h.startNative(), undefined)
  h.ctx.isIdle = () => false
  await h.commands.prompt.handler("Fix the login test.", h.ctx)
  assert.equal(h.submitted.mock.callCount(), 0)
  h.ctx.isIdle = () => true
  await h.commands.prompt.handler("Fix the login test.", h.ctx)
  assert.equal(h.submitted.mock.calls[0].arguments[0], "Fix the login test.")
  const result = await h.startNative(h.submitted.mock.calls[0].arguments[0])
  assert.ok(result)
  assert.match(result.systemPrompt[2], /AUTO MODE/)
})
test("/prompt-only uses the active profile and displays a side-turn result without starting a main turn", async t => {
  const h = harness(t, { behavior: "preview", qualityGate: "light" })
  h.ctx.model.id = "google/gemini-4-neon"
  const task = "Review `src/a.ts`.\nDo not execute any commands."
  await h.commands["prompt-only"].handler(task, h.ctx)
  const [request] = h.sideTurn.mock.calls[0].arguments
  assert.equal(request.dedupeReply, false)
  assert.equal("tools" in request, false)
  assert.match(request.promptText, /Gemini 4 Neon/)
  assert.match(request.promptText, /Selected quality gate: LIGHT/)
  assert.match(request.promptText, /Do not perform the task or call tools/)
  assert.ok(request.promptText.endsWith(task))
  assert.equal(h.submitted.mock.callCount(), 0)
  assert.deepEqual(h.display.mock.calls[0].arguments, [
    { customType: "prompt-optimizer-result", content: "Reusable prompt", display: true, excludeFromContext: true },
    { triggerTurn: false },
  ])
})

test("manual commands fail closed on malformed settings or unsupported models with skip", async t => {
  const h = harness(t, { qualityGate: "invalid" })
  for (const name of ["prompt", "prompt-only"]) await h.commands[name].handler("Review the change", h.ctx)
  writeFileSync(join(h.root, ".prompt-optimizer.json"), JSON.stringify({ unsupportedModel: "skip" }))
  h.ctx.model.id = "unknown-model"
  for (const name of ["prompt", "prompt-only"]) await h.commands[name].handler("Review the change", h.ctx)
  assert.equal(h.submitted.mock.callCount(), 0)
  assert.equal(h.sideTurn.mock.callCount(), 0)
  assert.equal(h.notify.mock.callCount(), 4)
})
