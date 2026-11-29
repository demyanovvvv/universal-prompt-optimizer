# Gemini 3.5 Flash-Lite prompt profile

**Provenance:** official Google Gemini 3.5 Flash-Lite model documentation, checked 2026-11-29.

Gemini 3.5 Flash-Lite is a low-latency, cost-effective model for high-throughput subagents, document parsing, simple extraction, and other volume-sensitive agent workflows. Keep prompts compact and explicit: state the objective, relevant inputs, hard constraints, requested output, and only the validation needed for the task.

- For extraction or parsing, define the fields, schema, normalization rules, and handling of missing or ambiguous values.
- For coding or agent work, state the bounded task, available tools or artifacts, acceptance criteria, and stop condition without adding manual reasoning scaffolding.
- Keep thinking, sampling, multimodal input, and tool/API controls in the host runtime.

Runtime/API settings are host-managed.
Official source: https://aistudio.google.com/docs/models/gemini-3.5-flash-lite
