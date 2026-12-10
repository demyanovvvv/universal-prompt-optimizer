#!/usr/bin/env node
// Offline production-shaping bridge for the real provider evaluation.
//
// Reads mode, model, system prompt input, and event fields from a JSON object
// on stdin; writes the shaped system prompt and the bounded hook report on
// stdout.
//
// The compiled OMP runtime is driven with a mock host context: a fresh
// temporary HOME and cwd (so no user or project configuration can change the
// result), a fixed session ID, a no-op UI, and the mode selected through the
// runtime's own /prompt-optimizer command. No model, provider, or network call
// is made here; the caller sends the shaped request to the model.
//
// The `before_agent_start` event models the OMP v18.18.9 contract: `reason`
// ("prompt" or "revive"), `prompt` (already-transformed host text), optional
// `images` (presence only here), and `systemPrompt` as either a single string
// (Pi-style host) or an array of native system sections (OMP). The fixture
// request is carried verbatim in `prompt`; the hook report exposes only its
// length and SHA-256 so reports never contain raw prompt text.
//
// The runtime path is supplied explicitly by evals/shaping.py so the same
// compiled artifact that OMP ships is used rather than a Python reimplementation.

import { createHash } from "node:crypto"
import { mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join, resolve } from "node:path"
import { pathToFileURL } from "node:url"

const MODES = new Set(["OFF", "AUTO", "PREVIEW"])
const GATES = new Set(["pass", "light", "full", "adaptive"])
const REASONS = new Set(["prompt", "revive"])
// OMP appends a section per directive; the string form uses the same separator.
const SECTION_SEPARATOR = "\n\n"
// Placeholder bytes for presence-only image events. Never decoded or sent.
const SYNTHETIC_IMAGE = Object.freeze({
  type: "image",
  data: "iVBORw0KGgo=",
  mimeType: "image/png",
})

function parseArguments(argv) {
  let runtimePath
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index]
    if (argument === "--runtime") {
      runtimePath = argv[index + 1]
      index += 1
    } else {
      throw new Error(`unknown argument: ${argument}`)
    }
  }
  if (!runtimePath) throw new Error("--runtime <compiled OMP runtime.js> is required")
  return resolve(runtimePath)
}

async function readStandardInput() {
  const chunks = []
  for await (const chunk of process.stdin) chunks.push(chunk)
  return Buffer.concat(chunks).toString("utf8")
}

function validateInput(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("stdin must be one JSON object")
  }
  if (!MODES.has(value.mode)) throw new Error("mode must be OFF, AUTO, or PREVIEW")
  if (typeof value.model !== "string" || !value.model.trim()) {
    throw new Error("model must be a non-empty string")
  }
  if (value.gate !== undefined && !GATES.has(value.gate)) throw new Error("gate must be pass, light, full, or adaptive")
  if (value.baseSystem !== undefined && value.systemSections !== undefined) {
    throw new Error("baseSystem and systemSections are mutually exclusive")
  }
  const baseSystem = value.baseSystem ?? ""
  if (typeof baseSystem !== "string") throw new Error("baseSystem must be a string")
  let systemSections
  if (value.systemSections !== undefined) {
    if (!Array.isArray(value.systemSections)) throw new Error("systemSections must be an array")
    if (!value.systemSections.every(section => typeof section === "string")) {
      throw new Error("systemSections must be an array of strings")
    }
    systemSections = value.systemSections
  }
  const prompt = value.prompt ?? ""
  if (typeof prompt !== "string") throw new Error("prompt must be a string")
  const reason = value.reason ?? "prompt"
  if (!REASONS.has(reason)) throw new Error('reason must be "prompt" or "revive"')
  const images = value.images ?? 0
  if (!Number.isSafeInteger(images) || images < 0) throw new Error("images must be a non-negative integer")
  return { mode: value.mode, model: value.model, baseSystem, systemSections, prompt, reason, images, gate: value.gate }
}

function buildEvent(input) {
  const systemPrompt = input.systemSections ?? input.baseSystem
  const event = {
    type: "before_agent_start",
    reason: input.reason,
    prompt: input.prompt,
    systemPrompt,
  }
  if (input.images > 0) {
    event.images = Array.from({ length: input.images }, () => ({ ...SYNTHETIC_IMAGE }))
  }
  return event
}

function hookReport(input) {
  return {
    reason: input.reason,
    promptBytes: Buffer.byteLength(input.prompt, "utf8"),
    promptSha256: createHash("sha256").update(input.prompt, "utf8").digest("hex"),
    imageCount: input.images,
    systemMode: input.systemSections === undefined ? "string" : "sections",
  }
}

async function shape(runtimePath, input) {
  const workdir = mkdtempSync(join(tmpdir(), "upo-eval-shaping-"))
  // Isolate the runtime from the invoking user's global and project config.
  process.env.HOME = workdir
  process.env.USERPROFILE = workdir
  try {
    if (input.gate) {
      writeFileSync(join(workdir, ".prompt-optimizer.json"), JSON.stringify({
        qualityGate: input.gate,
      }))
    }
    const runtime = await import(pathToFileURL(runtimePath).href)
    const register =
      runtime.registerOptimizer ??
      runtime.default?.registerOptimizer ??
      (typeof runtime.default === "function" ? runtime.default : undefined)
    if (typeof register !== "function") {
      throw new Error("runtime does not export registerOptimizer")
    }

    const handlers = new Map()
    let command
    register(
      {
        on(name, handler) {
          handlers.set(name, handler)
        },
        registerTool() {},
        registerCommand(_name, value) {
          command = value
        },
      },
      { optimized_prompt: { type: "string" } },
    )

    const beforeAgentStart = handlers.get("before_agent_start")
    if (typeof beforeAgentStart !== "function") {
      throw new Error("runtime does not register before_agent_start")
    }
    if (!command || typeof command.handler !== "function") {
      throw new Error("runtime does not register the prompt-optimizer command")
    }

    const ctx = {
      cwd: workdir,
      model: { id: input.model, provider: "eval" },
      hasUI: true,
      sessionManager: { getSessionId: () => "eval-shaping-session" },
      ui: { notify() {}, confirm: async () => true, editor: async () => undefined },
    }
    await command.handler(input.mode.toLowerCase(), ctx)
    const event = buildEvent(input)
    const result = await beforeAgentStart(event, ctx)
    const applied = Array.isArray(input.systemSections)
      ? Array.isArray(result?.systemPrompt)
      : typeof result?.systemPrompt === "string"
    const sections = Array.isArray(input.systemSections)
      ? (applied ? result.systemPrompt : input.systemSections)
      : null
    const systemPrompt = sections !== null
      ? sections.join(SECTION_SEPARATOR)
      : (applied ? result.systemPrompt : input.baseSystem)
    return {
      systemPrompt,
      applied,
      systemPromptSections: sections,
      hook: hookReport(input),
    }
  } finally {
    rmSync(workdir, { recursive: true, force: true })
  }
}

async function main() {
  const runtimePath = parseArguments(process.argv.slice(2))
  const input = validateInput(JSON.parse(await readStandardInput()))
  process.stdout.write(JSON.stringify(await shape(runtimePath, input)))
}

main().catch(error => {
  const message = error instanceof Error ? error.message : String(error)
  process.stderr.write(`OMP shaping failed: ${message}\n`)
  process.exitCode = 1
})