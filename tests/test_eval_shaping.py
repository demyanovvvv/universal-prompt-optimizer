import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pycache_guard  # noqa: F401  (prevents child __pycache__ writes)

from evals.openai_cli import (
    build_chat_messages,
    build_chat_request,
    prepare_chat_request,
    run_self_check,
)
from evals.shaping import ShapingError, compare_quality_gates, default_runtime_path, shape_system_prompt

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
COMPILED_RUNTIME = default_runtime_path()

STUB_RUNTIME = """
exports.registerOptimizer = function registerOptimizer(pi) {
  let behavior = "auto";
  pi.registerTool({});
  pi.registerCommand("prompt-optimizer", {
    description: "stub",
    async handler(args) { behavior = String(args); },
  });
  pi.on("before_agent_start", async event => {
    if (behavior === "off") return;
    const fs = require("node:fs");
    const path = require("node:path");
    const configPath = path.join(process.env.HOME, ".prompt-optimizer.json");
    const gate = fs.existsSync(configPath) ? JSON.parse(fs.readFileSync(configPath, "utf8")).qualityGate : undefined;
    const suffix = gate === "full" ? "_FULL_WITH_TASK_DETAILS" : gate === "pass" ? "_PASS" : "";
    return { systemPrompt: `${event.systemPrompt}\\n\\nSTUB_GUIDANCE_${behavior.toUpperCase()}${suffix}` };
  });
};
"""


def _write_stub(directory: Path) -> Path:
    path = directory / "stub-runtime.cjs"
    path.write_text(STUB_RUNTIME, encoding="utf-8")
    return path


class ChatRequestTests(unittest.TestCase):
    def test_messages_omit_empty_system_prompt_and_preserve_request(self):
        self.assertEqual(
            build_chat_messages("", "Keep this exact request"),
            [{"role": "user", "content": "Keep this exact request"}],
        )

    def test_messages_add_system_guidance_before_unchanged_request(self):
        self.assertEqual(
            build_chat_messages("MODE GUIDANCE", "Keep this exact request"),
            [
                {"role": "system", "content": "MODE GUIDANCE"},
                {"role": "user", "content": "Keep this exact request"},
            ],
        )

    def test_chat_request_keeps_fixture_model_and_request(self):
        request = build_chat_request(
            {"id": "one", "model": "gpt-6-sol", "request": "Fix it", "mode": "AUTO"},
            "AUTO GUIDANCE",
        )

        self.assertEqual(request["model"], "gpt-6-sol")
        self.assertEqual(request["messages"][-1], {"role": "user", "content": "Fix it"})
        self.assertEqual(request["messages"][0], {"role": "system", "content": "AUTO GUIDANCE"})

    def test_chat_request_rejects_empty_request(self):
        with self.assertRaisesRegex(ValueError, "request"):
            build_chat_request({"model": "gpt-6-sol", "request": "  "}, "GUIDANCE")

    def test_prepare_rejects_missing_mode_before_any_shaping(self):
        with TemporaryDirectory() as raw:
            missing = Path(raw) / "missing-runtime.js"
            with self.assertRaisesRegex(ValueError, "payload.mode"):
                prepare_chat_request(
                    {"id": "one", "model": "gpt-6-sol", "request": "Fix it"},
                    runtime=str(missing),
                )
            self.assertFalse(missing.exists())

    def test_missing_runtime_error_is_actionable(self):
        with TemporaryDirectory() as raw:
            missing = Path(raw) / "missing-runtime.js"
            with self.assertRaises(ShapingError) as raised:
                shape_system_prompt("AUTO", "gpt-6-sol", runtime=str(missing))

        self.assertIn("tsconfig.test.json", str(raised.exception))

    def test_default_runtime_matches_tsconfig_test_output(self):
        config = json.loads((ROOT / "tsconfig.test.json").read_text(encoding="utf-8"))
        out_dir = Path(config["compilerOptions"]["outDir"])
        expected = (ROOT / out_dir / "adapters/omp/extensions/prompt-optimizer/runtime.js").resolve()

        self.assertEqual(default_runtime_path().resolve(), expected)


@unittest.skipUnless(NODE, "node is required to drive the OMP shaping bridge")
class ShapingBridgeTests(unittest.TestCase):
    def test_bridge_applies_mode_guidance_and_reports_applied_state(self):
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            auto = shape_system_prompt("AUTO", "gpt-6-sol", base_system="BASE", runtime=str(runtime))
            preview = shape_system_prompt("PREVIEW", "gpt-6-sol", base_system="BASE", runtime=str(runtime))
            off = shape_system_prompt("OFF", "gpt-6-sol", base_system="BASE", runtime=str(runtime))

        self.assertEqual(auto["systemPrompt"], "BASE\n\nSTUB_GUIDANCE_AUTO")
        self.assertTrue(auto["applied"])
        self.assertEqual(preview["systemPrompt"], "BASE\n\nSTUB_GUIDANCE_PREVIEW")
        self.assertTrue(preview["applied"])
        self.assertEqual(off["systemPrompt"], "BASE")
        self.assertFalse(off["applied"])
        self.assertEqual(len(auto["runtimeSha256"]), 64)

    def test_gate_comparison_reports_shaping_overhead_without_provider_calls(self):
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            result = compare_quality_gates(
                "gpt-6-sol",
                base_system="Политика хоста",
                runtime=str(runtime),
            )

        expected_pass = len("\n\nSTUB_GUIDANCE_AUTO_PASS".encode("utf-8"))
        expected_full = len("\n\nSTUB_GUIDANCE_AUTO_FULL_WITH_TASK_DETAILS".encode("utf-8"))
        self.assertEqual(result["gates"]["pass"]["optimizerAddedBytes"], expected_pass)
        self.assertEqual(result["gates"]["full"]["optimizerAddedBytes"], expected_full)
        self.assertEqual(result["fullMinusPassBytes"], expected_full - expected_pass)
        self.assertEqual(result["providerCalls"], 0)
        self.assertFalse(result["semanticQualityEvaluated"])

    def test_prepare_only_writes_shaped_request_without_credentials(self):
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            environment = {key: value for key, value in os.environ.items() if key != "OPENAI_API_KEY"}
            environment["OMP_OPTIMIZER_RUNTIME"] = str(runtime)
            completed = subprocess.run(
                [sys.executable, "-m", "evals.openai_cli", "--prepare-only"],
                cwd=ROOT,
                input=json.dumps(
                    {
                        "id": "one",
                        "model": "gpt-6-sol",
                        "request": "Keep this exact request",
                        "mode": "AUTO",
                    }
                ),
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        prepared = json.loads(completed.stdout)
        self.assertEqual(prepared["mode"], "AUTO")
        self.assertEqual(prepared["request"]["model"], "gpt-6-sol")
        self.assertEqual(
            prepared["request"]["messages"][-1],
            {"role": "user", "content": "Keep this exact request"},
        )
        self.assertIn("STUB_GUIDANCE_AUTO", prepared["request"]["messages"][0]["content"])
        self.assertIn("PREVIEW", prepared["bounds"])
        self.assertNotIn("OPENAI_API_KEY", completed.stdout)

    def test_prepare_only_fails_closed_without_mode(self):
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            environment = dict(os.environ, OMP_OPTIMIZER_RUNTIME=str(runtime))
            completed = subprocess.run(
                [sys.executable, "-m", "evals.openai_cli", "--prepare-only"],
                cwd=ROOT,
                input=json.dumps({"id": "one", "model": "gpt-6-sol", "request": "Fix it"}),
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("payload.mode", completed.stderr)


@unittest.skipUnless(
    NODE and COMPILED_RUNTIME.is_file(),
    "compiled OMP runtime is required; run `npx tsc -p tsconfig.test.json`",
)
class CompiledOmpShapingTests(unittest.TestCase):
    def test_modes_apply_distinct_production_guidance(self):
        off = shape_system_prompt("OFF", "gpt-6-sol")
        auto = shape_system_prompt("AUTO", "gpt-6-sol")
        preview = shape_system_prompt("PREVIEW", "gpt-6-sol")

        self.assertEqual(off["systemPrompt"], "")
        self.assertFalse(off["applied"])
        self.assertTrue(auto["applied"])
        self.assertIn("GPT-6 Sol", auto["systemPrompt"])
        self.assertTrue(preview["applied"])
        self.assertIn("PREVIEW MODE", preview["systemPrompt"])
        self.assertNotEqual(auto["systemPrompt"], preview["systemPrompt"])

    def test_cli_compares_the_pinned_production_gates_without_credentials(self):
        model = "gpt-6.2-sol"
        environment = dict(os.environ, OMP_OPTIMIZER_RUNTIME=str(COMPILED_RUNTIME))
        environment.pop("OPENAI_API_KEY", None)
        environment.pop("OMP_EVAL_NODE", None)
        completed = subprocess.run(
            [sys.executable, "-B", "-m", "evals.openai_cli", "--compare-quality-gates", model],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            timeout=10,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["providerCalls"], 0)
        self.assertFalse(report["semanticQualityEvaluated"])
        self.assertEqual(set(report["gates"]), {"pass", "full"})
        sizes = {}
        for gate in ("pass", "full"):
            with self.subTest(gate=gate):
                prompt = shape_system_prompt(
                    "AUTO", model, runtime=COMPILED_RUNTIME, node=NODE, gate=gate,
                )["systemPrompt"]
                self.assertIn(f"Selected quality gate: {gate.upper()}.", prompt)
                encoded = prompt.encode("utf-8")
                sizes[gate] = len(encoded)
                stats = report["gates"][gate]
                self.assertEqual(stats["systemPromptSha256"], hashlib.sha256(encoded).hexdigest())
                self.assertEqual(stats["systemPromptBytes"], sizes[gate])
                self.assertNotIn(json.dumps(prompt, ensure_ascii=False), completed.stdout)

        self.assertEqual(report["fullMinusPassBytes"], sizes["full"] - sizes["pass"])

    def test_gate_comparison_does_not_measure_an_unsupported_model(self):
        with self.assertRaisesRegex(ShapingError, "did not apply PASS guidance"):
            compare_quality_gates("unknown-eval-model")

    def test_self_check_passes_with_production_runtime(self):
        result = run_self_check()

        self.assertTrue(result["passed"], result)
        self.assertTrue(all(result["checks"].values()), result)
        self.assertIn("PREVIEW", result["bounds"])


class ProviderWorkflowContractTests(unittest.TestCase):
    def test_real_workflow_cannot_choose_credential_destination(self):
        workflow = (ROOT / ".github/workflows/provider-eval-real.yml").read_text(encoding="utf-8")

        self.assertNotIn("inputs.endpoint", workflow)
        self.assertIn("OPENAI_ENDPOINT:", workflow)
        self.assertIn("vars.PROVIDER_EVAL_ENDPOINT", workflow)
        self.assertIn("OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}", workflow)

    def test_real_workflow_requires_shaping_and_matching_fixture_digest(self):
        workflow = (ROOT / ".github/workflows/provider-eval-real.yml").read_text(encoding="utf-8")

        self.assertIn("tsconfig.test.json", workflow)
        self.assertIn("--self-check", workflow)
        self.assertIn("--require-fixture-digest", workflow)
        self.assertIn("--allow-fixture-change", workflow)

    def test_real_workflow_does_not_claim_cost_coverage(self):
        workflow = (ROOT / ".github/workflows/provider-eval-real.yml").read_text(encoding="utf-8")

        self.assertNotIn("--max-cost-increase", workflow)
        self.assertNotIn("--require-cost-metrics", workflow)

    def test_failure_reports_are_uploaded_conditionally(self):
        for name in (
            ".github/workflows/ci.yml",
            ".github/workflows/provider-eval-mock.yml",
            ".github/workflows/provider-eval-real.yml",
        ):
            workflow = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("if: always()", workflow, name)
            self.assertIn("if-no-files-found: warn", workflow, name)


if __name__ == "__main__":
    unittest.main()