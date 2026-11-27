import json
import tempfile
import unittest
from pathlib import Path

from installer.catalog import load_catalog
from installer.domain import InstallPlan, InstallRequest, Operation
from installer.executor import execute_plan
from installer.lifecycle import build_uninstall_plan
from installer.planning import plan_install

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()


class InstallStateTests(unittest.TestCase):
    def test_version_inventory_upgrade_and_complete_removal_in_both_scopes(self):
        for scope in ("project", "global"):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as raw:
                root = Path(raw)
                catalog = load_catalog(ROOT)
                request = InstallRequest(root, scope, catalog.ids, automatic=True)
                execute_plan(plan_install(request, catalog), source_root=ROOT)
                state_path = root / (".prompt-optimizer-install.json" if scope == "project"
                                     else ".config/prompt-optimizer/install.json")
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(state["version"], VERSION)
                self.assertEqual(set(state["adapters"]), set(catalog.ids))
                self.assertIn(".agents/skills/prompt-optimizer/SKILL.md", state["files"])
                self.assertNotIn("AGENTS.md", state["files"])
                obsolete = root / ".agents/skills/prompt-optimizer/obsolete.txt"
                obsolete.write_text("old version", encoding="utf-8")
                state["version"] = "5.0.0"
                state["files"].append(obsolete.relative_to(root).as_posix())
                state_path.write_text(json.dumps(state), encoding="utf-8")
                neighbor = root / ".agents/skills/user/SKILL.md"
                neighbor.parent.mkdir(parents=True)
                neighbor.write_text("user-owned", encoding="utf-8")
                plan = plan_install(request, catalog)
                execute_plan(plan, source_root=ROOT, dry_run=True)
                self.assertTrue(obsolete.exists())
                self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["version"], "5.0.0")
                execute_plan(plan, source_root=ROOT)
                self.assertFalse(obsolete.exists())
                self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["version"], VERSION)
                runtime = root / ".gemini/.prompt-optimizer-session-state.json.lock"
                runtime.write_text("stale lock", encoding="utf-8")
                execute_plan(build_uninstall_plan(root, ROOT, scope), source_root=ROOT, backup=False)
                self.assertFalse(state_path.exists())
                self.assertFalse(runtime.exists())
                self.assertEqual(neighbor.read_text(encoding="utf-8"), "user-owned")
                expected_files = {neighbor}
                if scope == "global":
                    expected_files.add(root / ".dsh/profiles/desktop/package.json")
                self.assertEqual(set(p for p in root.rglob("*") if p.is_file()), expected_files)

    def test_failed_update_restores_version_and_obsolete_file(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            catalog = load_catalog(ROOT)
            request = InstallRequest(root, "project", frozenset({"opencode"}), automatic=True)
            execute_plan(plan_install(request, catalog), source_root=ROOT)
            state_path = root / ".prompt-optimizer-install.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            obsolete = root / ".opencode/plugins/prompt-optimizer/obsolete.ts"
            obsolete.write_text("old", encoding="utf-8")
            state["files"].append(obsolete.relative_to(root).as_posix())
            state["version"] = "5.0.0"
            before = json.dumps(state).encode()
            state_path.write_bytes(before)
            plan = plan_install(request, catalog)
            failing = InstallPlan((*plan.operations, Operation("copy_file", root / "failure", source=Path("missing"))))
            with self.assertRaises(ValueError):
                execute_plan(failing, source_root=ROOT)
            self.assertEqual(state_path.read_bytes(), before)
            self.assertEqual(obsolete.read_text(encoding="utf-8"), "old")

    def test_inventory_cannot_remove_user_files_or_escape_scope(self):
        for path in ("../outside.txt", "AGENTS.md", ".agents/skills/user/SKILL.md", "C:/outside.txt"):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as raw:
                root = Path(raw)
                state_path = root / ".prompt-optimizer-install.json"
                state_path.write_text(json.dumps({"schema": 1, "scope": "project", "version": "5.0.0",
                                                 "adapters": ["opencode"], "automatic": True, "files": [path]}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    build_uninstall_plan(root, ROOT, "project")

    def test_preexisting_configs_and_nested_user_hooks_survive_removal(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            config = root / '.gemini/settings.json'
            config.parent.mkdir()
            user_hook = {"hooks": [{"type": "command", "command": "user-command"}]}
            config.write_text(json.dumps({"custom": True, "hooks": {"BeforeAgent": [user_hook]}}), encoding='utf-8')
            tui = root / '.opencode/tui.json'
            tui.parent.mkdir()
            tui.write_text('{"$schema":"https://opencode.ai/tui.json"}', encoding='utf-8')
            catalog = load_catalog(ROOT)
            request = InstallRequest(root, 'project', catalog.ids, automatic=True)
            execute_plan(plan_install(request, catalog), source_root=ROOT)
            execute_plan(build_uninstall_plan(root, ROOT, 'project'), source_root=ROOT, backup=False)
            self.assertEqual(json.loads(config.read_text(encoding='utf-8')), {"custom": True, "version": 1,
                             "hooks": {"BeforeAgent": [user_hook]}})
            self.assertEqual(json.loads(tui.read_text(encoding='utf-8')), {"$schema": "https://opencode.ai/tui.json"})

    def test_partial_install_retains_previous_adapter_inventory(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            catalog = load_catalog(ROOT)
            for adapter in ('opencode', 'gemini'):
                execute_plan(plan_install(InstallRequest(root, 'project', frozenset({adapter}), automatic=True), catalog), source_root=ROOT)
            state = json.loads((root / '.prompt-optimizer-install.json').read_text(encoding='utf-8'))
            self.assertEqual(state['adapters'], ['gemini', 'opencode'])
            self.assertIn('.opencode/plugins/prompt-optimizer/index.ts', state['files'])
            execute_plan(build_uninstall_plan(root, ROOT, 'project'), source_root=ROOT, backup=False)
            self.assertFalse(any(p.is_file() for p in root.rglob('*')))


    def test_omp_only_uninstall_preserves_other_adapter_artifacts(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            catalog = load_catalog(ROOT)
            execute_plan(plan_install(InstallRequest(root, "project", frozenset({"omp"}), automatic=True), catalog),
                         source_root=ROOT)
            foreign_rule = root / ".windsurf/rules/prompt-optimizer.md"
            foreign_rule.parent.mkdir(parents=True)
            foreign_rule.write_text("# My own workspace rule\n", encoding="utf-8")
            user_doc = root / ".codex/AGENTS.md"
            user_doc.parent.mkdir(parents=True, exist_ok=True)
            user_doc.write_text("# user codex guide\n", encoding="utf-8")
            settings = root / ".gemini/settings.json"
            settings.parent.mkdir(parents=True, exist_ok=True)
            user_hook = {"type": "command", "command": "my-own-hook"}
            settings.write_text(json.dumps({"hooks": {"BeforeAgent": [user_hook]}}), encoding="utf-8")
            opencode = root / ".opencode"
            opencode.mkdir()
            foreign_config = {"plugin": ["./plugins/prompt-optimizer/index.ts"]}
            (opencode / "opencode.json").write_text(json.dumps(foreign_config), encoding="utf-8")

            execute_plan(build_uninstall_plan(root, ROOT, "project"), source_root=ROOT, backup=False)

            self.assertFalse((root / ".omp/extensions/prompt-optimizer/index.ts").exists())
            self.assertFalse((root / ".agents/skills/prompt-optimizer/SKILL.md").exists())
            self.assertFalse((root / ".prompt-optimizer-install.json").exists())
            self.assertEqual(foreign_rule.read_text(encoding="utf-8"), "# My own workspace rule\n")
            self.assertEqual(user_doc.read_text(encoding="utf-8"), "# user codex guide\n")
            self.assertEqual(json.loads(settings.read_text(encoding="utf-8")),
                             {"hooks": {"BeforeAgent": [user_hook]}})

            # A second uninstall over the same root is a no-op for user content.
            execute_plan(build_uninstall_plan(root, ROOT, "project"), source_root=ROOT, backup=False)
            self.assertEqual(foreign_rule.read_text(encoding="utf-8"), "# My own workspace rule\n")
            self.assertEqual(json.loads((opencode / "opencode.json").read_text(encoding="utf-8")), foreign_config)

    def test_uninstall_without_inventory_uses_only_positive_evidence(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            foreign_rule = root / ".windsurf/rules/prompt-optimizer.md"
            foreign_rule.parent.mkdir(parents=True)
            foreign_rule.write_text("# user workspace rule\n", encoding="utf-8")
            legacy_rule = root / ".cursor/rules/prompt-optimizer.mdc"
            legacy_rule.parent.mkdir(parents=True)
            legacy_rule.write_bytes((ROOT / "adapters/cursor/rules/prompt-optimizer.mdc").read_bytes())
            modified_hook = root / ".gemini/hooks/prompt-preflight.py"
            modified_hook.parent.mkdir(parents=True)
            modified_hook.write_text("# user edited hook\n", encoding="utf-8")
            settings = root / ".gemini/settings.json"
            user_hook = {"hooks": [{"type": "command", "command": "keep-me"}]}
            managed_hook = {"hooks": [{"name": "prompt-optimizer", "owner": "universal-prompt-optimizer",
                                       "type": "command", "command": "python -B -c x", "timeout": 5000}]}
            settings.write_text(json.dumps({"custom": True, "hooks": {"BeforeAgent": [user_hook, managed_hook]}}),
                                encoding="utf-8")

            execute_plan(build_uninstall_plan(root, ROOT, "project"), source_root=ROOT, backup=False)

            # Same-named foreign files and edited legacy files survive; only the
            # byte-identical package artifact and the marker-owned hook are removed.
            self.assertEqual(foreign_rule.read_text(encoding="utf-8"), "# user workspace rule\n")
            self.assertEqual(modified_hook.read_text(encoding="utf-8"), "# user edited hook\n")
            self.assertFalse(legacy_rule.exists())
            value = json.loads(settings.read_text(encoding="utf-8"))
            self.assertTrue(value["custom"])
            self.assertEqual(value["hooks"]["BeforeAgent"], [user_hook])

    def test_repeated_install_replaces_nested_gemini_hooks(self):
        for scope in ("project", "global"):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as raw:
                root = Path(raw)
                settings = root / ".gemini/settings.json"
                settings.parent.mkdir(parents=True)
                user_wrapper = {"hooks": [{"name": "user", "type": "command", "command": "user-cmd"}]}
                settings.write_text(json.dumps({"hooks": {"BeforeAgent": [user_wrapper]}}), encoding="utf-8")
                catalog = load_catalog(ROOT)
                request = InstallRequest(root, scope, frozenset({"gemini"}), automatic=True)
                for _ in range(2):
                    execute_plan(plan_install(request, catalog), source_root=ROOT)

                value = json.loads(settings.read_text(encoding="utf-8"))
                before_agent = value["hooks"]["BeforeAgent"]
                self.assertEqual(before_agent[0], user_wrapper)
                managed = [entry for entry in before_agent
                           if any(isinstance(inner, dict) and inner.get("owner") == "universal-prompt-optimizer"
                                  for inner in entry.get("hooks", []))]
                self.assertEqual(len(managed), 1)
                self.assertEqual(sum(1 for entry in before_agent if entry == user_wrapper), 1)


if __name__ == "__main__":
    unittest.main()
