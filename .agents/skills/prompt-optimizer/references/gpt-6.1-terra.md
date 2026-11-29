# GPT-6.1 Terra prompt profile

**Provenance:** official OpenAI GPT-6.1 Terra model and GPT-6 family guidance, checked 2026-11-29.

GPT-6.1 Terra is a fast, efficient GPT-6.1 model for visual reasoning, precise computer use, and clear writing. Keep the brief compact while preserving the outcome, relevant visual or repository context, exact constraints, approval boundaries, requested deliverable, and correctness-critical validation.

- For image, screen, or document tasks, state what must be inspected, compared, extracted, or changed; do not assume that visual context is self-explanatory.
- For authorized implementation or computer-use work, continue through the in-scope task and relevant validation; ask only when a missing decision materially changes the result.
- Keep reasoning effort, tool selection, and image/API controls in the host runtime rather than prompt text.

Official sources:
- https://developers.openai.com/api/docs/models/gpt-6.1-terra
- https://developers.openai.com/api/docs/guides/latest-model
Runtime settings: `harness-openai.md`.
