# GPT-6 Cyber prompt profile

**Provenance:** official OpenAI GPT-6 Cyber model and Daybreak guidance, checked 2026-11-29.

GPT-6 Cyber is an access-controlled model for authorized vulnerability research, reproduction in authorized test environments, and fix verification. State the target, authorized environment, scope, constraints, evidence required, and observable security acceptance criteria. Preserve approval boundaries and do not broaden testing beyond the explicitly authorized target.

- Keep security-sensitive actions bounded to the approved system, code, or fixture; do not infer permission from the model name.
- For remediation, preserve the requested threat model and report verified findings, residual risk, and unverified assumptions.
- Native reasoning, tool access, safety controls, and Daybreak eligibility remain host/provider concerns, not prompt text.

Official sources:
- https://developers.openai.com/api/docs/models/gpt-6-cyber
- https://developers.openai.com/api/docs/guides/daybreak
Runtime settings: `harness-openai.md`.
