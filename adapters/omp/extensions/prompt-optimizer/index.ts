import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent"
import { registerOptimizer, type ManualOptimizer, type RuntimeContext } from "./runtime"

type ManualCommandContext = RuntimeContext & {
  isIdle(): boolean
  hasPendingMessages(): boolean
  runEphemeralTurn?(options: { promptText: string; dedupeReply: false }): Promise<{ replyText: string }>
}

const EXPERIMENT_FLAG = "prompt-optimizer-experiment"
const READ_ONLY_PATH = String.raw`[\w-]+(?:[./][\w-]+)*\.[\w-]+`
const READ_ONLY_EXPLANATION = new RegExp(
  `^(?:Explain what \`${READ_ONLY_PATH}\` does\\. Read only\\.|Объясни, что делает \`${READ_ONLY_PATH}\`\\. Только чтение\\.)(?![\\s\\S])`,
  "u",
)

export default function (pi: ExtensionAPI) {
  const z = pi.zod
  pi.registerFlag?.(EXPERIMENT_FLAG, {
    description: "Prompt Optimizer experiment: auto-pass, brief-light, brief-full, or shared-guidance",
    type: "string",
  })
  const optimizer: ManualOptimizer = registerOptimizer(
    pi,
    z.object({ optimized_prompt: z.string().describe("The exact optimized prompt to execute after approval") }),
    event => {
      const flag = pi.getFlag?.(EXPERIMENT_FLAG)
      if (flag === "brief-light" || flag === "brief-full" || flag === "shared-guidance") return flag
      if (flag === "auto-pass" && event.reason === "prompt"
        && (event.images === undefined || (Array.isArray(event.images) && event.images.length === 0))
        && typeof event.prompt === "string" && READ_ONLY_EXPLANATION.test(event.prompt)) return flag
    },
  )

  pi.registerCommand("prompt", {
    description: "Optimize and execute a task",
    async handler(args: string, ctx: ManualCommandContext) {
      if (!args.trim()) return ctx.ui.notify("Usage: /prompt <task>", "warning")
      if (!ctx.isIdle() || ctx.hasPendingMessages()) return ctx.ui.notify("Run /prompt when the session is idle and has no queued messages.", "warning")
      if (!optimizer.manualGuidance(ctx)) return ctx.ui.notify("Prompt Optimizer: check the configuration and active model before running /prompt.", "warning")
      optimizer.markManualPrompt(ctx)
      try {
        await pi.sendUserMessage(args)
      } catch (error) {
        optimizer.cancelManualPrompt(ctx)
        throw error
      }
    },
  })

  pi.registerCommand("prompt-only", {
    description: "Return an optimized prompt without executing the task",
    async handler(args: string, ctx: ManualCommandContext) {
      if (!args.trim()) return ctx.ui.notify("Usage: /prompt-only <task>", "warning")
      const guidance = optimizer.manualGuidance(ctx)
      if (!guidance) return ctx.ui.notify("Prompt Optimizer: check the configuration and active model before running /prompt-only.", "warning")
      if (!ctx.runEphemeralTurn) return ctx.ui.notify("/prompt-only requires OMP support for ephemeral turns.", "warning")
      const { replyText } = await ctx.runEphemeralTurn({
        promptText: `${guidance}\n\nRewrite the task below as a reusable prompt. Return only the prompt, without commentary or a surrounding code fence. Do not perform the task or call tools.\n\nTask:\n${args}`,
        dedupeReply: false,
      })
      if (!replyText.trim()) return ctx.ui.notify("Prompt Optimizer: the model returned no prompt.", "warning")
      pi.sendMessage({ customType: "prompt-optimizer-result", content: replyText, display: true, excludeFromContext: true }, { triggerTurn: false })
    },
  })
}
