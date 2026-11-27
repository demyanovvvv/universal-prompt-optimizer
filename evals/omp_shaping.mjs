#!/usr/bin/env node
// Offline production-shaping bridge for the real provider evaluation.
//
// Reads mode, model, baseSystem, and an optional gate from a JSON object on stdin;
// writes {"systemPrompt": "...", "applied": true|false} on stdout.
//
// The compiled OMP runtime is driven with a mock host context: a fresh
// temporary HOME and cwd (so no user or project configuration can change the
// result), a fixed session ID, a no-op UI, and the mode selected through the
// runtime's own /prompt-optimizer command. No model, provider, or network call
// is made here; the caller sends the shaped request to the model.
//
// The runtime path is supplied explicitly by evals/shaping.py so the same
// compiled artifact that OMP ships is used rather than a Python reimplementation.

import { mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join, resolve } from "node:path"
import { pathToFileURL } from "node:url"

const MODES = new Set(["OFF", "AUTO", "PREVIEW"])
const GATES = new Set(["pass", "light", "full", "adaptive"])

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
  const baseSystem = value.baseSystem ?? ""
  if (typeof baseSystem !== "string") throw new Error("baseSystem must be a string")
  return { mode: value.mode, model: value.model, baseSystem, gate: value.gate }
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
    const result = await beforeAgentStart({ systemPrompt: input.baseSystem }, ctx)
    const applied = Boolean(result && typeof result.systemPrompt === "string")
    return { systemPrompt: applied ? result.systemPrompt : input.baseSystem, applied }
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