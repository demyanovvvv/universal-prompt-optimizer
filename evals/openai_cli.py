#!/usr/bin/env python3
"""Explicit stdin/stdout adapter for a trusted OpenAI-compatible eval run.

The adapter applies the production OMP optimizer shaping offline before making
exactly one chat-completions call per mode: OFF carries no optimizer guidance,
AUTO carries the production AUTO guidance, and PREVIEW carries the production
PREVIEW guidance. The fixture request is passed through unchanged as the user
message; only the system message differs by mode. A missing compiled runtime or
node executable is a hard error, never a silent unshaped fallback.

PREVIEW bounds: this measures the guidance and single-turn completion a native
PREVIEW turn would receive. It does not simulate the interactive
``prompt_optimizer_preview`` approval tool, so the report is not a claim of
native interactive PREVIEW equivalence. The request payload includes an explicit
``transport_bounds`` trace event saying so.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from typing import Any

try:
    from evals.http_provider import openai_compatible_provider
    from evals.shaping import ShapingError, compare_quality_gates, shape_system_prompt
except ModuleNotFoundError:  # supports direct execution by subprocess adapters
    from http_provider import openai_compatible_provider
    from shaping import ShapingError, compare_quality_gates, shape_system_prompt


DEFAULT_ENDPOINT = "https://api.openai.com/v1/chat/completions"
MODES = ("OFF", "AUTO", "PREVIEW")
BASE_SYSTEM_PROMPT = ""
TRANSPORT_BOUNDS = (
    "One-shot HTTP completion with production OMP mode guidance; native "
    "interactive PREVIEW approval and execution are not simulated."
)
SELF_CHECK_MODEL = "gpt-6-sol"
SELF_CHECK_UNSUPPORTED_MODEL = "unknown-eval-model"
SELF_CHECK_REQUEST = "Keep this exact request; do not rewrite it."


def build_chat_messages(system_prompt: str, request: str) -> list[dict[str, str]]:
    """Build chat messages with the original request preserved as the user turn."""
    if not isinstance(system_prompt, str):
        raise ValueError("system_prompt must be a string")
    if not isinstance(request, str) or not request.strip():
        raise ValueError("request must be a non-empty string")
    messages: list[dict[str, str]] = []
    if system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": request})
    return messages


def build_chat_request(payload: dict[str, Any], system_prompt: str) -> dict[str, Any]:
    """Build the endpoint payload without altering the fixture request or model."""
    if not isinstance(payload, dict):
        raise ValueError("provider payload must be an object")
    model = payload.get("model")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("payload.model must be a non-empty string")
    request = payload.get("request")
    if not isinstance(request, str) or not request.strip():
        raise ValueError("payload.request must be a non-empty string")
    return {"model": model, "messages": build_chat_messages(system_prompt, request)}


def prepare_chat_request(
    payload: dict[str, Any],
    *,
    runtime: str | None = None,
    node: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply production shaping and return the endpoint request plus shape metadata."""
    if not isinstance(payload, dict):
        raise ValueError("provider payload must be an object")
    mode = payload.get("mode")
    if mode not in MODES:
        raise ValueError(
            "payload.mode must be OFF, AUTO, or PREVIEW; the real adapter refuses "
            "to send unshaped requests"
        )
    request = payload.get("request")
    if not isinstance(request, str) or not request.strip():
        raise ValueError("payload.request must be a non-empty string")
    shaped = shape_system_prompt(
        mode,
        payload.get("model"),
        base_system=BASE_SYSTEM_PROMPT,
        prompt=request,
        runtime=runtime,
        node=node,
    )
    return build_chat_request(payload, shaped["systemPrompt"]), shaped


def shaping_trace(mode: str, shaped: dict[str, Any]) -> list[dict[str, Any]]:
    """Build bounded, redaction-safe trace events describing request shaping."""
    system_prompt = shaped["systemPrompt"]
    return [
        {
            "event": "request_shape",
            "mode": mode,
            "applied": shaped["applied"],
            "systemPromptSha256": hashlib.sha256(
                system_prompt.encode("utf-8")
            ).hexdigest(),
            "runtimeSha256": shaped["runtimeSha256"],
        },
        {"event": "transport_bounds", "detail": TRANSPORT_BOUNDS},
    ]


def run_self_check(
    *,
    runtime: str | None = None,
    node: str | None = None,
) -> dict[str, Any]:
    """Verify mode shaping offline: no endpoint, credential, or model call."""
    requests: dict[str, dict[str, Any]] = {}
    shaped: dict[str, dict[str, Any]] = {}
    for mode in MODES:
        request, shape = prepare_chat_request(
            {
                "id": "self-check",
                "model": SELF_CHECK_MODEL,
                "request": SELF_CHECK_REQUEST,
                "mode": mode,
            },
            runtime=runtime,
            node=node,
        )
        requests[mode] = request
        shaped[mode] = shape

    unsupported, _ = prepare_chat_request(
        {
            "id": "self-check-unsupported",
            "model": SELF_CHECK_UNSUPPORTED_MODEL,
            "request": SELF_CHECK_REQUEST,
            "mode": "AUTO",
        },
        runtime=runtime,
        node=node,
    )
    systems = {
        mode: next(
            (message["content"] for message in request["messages"] if message["role"] == "system"),
            None,
        )
        for mode, request in requests.items()
    }
    checks = {
        "off_has_no_optimizer_context": systems["OFF"] is None,
        "off_adds_no_system_bytes": shaped["OFF"]["optimizerAddedBytes"] == 0,
        "auto_adds_optimizer_context": systems["AUTO"] is not None
        and shaped["AUTO"]["applied"],
        "preview_adds_optimizer_context": systems["PREVIEW"] is not None
        and shaped["PREVIEW"]["applied"],
        "preview_guidance_differs_from_auto": systems["PREVIEW"] != systems["AUTO"],
        "system_message_is_string": all(
            isinstance(system, str) for system in systems.values() if system is not None
        ),
        "original_request_unchanged": all(
            request["messages"][-1] == {"role": "user", "content": SELF_CHECK_REQUEST}
            for request in requests.values()
        ),
        "model_unchanged": all(
            request["model"] == SELF_CHECK_MODEL for request in requests.values()
        ),
        "unsupported_model_skips_shaping": len(unsupported["messages"]) == 1,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "bounds": TRANSPORT_BOUNDS,
        "runtimeSha256": shaped["AUTO"]["runtimeSha256"],
        "modes": {
            mode: {
                "applied": shaped[mode]["applied"],
                "systemPromptBytes": shaped[mode]["systemPromptBytes"],
                "optimizerAddedBytes": shaped[mode]["optimizerAddedBytes"],
                "systemPromptSha256": hashlib.sha256(
                    (systems[mode] or "").encode("utf-8")
                ).hexdigest(),
            }
            for mode in MODES
        },
    }


def _read_payload() -> dict[str, Any]:
    payload = json.load(sys.stdin.buffer)
    if not isinstance(payload, dict):
        raise ValueError("provider payload must be an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Shape and send an approved OpenAI-compatible provider call"
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--prepare-only",
        action="store_true",
        help="print the shaped request without requiring credentials or calling the endpoint",
    )
    actions.add_argument(
        "--self-check",
        action="store_true",
        help="verify offline production shaping for OFF, AUTO, and PREVIEW",
    )
    actions.add_argument(
        "--compare-quality-gates",
        metavar="MODEL",
        help="compare production PASS/FULL system-prompt sizes without a provider call",
    )
    args = parser.parse_args()

    if args.compare_quality_gates is not None:
        try:
            result = compare_quality_gates(args.compare_quality_gates)
        except (OSError, ValueError, ShapingError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.self_check:
        try:
            result = run_self_check()
        except (OSError, ValueError, ShapingError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["passed"] else 1

    if args.prepare_only:
        try:
            payload = _read_payload()
            request, shaped = prepare_chat_request(payload)
        except (OSError, ValueError, ShapingError, json.JSONDecodeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(
            json.dumps(
                {
                    "mode": payload["mode"],
                    "request": request,
                    "bounds": TRANSPORT_BOUNDS,
                    "shaping": {
                        "applied": shaped["applied"],
                        "runtimeSha256": shaped["runtimeSha256"],
                        "systemPromptBytes": shaped["systemPromptBytes"],
                        "optimizerAddedBytes": shaped["optimizerAddedBytes"],
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    endpoint = os.environ.get("OPENAI_ENDPOINT", DEFAULT_ENDPOINT)
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("OPENAI_API_KEY is required", file=sys.stderr)
        return 2
    try:
        payload = _read_payload()
        request, shaped = prepare_chat_request(payload)
        result = openai_compatible_provider(
            endpoint,
            api_key,
            {"model": request["model"]},
            messages=request["messages"],
        )
        result["trace"] = shaping_trace(payload["mode"], shaped)
        sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
        return 0
    except (
        OSError,
        ValueError,
        RuntimeError,
        ShapingError,
        json.JSONDecodeError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())