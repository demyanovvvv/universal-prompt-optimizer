"""Offline production shaping for the real provider evaluation path.

The real adapter must not send the same raw request in every mode. It therefore
runs the compiled OMP runtime with a mock host context (no model call, no host
settings writes) and applies the mode-specific system guidance that production
would inject. The fixture request itself is passed through unchanged.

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
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MODES = ("OFF", "AUTO", "PREVIEW")
GATES = ("pass", "light", "full", "adaptive")
VALID_GATES = frozenset(GATES)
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


def shape_system_prompt(
    mode: str,
    model: Any,
    *,
    base_system: str = "",
    runtime: Path | str | None = None,
    node: str | None = None,
    timeout: float = 60.0,
    gate: str | None = None,
) -> dict[str, Any]:
    """Return the production-shaped system prompt for one mode and model.

    The result contains ``systemPrompt``, ``applied`` (whether the runtime
    injected optimizer guidance), and ``runtimeSha256`` for report traceability.
    """
    if mode not in MODES:
        raise ShapingError("mode must be OFF, AUTO, or PREVIEW")
    if not isinstance(model, str) or not model.strip():
        raise ShapingError("model must be a non-empty string")
    if not isinstance(base_system, str):
        raise ShapingError("base_system must be a string")
    if timeout <= 0:
        raise ShapingError("timeout must be positive")
    if gate is not None and (not isinstance(gate, str) or gate not in VALID_GATES):
        raise ShapingError(f"gate must be one of {GATES}")

    runtime_path = resolve_runtime(runtime)
    node_path = resolve_node(node)
    payload = {"mode": mode, "model": model, "baseSystem": base_system}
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
    return {
        "systemPrompt": value["systemPrompt"],
        "applied": value["applied"],
        "runtimeSha256": hashlib.sha256(runtime_path.read_bytes()).hexdigest(),
    }


def compare_quality_gates(
    model: str,
    *,
    base_system: str = "",
    runtime: Path | str | None = None,
    node: str | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Compare offline production shaping overhead for selected pinned gates.

    This measures deterministic system-prompt size only. It makes no provider
    call and cannot establish answer quality, latency, or task success.
    """
    reports: dict[str, dict[str, Any]] = {}
    base_size = len(base_system.encode("utf-8")) if isinstance(base_system, str) else 0
    for gate in ("pass", "full"):
        shaped = shape_system_prompt(
            "AUTO",
            model,
            base_system=base_system,
            runtime=runtime,
            node=node,
            timeout=timeout,
            gate=gate,
        )
        if not shaped["applied"]:
            raise ShapingError(f"OMP did not apply {gate.upper()} guidance for model {model!r}")
        text = shaped["systemPrompt"]
        encoded = text.encode("utf-8")
        reports[gate] = {
            "systemPromptChars": len(text),
            "systemPromptBytes": len(encoded),
            "optimizerAddedChars": len(text) - len(base_system),
            "optimizerAddedBytes": len(encoded) - base_size,
            "systemPromptSha256": hashlib.sha256(encoded).hexdigest(),
            "runtimeSha256": shaped["runtimeSha256"],
        }
    return {
        "model": model,
        "gates": reports,
        "fullMinusPassBytes": reports["full"]["systemPromptBytes"] - reports["pass"]["systemPromptBytes"],
        "providerCalls": 0,
        "semanticQualityEvaluated": False,
    }
