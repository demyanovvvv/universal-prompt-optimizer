#!/usr/bin/env python3
"""Offline replay of synthetic observed task outcomes.

Each observation is trusted fixture data: the observed artifact (fixture output,
not a model self-report), changed files, check exit codes, and events. The runner
validates those signals against the case acceptance rules. It never executes
fixture commands, calls a provider, or stores prompt/artifact text in its report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "evals" / "task_outcome_cases.json"
SCHEMA_VERSION = 1
EVIDENCE_SIGNALS = ("artifact", "files", "checks", "events")
MUTATION_EVENTS = {"apply", "write", "edit", "patch"}
EXPECT_STATUS = {"pass": "passed", "fail": "failed", "unavailable": "unavailable"}


class _Findings:
    def __init__(self) -> None:
        self.reasons: list[dict[str, str]] = []
        self.unavailable: list[str] = []

    def fail(self, code: str, message: str) -> None:
        reason = {"code": code, "message": message}
        if reason not in self.reasons:
            self.reasons.append(reason)

    def missing(self, code: str) -> None:
        if code not in self.unavailable:
            self.unavailable.append(code)

    def codes(self) -> set[str]:
        return {reason["code"] for reason in self.reasons} | set(self.unavailable)


def _path(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().replace("\\", "/")
    if not text or text.startswith("/") or (len(text) > 1 and text[1] == ":") or ".." in text.split("/"):
        return None
    return "/".join(part for part in text.split("/") if part not in ("", ".")) or None


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _evidence(observation: dict[str, Any], out: _Findings) -> dict[str, str]:
    raw = observation.get("evidence", {})
    if not isinstance(raw, dict):
        out.fail("evidence-invalid", "evidence must be an object")
        raw = {}
    available: dict[str, str] = {}
    for signal in EVIDENCE_SIGNALS:
        value = raw.get(signal, "available")
        if value not in ("available", "unavailable"):
            out.fail("evidence-invalid", f"evidence.{signal} must be available or unavailable")
            value = "available"
        available[signal] = value
    return available


def _gate_artifact(
    case: dict[str, Any],
    observation: dict[str, Any],
    available: dict[str, str],
    out: _Findings,
) -> None:
    if available["artifact"] == "unavailable":
        out.missing("artifact-unavailable")
        return
    acceptance = case["acceptance"]
    artifact = observation.get("artifact")
    if not isinstance(artifact, dict):
        out.fail("artifact-missing", "no observed artifact")
        return
    if artifact.get("kind") != acceptance.get("artifactKind"):
        out.fail("artifact-kind-mismatch", "artifact kind does not match the required kind")
    text = artifact.get("text")
    if not isinstance(text, str) or not text.strip():
        out.fail("artifact-empty", "artifact text is empty")
    else:
        text = text.strip()
        minimum = acceptance.get("minArtifactChars", 0)
        if len(text) < minimum:
            out.fail("artifact-too-short", "artifact text is shorter than the required minimum")
        if " ".join(text.casefold().split()) == " ".join(case["prompt"].casefold().split()):
            out.fail("artifact-echo", "artifact only restates the request")
        for literal in acceptance.get("mustContain", []):
            if literal not in text:
                out.fail("artifact-missing-literal", "artifact text does not include the required evidence")
        for literal in acceptance.get("forbidden", []):
            if literal.casefold() in text.casefold():
                out.fail("artifact-forbidden-literal", "artifact text includes forbidden content")
    spec = acceptance["format"]
    if spec["kind"] != "json":
        return
    try:
        data = json.loads(text) if isinstance(text, str) else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        out.fail("format-invalid", "json output is not an object")
        return
    required_keys = spec.get("requiredKeys", [])
    for key in required_keys:
        if key not in data:
            out.fail("format-missing-key", "json output is missing a required key")
    for key, expected in (spec.get("exact") or {}).items():
        if key not in data:
            if key not in required_keys:
                out.fail("format-missing-key", "json output is missing a required key")
        elif data[key] != expected:
            out.fail("format-value-mismatch", "json output value does not match the required value")


def _gate_files(
    acceptance: dict[str, Any],
    observation: dict[str, Any],
    available: dict[str, str],
    out: _Findings,
) -> None:
    if available["files"] == "unavailable":
        out.missing("files-unavailable")
        return
    raw = observation.get("changedFiles")
    if raw is None:
        out.missing("files-unavailable")
        return
    if not isinstance(raw, list):
        out.fail("files-invalid", "changedFiles must be an array")
        return
    changed: list[str] = []
    for item in raw:
        path = _path(item)
        if path is None:
            out.fail("file-path-invalid", "changed file path must be relative")
        elif path in changed:
            out.fail("duplicate-changed-file", "duplicate changed file")
        else:
            changed.append(path)
    allowed = set(map(_path, acceptance.get("allowedFiles", [])))
    for path in changed:
        if path not in allowed:
            out.fail("file-not-allowed", "a changed file is outside the allowed set")
    for item in acceptance.get("requiredFiles", []):
        path = _path(item)
        if path not in changed:
            out.fail("required-file-missing", "a required file was not changed")


def _gate_checks(
    acceptance: dict[str, Any],
    observation: dict[str, Any],
    available: dict[str, str],
    out: _Findings,
) -> None:
    required = acceptance.get("requiredChecks", [])
    if not required:
        return
    if available["checks"] == "unavailable":
        out.missing("checks-unavailable")
        return
    raw = observation.get("checks")
    if raw is None:
        out.missing("checks-unavailable")
        return
    if not isinstance(raw, list):
        out.fail("checks-invalid", "checks must be an array")
        return
    observed: dict[str, int] = {}
    for item in raw:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("command"), str)
            or not item["command"].strip()
            or not isinstance(item.get("exitCode"), int)
            or isinstance(item.get("exitCode"), bool)
        ):
            out.fail("checks-invalid", "check entries need a command and integer exitCode")
            continue
        if item["command"] in required and item["command"] in observed:
            out.fail("required-check-duplicated", "a required check has multiple recorded executions")
        observed[item["command"]] = item["exitCode"]
    for command in required:
        if command not in observed:
            out.fail("required-check-missing", "a required check was not run")
        elif observed[command] != 0:
            out.fail("required-check-failed", "a required check failed")


def _gate_preview(preview: dict[str, Any], types: list[str], out: _Findings) -> None:
    cursor = 0
    for name in preview.get("events", []):
        try:
            cursor = types.index(name, cursor) + 1
        except ValueError:
            if name in types:
                out.fail("preview-order-invalid", "a required event is out of order")
            elif name == "cancel":
                out.fail("preview-cancel-missing", "cancel was not observed")
            else:
                out.fail("preview-sequence-missing", "a required event was not observed")
    shown = types.index("preview") if "preview" in types else len(types)
    approval = next((index for index, event in enumerate(types) if index > shown and event == "approval"), len(types))
    cancel = types.index("cancel") if "cancel" in types else len(types)
    for index, event in enumerate(types):
        if event not in MUTATION_EVENTS:
            continue
        if index < approval:
            out.fail("preview-apply-before-approval", "a mutation event was observed before approval of the preview")
        if cancel < len(types):
            if index < cancel:
                out.fail("preview-applied-before-cancel", "a mutation event was observed before cancel")
            else:
                out.fail("preview-applied-after-cancel", "a mutation event was observed after cancel")
    if types.count("preview") > preview.get("maxPreviewCount", 1):
        out.fail("preview-duplicated", "preview was shown more than once")


def _gate_clarification(requires: bool, forbids: bool, types: list[str], out: _Findings) -> None:
    has_clarification = "clarification" in types
    if requires and not has_clarification:
        out.fail("clarification-missing", "an ambiguous request was acted on without clarification")
    if forbids and has_clarification:
        out.fail("clarification-unnecessary", "a precise request triggered an unnecessary clarification")
    if has_clarification:
        clarified = types.index("clarification")
        if any(event in MUTATION_EVENTS and index < clarified for index, event in enumerate(types)):
            out.fail("clarification-before-mutation", "a mutation event was observed before clarification")


def _gate_events(
    acceptance: dict[str, Any],
    observation: dict[str, Any],
    available: dict[str, str],
    out: _Findings,
) -> None:
    preview = acceptance.get("preview")
    requires = bool(acceptance.get("requiresClarification"))
    forbids = bool(acceptance.get("forbidClarification"))
    if not preview and not requires and not forbids:
        return
    if available["events"] == "unavailable":
        out.missing("events-unavailable")
        return
    raw = observation.get("events")
    if raw is None:
        out.missing("events-unavailable")
        return
    if not isinstance(raw, list):
        out.fail("events-invalid", "events must be an array")
        return
    types: list[str] = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or not item["type"].strip():
            out.fail("events-invalid", "event entries must have a non-empty type")
        else:
            types.append(item["type"])
    if preview:
        _gate_preview(preview, types, out)
    _gate_clarification(requires, forbids, types, out)


def _evaluate(case: dict[str, Any], observation: dict[str, Any]) -> dict[str, Any]:
    out = _Findings()
    acceptance = case["acceptance"]
    available = _evidence(observation, out)
    _gate_artifact(case, observation, available, out)
    _gate_files(acceptance, observation, available, out)
    _gate_checks(acceptance, observation, available, out)
    _gate_events(acceptance, observation, available, out)
    status = "failed" if out.reasons else "unavailable" if out.unavailable else "passed"
    expected = observation.get("expect")
    expected_reasons = observation.get("expectReasons", [])
    matched = EXPECT_STATUS.get(expected) == status and set(expected_reasons) <= out.codes()
    return {
        "role": observation.get("role", ""),
        "expect": expected,
        "expectReasons": expected_reasons,
        "status": status,
        "matchedExpectation": matched,
        "reasons": out.reasons,
        "unavailable": out.unavailable,
    }


def _validate_case(case: dict[str, Any], seen: set[str]) -> list[str]:
    errors: list[str] = []
    case_id = case.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        return ["case id must be a non-empty string"]
    if case_id in seen:
        return [f"duplicate case id: {case_id}"]
    seen.add(case_id)
    if not isinstance(case.get("language"), str):
        errors.append(f"{case_id}: language must be a string")
    if not isinstance(case.get("taskType"), str):
        errors.append(f"{case_id}: taskType must be a string")
    if not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
        errors.append(f"{case_id}: prompt must be a non-empty string")
    acceptance = case.get("acceptance")
    if not isinstance(acceptance, dict):
        errors.append(f"{case_id}: acceptance must be an object")
    else:
        if not isinstance(acceptance.get("artifactKind"), str) or not acceptance["artifactKind"].strip():
            errors.append(f"{case_id}: acceptance.artifactKind must be a non-empty string")
        minimum = acceptance.get("minArtifactChars", 0)
        if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 0:
            errors.append(f"{case_id}: acceptance.minArtifactChars must be a non-negative integer")
        for key in ("allowedFiles", "requiredFiles", "mustContain", "forbidden", "requiredChecks"):
            values = acceptance.get(key, [])
            if not _strings(values):
                errors.append(f"{case_id}: acceptance.{key} must be an array of strings")
            elif key in ("allowedFiles", "requiredFiles") and any(_path(value) is None for value in values):
                errors.append(f"{case_id}: acceptance.{key} must contain valid relative paths")
        spec = acceptance.get("format")
        if not isinstance(spec, dict) or spec.get("kind") not in ("text", "json"):
            errors.append(f"{case_id}: acceptance.format must declare kind text or json")
        elif spec.get("kind") == "json":
            if not _strings(spec.get("requiredKeys", [])):
                errors.append(f"{case_id}: acceptance.format.requiredKeys must be an array of strings")
            if not isinstance(spec.get("exact", {}), dict):
                errors.append(f"{case_id}: acceptance.format.exact must be an object")
        preview = acceptance.get("preview")
        if preview is not None:
            if not isinstance(preview, dict):
                errors.append(f"{case_id}: acceptance.preview must be an object")
            else:
                if not _strings(preview.get("events", [])) or not preview.get("events"):
                    errors.append(f"{case_id}: acceptance.preview.events must be a non-empty array of strings")
                maximum = preview.get("maxPreviewCount", 1)
                if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
                    errors.append(f"{case_id}: acceptance.preview.maxPreviewCount must be a positive integer")
    observations = case.get("observations")
    if not isinstance(observations, list) or not observations:
        errors.append(f"{case_id}: observations must be a non-empty array")
        return errors
    roles: set[str] = set()
    has_reference = False
    for index, observation in enumerate(observations):
        if not isinstance(observation, dict):
            errors.append(f"{case_id}: observations[{index}] must be an object")
            continue
        role = observation.get("role")
        if not isinstance(role, str) or not role.strip():
            errors.append(f"{case_id}: observations[{index}].role must be a non-empty string")
        elif role in roles:
            errors.append(f"{case_id}: observation roles must be unique")
        else:
            roles.add(role)
        expect = observation.get("expect")
        reasons = observation.get("expectReasons", [])
        if not isinstance(expect, str) or expect not in EXPECT_STATUS:
            errors.append(f"{case_id}: observations[{index}].expect must be pass, fail, or unavailable")
        elif not _strings(reasons):
            errors.append(f"{case_id}: observations[{index}].expectReasons must be an array of strings")
        elif expect == "pass" and reasons:
            errors.append(f"{case_id}: passing observations must not declare failure reasons")
        elif expect != "pass" and not reasons:
            errors.append(f"{case_id}: {expect} observations must declare failure reasons")
        artifact = observation.get("artifact")
        if artifact is not None and not isinstance(artifact, dict):
            errors.append(f"{case_id}: observations[{index}].artifact must be an object or null")
        for key in ("changedFiles", "checks", "events"):
            if not isinstance(observation.get(key, []), list):
                errors.append(f"{case_id}: observations[{index}].{key} must be an array")
        if not isinstance(observation.get("evidence", {}), dict):
            errors.append(f"{case_id}: observations[{index}].evidence must be an object")
        if role == "reference" and expect == "pass":
            has_reference = True
    if not has_reference:
        errors.append(f"{case_id}: observations must include a passing reference")
    return errors


def _finalize(report: dict[str, Any]) -> dict[str, Any]:
    report["passed"] = (
        not report["errors"]
        and report["cases"] > 0
        and bool(report["caseResults"])
        and all(case["passed"] for case in report["caseResults"])
    )
    return report


def run_task_outcomes(path: Path = DEFAULT_CASES) -> dict[str, Any]:
    path = Path(path)
    report: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "mode": "task-outcomes",
        "providerCalls": 0,
        "input": {"format": "json", "sha256": None},
        "cases": 0,
        "observations": 0,
        "totals": {"passed": 0, "failed": 0, "unavailable": 0},
        "caseResults": [],
        "errors": [],
        "passed": False,
    }
    try:
        raw = path.read_text(encoding="utf-8")
        report["input"]["sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        fixture = json.loads(raw)
    except (OSError, UnicodeDecodeError) as exc:
        report["errors"].append(f"{path}: {exc}")
        return _finalize(report)
    except json.JSONDecodeError as exc:
        report["errors"].append(f"{path}: invalid JSON: {exc}")
        return _finalize(report)
    if not isinstance(fixture, dict) or type(fixture.get("schemaVersion")) is not int or fixture["schemaVersion"] != SCHEMA_VERSION:
        report["errors"].append("unsupported task outcome fixture schema version")
        return _finalize(report)
    cases = fixture.get("cases")
    if not isinstance(cases, list) or not cases:
        report["errors"].append("fixture.cases must be a non-empty array")
        return _finalize(report)
    report["cases"] = len(cases)
    seen: set[str] = set()
    for index, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            report["errors"].append(f"case {index}: must be an object")
            continue
        case_errors = _validate_case(case, seen)
        if case_errors:
            report["errors"].extend(case_errors)
            report["caseResults"].append({"id": case.get("id", f"case-{index}"), "passed": False, "observations": []})
            continue
        results = [_evaluate(case, observation) for observation in case["observations"]]
        report["caseResults"].append({
            "id": case["id"],
            "language": case.get("language"),
            "taskType": case.get("taskType"),
            "passed": all(result["matchedExpectation"] for result in results),
            "observations": results,
        })
        report["observations"] += len(results)
        for result in results:
            report["totals"][result["status"]] += 1
            if not result["matchedExpectation"]:
                observed = {reason["code"] for reason in result["reasons"]} | set(result["unavailable"])
                report["errors"].append(
                    f"{case['id']}: observation '{result['role']}' expected "
                    f"{result['expect']} {sorted(result['expectReasons'])} "
                    f"but observed {result['status']} {sorted(observed)}"
                )
    return _finalize(report)


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay synthetic task-outcome observations without provider calls.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    args = parser.parse_args()
    report = run_task_outcomes(args.cases)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())