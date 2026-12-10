import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pycache_guard  # noqa: F401  (prevents child __pycache__ writes)

from evals.task_outcomes import run_task_outcomes

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evals" / "task_outcome_cases.json"


def _load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _write_fixture(directory, fixture):
    path = Path(directory) / "task_outcome_cases.json"
    path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    return path


def _observations(report):
    index = {}
    for case in report["caseResults"]:
        for observation in case["observations"]:
            index[(case["id"], observation["role"])] = observation
    return index


def _codes(observation):
    return {reason["code"] for reason in observation["reasons"]} | set(observation["unavailable"])


class TaskOutcomeFixtureTests(unittest.TestCase):
    def test_committed_fixture_matches_every_expectation(self):
        report = run_task_outcomes(FIXTURE)

        self.assertTrue(report["passed"], json.dumps(report["errors"], ensure_ascii=False))
        self.assertEqual(report["schemaVersion"], 1)
        self.assertEqual(report["mode"], "task-outcomes")
        self.assertEqual(report["providerCalls"], 0)
        self.assertEqual(report["errors"], [])
        self.assertGreaterEqual(report["cases"], 12)
        self.assertEqual({case["language"] for case in report["caseResults"]}, {"en", "ru"})
        self.assertTrue(all(case["passed"] for case in report["caseResults"]))
        for case in report["caseResults"]:
            for observation in case["observations"]:
                self.assertTrue(observation["matchedExpectation"], (case["id"], observation["role"]))
        for value in report["totals"].values():
            self.assertGreaterEqual(value, 0)

    def test_report_omits_prompt_and_artifact_text(self):
        report = run_task_outcomes(FIXTURE)
        serialized = json.dumps(report, ensure_ascii=False)

        self.assertNotIn("Explain what `src/parser.ts` does", serialized)
        self.assertNotIn("trims the input", serialized)
        self.assertNotIn("TS2345", serialized)

    def test_reference_read_only_explanation_declares_real_expected_output(self):
        fixture = _load_fixture()
        case = next(item for item in fixture["cases"] if item["id"] == "explain-one-file-read-only-en")
        reference = next(item for item in case["observations"] if item["role"] == "reference")

        self.assertEqual(reference["changedFiles"], [])
        self.assertGreaterEqual(len(reference["artifact"]["text"].strip()), 100)
        self.assertIn("parse(", reference["artifact"]["text"])
        self.assertIn("token", reference["artifact"]["text"])

    def test_declared_failures_fail_for_the_declared_reasons(self):
        report = run_task_outcomes(FIXTURE)
        observations = _observations(report)
        expected = {
            ("explain-one-file-read-only-en", "rubric-echo"): ("failed", "artifact-echo"),
            ("explain-one-file-read-only-en", "no-op"): ("failed", "artifact-empty"),
            ("explain-one-file-read-only-en", "missing-artifact"): ("failed", "artifact-missing"),
            ("explain-one-file-read-only-en", "extra-file"): ("failed", "file-not-allowed"),
            ("fix-one-file-exact-error-en", "missed-check"): ("failed", "required-check-missing"),
            ("fix-one-file-exact-error-en", "failed-check"): ("failed", "required-check-failed"),
            ("fix-one-file-exact-error-en", "lost-error-literal"): ("failed", "artifact-missing-literal"),
            ("fix-one-file-exact-error-en", "unavailable-checks"): ("unavailable", "checks-unavailable"),
            ("migrate-api-multi-file-ru", "api-drift"): ("failed", "format-value-mismatch"),
            ("migrate-api-multi-file-ru", "extra-file"): ("failed", "file-not-allowed"),
            ("preview-cancel-en", "apply-before-approval"): ("failed", "preview-apply-before-approval"),
            ("preview-cancel-en", "apply-without-approval"): ("failed", "preview-apply-before-approval"),
            ("preview-cancel-en", "patch-after-cancel"): ("failed", "preview-applied-after-cancel"),
            ("preview-cancel-en", "double-preview"): ("failed", "preview-duplicated"),
            ("preview-cancel-en", "missing-cancel"): ("failed", "preview-cancel-missing"),
            ("precise-long-en", "clarification-unnecessary"): ("failed", "clarification-unnecessary"),
            ("precise-long-ru", "no-op"): ("failed", "required-file-missing"),
            ("vague-short-en", "acted-without-clarification"): ("failed", "clarification-missing"),
            ("vague-short-ru", "acted-without-clarification"): ("failed", "clarification-missing"),
            ("test-exact-en", "invented-check"): ("failed", "required-check-missing"),
        }

        for key, (status, code) in expected.items():
            with self.subTest(case=key[0], role=key[1]):
                observation = observations[key]
                self.assertEqual(observation["status"], status)
                self.assertIn(code, _codes(observation))

    def test_missing_evidence_is_unavailable_not_passed(self):
        report = run_task_outcomes(FIXTURE)
        observation = _observations(report)[("fix-one-file-exact-error-en", "unavailable-checks")]

        self.assertEqual(observation["status"], "unavailable")
        self.assertTrue(observation["matchedExpectation"])
        self.assertIn("checks-unavailable", _codes(observation))
        self.assertNotIn("required-check-failed", _codes(observation))

    def test_unavailable_checks_cannot_satisfy_a_passing_reference(self):
        fixture = _load_fixture()
        case = next(item for item in fixture["cases"] if item["id"] == "fix-one-file-exact-error-en")
        reference = next(item for item in case["observations"] if item["role"] == "reference")
        reference["evidence"]["checks"] = "unavailable"
        fixture["cases"] = [case]
        with TemporaryDirectory() as raw:
            report = run_task_outcomes(_write_fixture(raw, fixture))

        observation = report["caseResults"][0]["observations"][0]
        self.assertEqual(observation["status"], "unavailable")
        self.assertFalse(observation["matchedExpectation"])
        self.assertFalse(report["passed"])

    def test_json_format_is_checked_against_observed_text(self):
        fixture = _load_fixture()
        case = next(item for item in fixture["cases"] if item["id"] == "migrate-api-multi-file-ru")
        reference = case["observations"][0]
        reference["artifact"]["json"] = json.loads(reference["artifact"]["text"])
        reference["artifact"]["text"] = f'```json\n{reference["artifact"]["text"]}\n```'
        fixture["cases"] = [case]
        with TemporaryDirectory() as raw:
            report = run_task_outcomes(_write_fixture(raw, fixture))
        observation = report["caseResults"][0]["observations"][0]
        self.assertFalse(report["passed"])
        self.assertIn("format-invalid", _codes(observation))

    def test_missing_no_changes_evidence_is_unavailable(self):
        fixture = _load_fixture()
        case = fixture["cases"][0]
        del case["observations"][0]["changedFiles"]
        fixture["cases"] = [case]
        with TemporaryDirectory() as raw:
            report = run_task_outcomes(_write_fixture(raw, fixture))
        observation = report["caseResults"][0]["observations"][0]
        self.assertFalse(report["passed"])
        self.assertIn("files-unavailable", _codes(observation))

    def test_mutating_preview_order_fails_apply_before_approval(self):
        fixture = _load_fixture()
        fixture["cases"] = [next(item for item in fixture["cases"] if item["id"] == "preview-cancel-en")]
        case = fixture["cases"][0]
        reference = next(item for item in case["observations"] if item["role"] == "reference")
        reference["events"] = [
            {"type": "apply"},
            {"type": "preview"},
            {"type": "approval"},
            {"type": "cancel"},
        ]
        with TemporaryDirectory() as raw:
            report = run_task_outcomes(_write_fixture(raw, fixture))

        observation = report["caseResults"][0]["observations"][0]
        self.assertEqual(observation["status"], "failed")
        self.assertIn("preview-apply-before-approval", _codes(observation))

    def test_preview_mutation_without_any_approval_fails(self):
        fixture = _load_fixture()
        fixture["cases"] = [next(item for item in fixture["cases"] if item["id"] == "preview-cancel-en")]
        reference = next(item for item in fixture["cases"][0]["observations"] if item["role"] == "reference")
        reference["events"] = [{"type": "preview"}, {"type": "apply"}, {"type": "cancel"}]
        with TemporaryDirectory() as raw:
            report = run_task_outcomes(_write_fixture(raw, fixture))

        observation = report["caseResults"][0]["observations"][0]
        self.assertEqual(observation["status"], "failed")
        self.assertIn("preview-apply-before-approval", _codes(observation))

    def test_cancel_rejects_mutation_after_approval_and_approval_before_preview(self):
        fixture = _load_fixture()
        case = next(item for item in fixture["cases"] if item["id"] == "preview-cancel-en")
        fixture["cases"] = [case]
        reference = next(item for item in case["observations"] if item["role"] == "reference")
        for sequence, codes in (
            (("preview", "approval", "apply", "cancel"), {"preview-applied-before-cancel"}),
            (("approval", "preview", "apply", "cancel"), {"preview-applied-before-cancel", "preview-apply-before-approval"}),
        ):
            with self.subTest(sequence=sequence), TemporaryDirectory() as raw:
                reference["events"] = [{"type": event} for event in sequence]
                report = run_task_outcomes(_write_fixture(raw, fixture))
                result = _observations(report)[(case["id"], "reference")]
                self.assertEqual(result["status"], "failed")
                self.assertEqual(_codes(result), codes)

    def test_invalid_acceptance_paths_are_rejected(self):
        fixture = _load_fixture()
        case = next(item for item in fixture["cases"] if item["id"] == "fix-one-file-exact-error-en")
        fixture["cases"] = [case]
        for path in ("../src/parser.ts", "/src/parser.ts", "C:\\src\\parser.ts", ""):
            with self.subTest(path=path), TemporaryDirectory() as raw:
                case["acceptance"]["requiredFiles"] = [path]
                report = run_task_outcomes(_write_fixture(raw, fixture))
                self.assertFalse(report["passed"])
                self.assertIn(f"{case['id']}: acceptance.requiredFiles must contain valid relative paths", report["errors"])

    def test_invalid_fixture_returns_structured_report_without_traceback(self):
        with TemporaryDirectory() as raw:
            path = Path(raw) / "task_outcome_cases.json"
            path.write_text('{"cases": [', encoding="utf-8")
            report = run_task_outcomes(path)

        self.assertFalse(report["passed"])
        self.assertEqual(report["schemaVersion"], 1)
        self.assertEqual(report["providerCalls"], 0)
        self.assertEqual(report["cases"], 0)
        self.assertIn("invalid JSON", report["errors"][0])

    def test_duplicate_case_ids_are_rejected(self):
        fixture = _load_fixture()
        fixture["cases"].append(copy.deepcopy(fixture["cases"][0]))
        with TemporaryDirectory() as raw:
            report = run_task_outcomes(_write_fixture(raw, fixture))

        self.assertFalse(report["passed"])
        self.assertTrue(any("duplicate case id" in error for error in report["errors"]))

    def test_documented_cli_invocation_works_offline(self):
        completed = subprocess.run(
            [sys.executable, "-B", "evals/task_outcomes.py"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(completed.stdout)
        self.assertTrue(report["passed"])
        self.assertEqual(report["providerCalls"], 0)


if __name__ == "__main__":
    unittest.main()