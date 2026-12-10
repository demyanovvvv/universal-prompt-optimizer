"""Offline production shaping for the real provider evaluation path.

The real adapter must not send the same raw request in every mode. It therefore
runs the compiled OMP runtime with a mock host context (no model call, no host
settings writes) and applies the mode-specific system guidance that production
would inject. The fixture request is carried verbatim into the hook's `prompt`
event field, remains the user message, and is never persisted; the offline
bridge also models `reason`, image presence, and the native system-section
array, while the HTTP path keeps one string system message.

Requires Node.js and the compiled runtime from ``tsconfig.test.json``
(``.tmp-tests/opencode/adapters/omp/extensions/prompt-optimizer/runtime.js``).
A missing runtime is a hard error rather than a silent unshaped fallback.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MODES = ("OFF", "AUTO", "PREVIEW")
GATES = ("pass", "light", "full", "adaptive")
VALID_GATES = frozenset(GATES)
# Native OMP appends one system section per directive; the string host form and
# the HTTP system message use the same separator between sections.
SECTION_SEPARATOR = "\n\n"
REASONS = ("prompt", "revive")
BRIDGE = Path(__file__).with_name("omp_shaping.mjs")
DEFAULT_RUNTIME = (
    ROOT / ".tmp-tests/opencode/adapters/omp/extensions/prompt-optimizer/runtime.js"
)
MAX_BRIDGE_OUTPUT_BYTES = 262_144
COMPILE_HINT = (
    "run `npx tsc -p tsconfig.test.json` (or `npm run test:runtime`) "
    "before the real provider evaluation"
)


class ShapingError(RuntimeError):
    """Raised when production shaping cannot be applied."""


def default_runtime_path() -> Path:
    """Return the compiled OMP runtime emitted by tsconfig.test.json."""
    return DEFAULT_RUNTIME


def resolve_runtime(runtime: Path | str | None = None) -> Path:
    configured = runtime or os.environ.get("OMP_OPTIMIZER_RUNTIME") or DEFAULT_RUNTIME
    path = Path(configured).expanduser()
    if not path.is_file():
        raise ShapingError(f"compiled OMP runtime not found: {path}; {COMPILE_HINT}")
    return path.resolve()


def resolve_node(node: str | None = None) -> str:
    candidate = node or os.environ.get("OMP_EVAL_NODE") or "node"
    executable = shutil.which(candidate)
    if executable is None:
        raise ShapingError(
            f"node executable not found ({candidate!r}); the real provider evaluation "
            "requires Node.js and the compiled OMP runtime"
        )
    return executable


def serialize_system_sections(sections: Sequence[str]) -> str:
    """Join native OMP system sections with the production separator."""
    return SECTION_SEPARATOR.join(sections)


def shape_system_prompt(
    mode: str,
    model: Any,
    *,
    base_system: str = "",
    system_sections: Sequence[str] | None = None,
    prompt: str = "",
    reason: str = "prompt",
    images: int = 0,
    runtime: Path | str | None = None,
    node: str | None = None,
    timeout: float = 60.0,
    gate: str | None = None,
) -> dict[str, Any]:
    """Return the production-shaped system prompt for one mode and model.

    The result contains the string system message used on the HTTP path
    (``systemPrompt``), the native section list when the fixture supplied one
    (``systemPromptSections``), the measured UTF-8 sizes against the same
    baseline system prompt, and the bounded hook report proving which event
    fields the runtime received. The fixture ``prompt`` is passed through
    verbatim as the host event text; only its length and hash are reported.
    """
    if mode not in MODES:
        raise ShapingError("mode must be OFF, AUTO, or PREVIEW")
    if not isinstance(model, str) or not model.strip():
        raise ShapingError("model must be a non-empty string")
    if not isinstance(base_system, str):
        raise ShapingError("base_system must be a string")
    if system_sections is not None:
        if base_system:
            raise ShapingError("base_system and system_sections are mutually exclusive")
        if isinstance(system_sections, (str, bytes)) or not isinstance(system_sections, Sequence):
            raise ShapingError("system_sections must be a sequence of strings")
    if not isinstance(prompt, str):
        raise ShapingError("prompt must be a string")
    if reason not in REASONS:
        raise ShapingError("reason must be prompt or revive")
    if not isinstance(images, int) or isinstance(images, bool) or images < 0:
        raise ShapingError("images must be a non-negative integer")
    if timeout <= 0:
        raise ShapingError("timeout must be positive")
    if gate is not None and (not isinstance(gate, str) or gate not in VALID_GATES):
        raise ShapingError(f"gate must be one of {GATES}")

    sections: list[str] | None = None
    if system_sections is not None:
        sections = list(system_sections)
        if not all(isinstance(section, str) for section in sections):
            raise ShapingError("system_sections must be a sequence of strings")

    runtime_path = resolve_runtime(runtime)
    node_path = resolve_node(node)
    payload: dict[str, Any] = {
        "mode": mode,
        "model": model,
        "prompt": prompt,
        "reason": reason,
        "images": images,
    }
    if sections is not None:
        payload["systemSections"] = sections
    else:
        payload["baseSystem"] = base_system
    if gate is not None:
        payload["gate"] = gate
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        completed = subprocess.run(
            [node_path, str(BRIDGE), "--runtime", str(runtime_path)],
            input=encoded,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ShapingError(f"OMP shaping timed out after {timeout:g}s") from exc
    if completed.returncode:
        detail = completed.stderr[:8192].decode("utf-8", errors="replace").strip() or "no stderr"
        raise ShapingError(f"OMP shaping exited with {completed.returncode}: {detail}")
    if len(completed.stdout) > MAX_BRIDGE_OUTPUT_BYTES:
        raise ShapingError(
            f"OMP shaping output exceeds {MAX_BRIDGE_OUTPUT_BYTES} bytes"
        )
    try:
        value = json.loads(completed.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ShapingError("OMP shaping returned invalid JSON") from exc
    if (
        not isinstance(value, dict)
        or not isinstance(value.get("systemPrompt"), str)
        or not isinstance(value.get("applied"), bool)
    ):
        raise ShapingError("OMP shaping returned an invalid result")

    prompt_encoded = prompt.encode("utf-8")
    hook = _validated_hook(value.get("hook"), prompt_encoded, reason, images)
    expected_mode = "sections" if sections is not None else "string"
    if hook["systemMode"] != expected_mode:
        raise ShapingError("OMP shaping reported an unexpected system prompt mode")

    if sections is None:
        if value.get("systemPromptSections") is not None:
            raise ShapingError("OMP shaping returned unexpected system sections")
        text = value["systemPrompt"]
    else:
        returned = value.get("systemPromptSections")
        if not isinstance(returned, list) or not all(
            isinstance(section, str) for section in returned
        ):
            raise ShapingError("OMP shaping returned invalid system sections")
        text = serialize_system_sections(returned)
        if value["systemPrompt"] != text:
            raise ShapingError("OMP shaping returned an inconsistent system prompt")

    baseline_text = (
        serialize_system_sections(sections) if sections is not None else base_system
    )
    text_bytes = len(text.encode("utf-8"))
    baseline_bytes = len(baseline_text.encode("utf-8"))
    return {
        "systemPrompt": text,
        "systemPromptSections": value.get("systemPromptSections"),
        "applied": value["applied"],
        "runtimeSha256": hashlib.sha256(runtime_path.read_bytes()).hexdigest(),
        "systemPromptBytes": text_bytes,
        "baselineBytes": baseline_bytes,
        "optimizerAddedChars": len(text) - len(baseline_text),
        "optimizerAddedBytes": text_bytes - baseline_bytes,
        "hook": hook,
    }


def _validated_hook(
    hook: Any,
    prompt_encoded: bytes,
    reason: str,
    images: int,
) -> dict[str, Any]:
    """Return the bounded hook report after checking the fixture event fields."""
    if not isinstance(hook, dict):
        raise ShapingError("OMP shaping returned no hook event report")
    expected_prompt_sha256 = hashlib.sha256(prompt_encoded).hexdigest()
    if hook.get("reason") != reason:
        raise ShapingError("OMP shaping received an unexpected hook reason")
    if hook.get("promptBytes") != len(prompt_encoded):
        raise ShapingError("OMP shaping received altered hook prompt bytes")
    if hook.get("promptSha256") != expected_prompt_sha256:
        raise ShapingError("OMP shaping received an altered hook prompt")
    if hook.get("imageCount") != images:
        raise ShapingError("OMP shaping received an unexpected image count")
    return {
        "reason": hook["reason"],
        "promptBytes": hook["promptBytes"],
        "promptSha256": hook["promptSha256"],
        "imageCount": hook["imageCount"],
        "systemMode": hook["systemMode"],
    }


def compare_quality_gates(
    model: str,
    *,
    base_system: str = "",
    system_sections: Sequence[str] | None = None,
    runtime: Path | str | None = None,
    node: str | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Compare offline production shaping overhead for OFF and pinned gates.

    This measures deterministic system-prompt size only. It makes no provider
    call and cannot establish answer quality, latency, or task success. OFF
    must add zero bytes; PASS, LIGHT, and FULL must be applied by the runtime.
    """
    if not isinstance(model, str) or not model.strip():
        raise ShapingError("model must be a non-empty string")
    if not isinstance(base_system, str):
        raise ShapingError("base_system must be a string")
    if system_sections is not None and base_system:
        raise ShapingError("base_system and system_sections are mutually exclusive")

    reports: dict[str, dict[str, Any]] = {}
    for gate in ("off", "pass", "light", "full"):
        shaped = shape_system_prompt(
            "OFF" if gate == "off" else "AUTO",
            model,
            base_system=base_system,
            system_sections=system_sections,
            runtime=runtime,
            node=node,
            timeout=timeout,
            gate=None if gate == "off" else gate,
        )
        if gate == "off":
            if shaped["applied"] or shaped["optimizerAddedBytes"] != 0:
                raise ShapingError(
                    f"OMP OFF added {shaped['optimizerAddedBytes']} bytes for model {model!r}"
                )
        elif not shaped["applied"]:
            raise ShapingError(f"OMP did not apply {gate.upper()} guidance for model {model!r}")
        text = shaped["systemPrompt"]
        reports[gate] = {
            "applied": shaped["applied"],
            "systemPromptChars": len(text),
            "systemPromptBytes": shaped["systemPromptBytes"],
            "optimizerAddedChars": shaped["optimizerAddedChars"],
            "optimizerAddedBytes": shaped["optimizerAddedBytes"],
            "systemPromptSha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "runtimeSha256": shaped["runtimeSha256"],
        }
    return {
        "model": model,
        "gates": reports,
        "fullMinusPassBytes": reports["full"]["systemPromptBytes"] - reports["pass"]["systemPromptBytes"],
        "providerCalls": 0,
        "semanticQualityEvaluated": False,
    }
