# Gemini CLI adapter — v5.19

For setup, task examples, modes, updates, and removal, see [Usage](../../USAGE.md)
or [Руководство пользователя](../../USAGE.ru.md). This document covers host-specific integration.

The adapter registers the same observation/preflight script for two native Gemini CLI events:

- `BeforeAgent`: injects the per-turn Prompt Optimizer preflight and implements `scope=first` when `session_id` is available.
- `BeforeModel`: **observation only**. It reads the resolved `llm_request.model`, stores that model ID for the current session, and returns no request override. It never reconstructs or replaces the outgoing multimodal request.

## Model routing

The adapter never assumes that “Gemini CLI” means Gemini 3.8 Flash.

The exact IDs `gemini-4-argon`, `gemini-4-hydrogen`, `gemini-4-carbon` and `gemini-4-neon` select distinct installed profiles and matching preflight guidance. These combine shared Google prompt-design practices with model-aware context recommendations; for untrusted source material, state the intended use and preserve the instruction hierarchy. They do not set thinking, sampling, tools or API parameters. Similar IDs, provider names and other Gemini variants do not select a profile.

Before the first model call it can safely use only an explicit model visible to the hook, in this order:

1. `GEMINI_MODEL`;
2. project `.gemini/settings.json` → `model.name`;
3. user `~/.gemini/settings.json` → `model.name`.

Gemini CLI command-line `--model` has higher precedence but is not exposed to `BeforeAgent`. As soon as `BeforeModel` fires, the exact resolved `llm_request.model` is stored for that session and takes precedence on later user turns.

Only unambiguous installed model IDs select profiles. This includes the shared OpenAI profiles (`gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-sol`, `gpt-6.1-terra`, `gpt-6-cyber`, `gpt-6-sol`, `gpt-6-astra`, `gpt-6-luna`) and Gemini profiles including `gemini-3.5-flash-lite` and Gemini 4 variants; aliases such as `auto`, `pro`, or `flash` are not guessed. Unknown models follow the configured `unsupportedModel=skip|generic` behavior.

The alias table is generated from the canonical registry with `npm run generate:model-registry`.
Global hooks execute the home-installed script; project cwd is used for settings/state only.
Automatic instructions require non-empty per-turn hook context, including for PREVIEW.
The stored model is the last observed request model, not proof of the next request's model;
a model switch can lag by one turn because BeforeAgent runs before BeforeModel.

## PREVIEW

When `behavior=preview`, the injected preflight asks the model to use Gemini CLI's built-in `ask_user` tool. If that tool is unavailable, it must show the exact optimized prompt and wait for explicit confirmation.

Runtime/model parameters remain separate from prompt optimization.
