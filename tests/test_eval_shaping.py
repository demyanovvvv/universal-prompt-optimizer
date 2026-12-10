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
from evals.shaping import (
    BRIDGE,
    ShapingError,
    compare_quality_gates,
    default_runtime_path,
    shape_system_prompt,
)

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
    const suffix = gate === "full" ? "_FULL_WITH_TASK_DETAILS" : gate === "pass" ? "_PASS" : gate === "light" ? "_LIGHT" : "";
    const guidance = `STUB_GUIDANCE_${behavior.toUpperCase()}${suffix}`;
    return { systemPrompt: Array.isArray(event.systemPrompt)
      ? [...event.systemPrompt, guidance]
      : `${event.systemPrompt}\\n\\n${guidance}` };
  });
};
"""

# Echoes the OMP v18.18.9 before_agent_start event fields back through the
# shaped prompt so the fixture can prove exactly what the host hook received.
ECHO_RUNTIME = """
exports.registerOptimizer = function registerOptimizer(pi) {
  let behavior = "auto";
  pi.registerTool({});
  pi.registerCommand("prompt-optimizer", {
    description: "echo stub",
    async handler(args) { behavior = String(args); },
  });
  pi.on("before_agent_start", async event => {
    if (behavior === "off") return;
    const crypto = require("node:crypto");
    const prompt = typeof event.prompt === "string" ? event.prompt : "";
    const promptHash = crypto.createHash("sha256").update(prompt, "utf8").digest("hex");
    const images = Array.isArray(event.images) ? event.images.length : 0;
    const systemMode = Array.isArray(event.systemPrompt) ? `sections:${event.systemPrompt.length}` : "string";
    const guidance = `ECHO_GUIDANCE|behavior=${behavior}|reason=${String(event.reason)}|prompt=${promptHash}|images=${images}|system=${systemMode}`;
    return { systemPrompt: Array.isArray(event.systemPrompt)
      ? [...event.systemPrompt, guidance]
      : `${event.systemPrompt}\\n\\n${guidance}` };
  });
};
"""


def _write_stub(directory: Path, source: str = STUB_RUNTIME, name: str = "stub-runtime.cjs") -> Path:
    path = directory / name
    path.write_text(source, encoding="utf-8")
    return path


def _run_bridge(runtime: Path, payload: dict[str, object]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [NODE, str(BRIDGE), "--runtime", str(runtime)],
        input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        capture_output=True,
        timeout=30,
        check=False,
    )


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
        expected_light = len("\n\nSTUB_GUIDANCE_AUTO_LIGHT".encode("utf-8"))
        expected_full = len("\n\nSTUB_GUIDANCE_AUTO_FULL_WITH_TASK_DETAILS".encode("utf-8"))
        self.assertEqual(set(result["gates"]), {"off", "pass", "light", "full"})
        off = result["gates"]["off"]
        self.assertFalse(off["applied"])
        self.assertEqual(off["systemPromptBytes"], len("Политика хоста".encode("utf-8")))
        self.assertEqual(off["optimizerAddedBytes"], 0)
        self.assertEqual(result["gates"]["pass"]["optimizerAddedBytes"], expected_pass)
        self.assertEqual(result["gates"]["light"]["optimizerAddedBytes"], expected_light)
        self.assertEqual(result["gates"]["full"]["optimizerAddedBytes"], expected_full)
        self.assertEqual(result["fullMinusPassBytes"], expected_full - expected_pass)
        self.assertEqual(result["providerCalls"], 0)
        self.assertFalse(result["semanticQualityEvaluated"])

    def test_gate_comparison_measures_native_sections_against_the_same_baseline(self):
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            result = compare_quality_gates(
                "gpt-6-sol",
                system_sections=["Политика хоста", "Инструменты хоста"],
                runtime=str(runtime),
            )

        baseline = len("Политика хоста\n\nИнструменты хоста".encode("utf-8"))
        self.assertEqual(result["gates"]["off"]["systemPromptBytes"], baseline)
        self.assertEqual(result["gates"]["off"]["optimizerAddedBytes"], 0)
        self.assertEqual(
            result["gates"]["pass"]["optimizerAddedBytes"],
            len("\n\nSTUB_GUIDANCE_AUTO_PASS".encode("utf-8")),
        )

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
        added = len("\n\nSTUB_GUIDANCE_AUTO".encode("utf-8"))
        self.assertEqual(prepared["shaping"]["optimizerAddedBytes"], added)
        self.assertEqual(prepared["shaping"]["systemPromptBytes"], added)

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


@unittest.skipUnless(NODE, "node is required to drive the OMP shaping bridge")
class BridgeEventFieldTests(unittest.TestCase):
    """The fixture models the OMP v18.18.9 before_agent_start event."""

    def test_bridge_carries_request_reason_and_image_presence_into_the_hook(self):
        prompt = "Объясни, что делает `src/parser.ts`. Только чтение."
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw), ECHO_RUNTIME, "echo-runtime.cjs")
            completed = _run_bridge(
                runtime,
                {
                    "mode": "AUTO",
                    "model": "gpt-6.2-sol",
                    "baseSystem": "HOST POLICY",
                    "prompt": prompt,
                    "reason": "revive",
                    "images": 1,
                },
            )

        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8", "replace"))
        shaped = json.loads(completed.stdout)
        hook = shaped["hook"]
        self.assertEqual(hook["reason"], "revive")
        self.assertEqual(hook["promptBytes"], len(prompt.encode("utf-8")))
        self.assertEqual(
            hook["promptSha256"], hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        )
        self.assertEqual(hook["imageCount"], 1)
        self.assertEqual(hook["systemMode"], "string")
        self.assertIsNone(shaped["systemPromptSections"])
        self.assertTrue(shaped["applied"])
        self.assertIn(f"prompt={hook['promptSha256']}", shaped["systemPrompt"])
        self.assertTrue(shaped["systemPrompt"].startswith("HOST POLICY\n\nECHO_GUIDANCE"))

    def test_bridge_returns_native_system_sections_for_array_events(self):
        sections = ["HOST POLICY", "HOST TOOLS"]
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw), ECHO_RUNTIME, "echo-runtime.cjs")
            completed = _run_bridge(
                runtime,
                {
                    "mode": "AUTO",
                    "model": "gpt-6.2-sol",
                    "systemSections": sections,
                    "prompt": "",
                    "reason": "prompt",
                },
            )

        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8", "replace"))
        shaped = json.loads(completed.stdout)
        self.assertTrue(shaped["applied"])
        self.assertEqual(shaped["hook"]["systemMode"], "sections")
        self.assertEqual(shaped["systemPromptSections"][:2], sections)
        self.assertEqual(shaped["systemPrompt"], "\n\n".join(shaped["systemPromptSections"]))
        self.assertTrue(shaped["systemPromptSections"][-1].startswith("ECHO_GUIDANCE"))

    def test_bridge_rejects_conflicting_or_invalid_event_fields(self):
        cases = (
            ({"systemSections": ["A"], "baseSystem": "B"}, "mutually exclusive"),
            ({"reason": "resume"}, "reason"),
            ({"images": -1}, "images"),
            ({"prompt": 7}, "prompt"),
            ({"systemSections": ["A", 5]}, "systemSections"),
        )
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            for overrides, expected in cases:
                with self.subTest(overrides=overrides):
                    completed = _run_bridge(
                        runtime,
                        {"mode": "AUTO", "model": "gpt-6.2-sol", **overrides},
                    )
                    self.assertNotEqual(completed.returncode, 0)
                    self.assertIn(expected, completed.stderr.decode("utf-8", "replace"))


class ShapeInputValidationTests(unittest.TestCase):
    def test_rejects_conflicting_system_inputs(self):
        with self.assertRaisesRegex(ShapingError, "mutually exclusive"):
            shape_system_prompt(
                "AUTO",
                "gpt-6.2-sol",
                base_system="BASE",
                system_sections=["SECTION"],
                runtime="missing-runtime.js",
            )

    def test_rejects_invalid_event_fields(self):
        cases = (
            ({"reason": "resume"}, "reason"),
            ({"images": -1}, "images"),
            ({"prompt": 7}, "prompt"),
            ({"system_sections": ["A", 5]}, "system_sections"),
        )
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(ShapingError, expected):
                    shape_system_prompt(
                        "AUTO", "gpt-6.2-sol", runtime="missing-runtime.js", **overrides
                    )


@unittest.skipUnless(NODE, "node is required to drive the OMP shaping bridge")
class HookEventShapingTests(unittest.TestCase):
    def test_shaped_result_reports_the_exact_hook_prompt_and_added_bytes(self):
        prompt = "Объясни, что делает `src/parser.ts`. Только чтение."
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw), ECHO_RUNTIME, "echo-runtime.cjs")
            shaped = shape_system_prompt(
                "AUTO",
                "gpt-6.2-sol",
                base_system="Политика хоста",
                prompt=prompt,
                runtime=str(runtime),
            )
            revived = shape_system_prompt(
                "AUTO",
                "gpt-6.2-sol",
                base_system="Политика хоста",
                prompt="",
                reason="revive",
                images=2,
                runtime=str(runtime),
            )

        baseline = len("Политика хоста".encode("utf-8"))
        self.assertEqual(shaped["hook"]["promptSha256"], hashlib.sha256(prompt.encode("utf-8")).hexdigest())
        self.assertEqual(shaped["hook"]["promptBytes"], len(prompt.encode("utf-8")))
        self.assertEqual(shaped["hook"]["reason"], "prompt")
        self.assertEqual(shaped["baselineBytes"], baseline)
        self.assertEqual(shaped["systemPromptBytes"], len(shaped["systemPrompt"].encode("utf-8")))
        self.assertEqual(
            shaped["optimizerAddedBytes"], shaped["systemPromptBytes"] - baseline
        )
        self.assertEqual(revived["hook"]["reason"], "revive")
        self.assertEqual(revived["hook"]["imageCount"], 2)
        self.assertEqual(revived["hook"]["promptBytes"], 0)

    def test_native_sections_are_serialized_once_for_the_system_message(self):
        sections = ["Политика хоста", "Инструменты хоста"]
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw), ECHO_RUNTIME, "echo-runtime.cjs")
            shaped = shape_system_prompt(
                "AUTO", "gpt-6.2-sol", system_sections=sections, runtime=str(runtime)
            )

        baseline = "Политика хоста\n\nИнструменты хоста"
        self.assertEqual(shaped["systemPromptSections"][:2], sections)
        self.assertEqual(shaped["systemPrompt"], "\n\n".join(shaped["systemPromptSections"]))
        self.assertEqual(shaped["baselineBytes"], len(baseline.encode("utf-8")))
        self.assertEqual(
            shaped["optimizerAddedBytes"],
            len(shaped["systemPrompt"].encode("utf-8")) - len(baseline.encode("utf-8")),
        )

    def test_off_returns_the_original_sections_and_no_added_bytes(self):
        sections = ["HOST POLICY", "HOST TOOLS"]
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw))
            shaped = shape_system_prompt(
                "OFF", "gpt-6.2-sol", system_sections=sections, runtime=str(runtime)
            )

        self.assertFalse(shaped["applied"])
        self.assertEqual(shaped["systemPromptSections"], sections)
        self.assertEqual(shaped["systemPrompt"], "\n\n".join(sections))
        self.assertEqual(shaped["optimizerAddedBytes"], 0)

    def test_batched_prompt_is_carried_verbatim(self):
        batched = "First queued request.\n\nSecond queued request."
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw), ECHO_RUNTIME, "echo-runtime.cjs")
            shaped = shape_system_prompt(
                "AUTO", "gpt-6.2-sol", prompt=batched, runtime=str(runtime)
            )

        self.assertEqual(shaped["hook"]["promptBytes"], len(batched.encode("utf-8")))
        self.assertEqual(
            shaped["hook"]["promptSha256"],
            hashlib.sha256(batched.encode("utf-8")).hexdigest(),
        )
        self.assertIn(f"prompt={shaped['hook']['promptSha256']}", shaped["systemPrompt"])

    def test_prepare_request_passes_the_fixture_request_into_the_hook(self):
        request_text = "Explain what `src/parser.ts` does. Read only."
        with TemporaryDirectory() as raw:
            runtime = _write_stub(Path(raw), ECHO_RUNTIME, "echo-runtime.cjs")
            request, shaped = prepare_chat_request(
                {
                    "id": "one",
                    "model": "gpt-6.2-sol",
                    "request": request_text,
                    "mode": "AUTO",
                },
                runtime=str(runtime),
            )

        self.assertEqual(
            shaped["hook"]["promptSha256"],
            hashlib.sha256(request_text.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(request["messages"][-1], {"role": "user", "content": request_text})
        self.assertIsInstance(request["messages"][0]["content"], str)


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
        self.assertEqual(set(report["gates"]), {"off", "pass", "light", "full"})
        off = report["gates"]["off"]
        self.assertFalse(off["applied"])
        self.assertEqual(off["optimizerAddedBytes"], 0)
        sizes = {}
        for gate in ("pass", "light", "full"):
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

    def test_production_hook_receives_the_fixture_request_verbatim(self):
        request_text = "Explain what `src/parser.ts` does. Read only."
        shaped = shape_system_prompt("AUTO", "gpt-6.2-sol", prompt=request_text)

        self.assertTrue(shaped["applied"])
        self.assertEqual(shaped["hook"]["reason"], "prompt")
        self.assertEqual(
            shaped["hook"]["promptSha256"],
            hashlib.sha256(request_text.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(shaped["hook"]["imageCount"], 0)
        self.assertGreater(shaped["optimizerAddedBytes"], 0)

    def test_production_hook_shapes_image_only_prompts_without_shaping_revive(self):
        revive = shape_system_prompt("AUTO", "gpt-6.2-sol", prompt="", reason="revive")
        image_only = shape_system_prompt("AUTO", "gpt-6.2-sol", prompt="", images=1)

        self.assertFalse(revive["applied"])
        self.assertEqual(revive["hook"]["reason"], "revive")
        self.assertEqual(revive["hook"]["promptBytes"], 0)
        self.assertTrue(image_only["applied"])
        self.assertEqual(image_only["hook"]["imageCount"], 1)
        self.assertEqual(revive["optimizerAddedBytes"], 0)
        self.assertGreater(image_only["optimizerAddedBytes"], 0)

    def test_production_hook_appends_to_native_system_sections(self):
        sections = ["HOST POLICY", "HOST TOOLS"]
        shaped = shape_system_prompt("AUTO", "gpt-6.2-sol", system_sections=sections)

        baseline = "\n\n".join(sections)
        self.assertTrue(shaped["applied"])
        self.assertEqual(shaped["hook"]["systemMode"], "sections")
        self.assertEqual(shaped["systemPromptSections"][:2], sections)
        self.assertEqual(shaped["baselineBytes"], len(baseline.encode("utf-8")))
        self.assertEqual(
            shaped["optimizerAddedBytes"],
            len(shaped["systemPrompt"].encode("utf-8")) - len(baseline.encode("utf-8")),
        )
        self.assertIn("Prompt Optimizer", shaped["systemPromptSections"][-1])

    def test_production_off_leaves_system_sections_untouched(self):
        sections = ["HOST POLICY"]
        shaped = shape_system_prompt("OFF", "gpt-6.2-sol", system_sections=sections)

        self.assertFalse(shaped["applied"])
        self.assertEqual(shaped["systemPromptSections"], sections)
        self.assertEqual(shaped["optimizerAddedBytes"], 0)

    def test_gate_comparison_does_not_measure_an_unsupported_model(self):
        with self.assertRaisesRegex(ShapingError, "did not apply PASS guidance"):
            compare_quality_gates("unknown-eval-model")

    def test_self_check_passes_with_production_runtime(self):
        result = run_self_check()

        self.assertTrue(result["passed"], result)
        self.assertTrue(all(result["checks"].values()), result)
        self.assertTrue(result["checks"]["off_adds_no_system_bytes"], result)
        self.assertTrue(result["checks"]["system_message_is_string"], result)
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