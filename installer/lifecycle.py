"""Uninstall planning and read-only health diagnostics over managed paths.

The map in :func:`managed_file_map` is the single source of truth shared by the
install, uninstall and doctor paths. It mirrors the destinations produced by
:mod:`installer.planning` so that removal and diagnostics stay aligned with
installation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .domain import InstallPlan, Operation
from . import harness

Scope = Literal["project", "global"]

_BLOCK_LOGICAL = frozenset({"claude-block", "gemini-block", "copilot-block", "codex-block", "windsurf-block"})
_CONFIG_LOGICAL = frozenset({"shared-config", "opencode-config"})
_DIR_LOGICAL = frozenset({"shared-skills", "claude-skills", "opencode-commands", "opencode-plugin", "opencode-tui-plugin", "pi-extension", "omp-extension", "dsh-skills", "dsh-plugin", "dsh-plugin-skill", "dsh-profile-plugin", "dsh-profile-plugin-skill"})
# DeepSeek Harness owns exactly these trees inside <root>/.dsh; they are removed
# after per-file cleanups so backups, state and locks inside them go first.
_DSH_LOGICAL = frozenset({"dsh-skills", "dsh-plugin", "dsh-profile-plugin"})


def managed_file_map(root: Path, package_root: Path, scope: str) -> dict[str, tuple[Path, Path]]:
    """Return logical managed files and their package source counterparts."""
    if scope not in {"project", "global"}:
        raise ValueError("scope must be project or global")
    project = scope == "project"
    return {
        "shared-skills": (package_root / ".agents/skills", root / ".agents/skills"),
        "claude-skills": (package_root / ".agents/skills", root / ".claude/skills"),
        "opencode-commands": (
            package_root / "adapters/opencode/commands",
            root / (".opencode/commands" if project else ".config/opencode/commands"),
        ),
        "shared-config": (
            package_root / "adapters/opencode/prompt-optimizer.auto.json",
            root / (".prompt-optimizer.json" if project else ".config/prompt-optimizer/config.json"),
        ),
        "opencode-plugin": (
            package_root / "adapters/opencode/plugin",
            root / (".opencode/plugins/prompt-optimizer" if project else ".config/opencode/plugins/prompt-optimizer"),
        ),
        "opencode-tui-plugin": (
            package_root / "adapters/opencode/tui",
            root / (".opencode/plugins/prompt-optimizer-tui" if project else ".config/opencode/plugins/prompt-optimizer-tui"),
        ),
        "opencode-config": (
            package_root / "adapters/opencode/prompt-optimizer.auto.json",
            root / (".opencode/prompt-optimizer.json" if project else ".config/opencode/prompt-optimizer.json"),
        ),
        "pi-extension": (
            package_root / "adapters/pi/extensions",
            root / (".pi/extensions" if project else ".pi/agent/extensions"),
        ),
        "omp-extension": (
            package_root / "adapters/omp/extensions",
            root / (".omp/extensions" if project else ".omp/agent/extensions"),
        ),
        # DeepSeek Harness always installs under <root>/.dsh in both scopes. The
        # native skill copy is installed even without automatic integration.
        "dsh-skills": (
            package_root / ".agents/skills",
            root / ".dsh/skills",
        ),
        "dsh-plugin": (
            package_root / "adapters/deepseek-harness/plugin",
            root / ".dsh/plugins/prompt-optimizer",
        ),
        # The native package declares its executable skill inside its own tree, so
        # the deployed package carries the canonical skill next to the runtime.
        "dsh-plugin-skill": (
            package_root / ".agents/skills",
            root / ".dsh/plugins/prompt-optimizer/skills",
        ),
        # The Desktop profile payload is a second copy of the same package: the
        # native manager resolves <profile>/node_modules/universal-prompt-optimizer
        # and needs it for a network-free reinstall from the recorded file dependency.
        "dsh-profile-plugin": (
            package_root / "adapters/deepseek-harness/plugin",
            root / ".dsh/profiles/desktop/node_modules/universal-prompt-optimizer",
        ),
        "dsh-profile-plugin-skill": (
            package_root / ".agents/skills",
            root / ".dsh/profiles/desktop/node_modules/universal-prompt-optimizer/skills",
        ),
        "dsh-overlay": (
            package_root / "adapters/deepseek-harness/prompt-optimizer.patch.yml",
            root / ".dsh/prompt-optimizer.patch.yml",
        ),
        "cursor-hook": (
            package_root / "adapters/cursor/hooks/prompt-optimizer-state.py",
            root / ".cursor/hooks/prompt-optimizer-state.py",
        ),
        "cursor-rule": (
            package_root / "adapters/cursor/rules/prompt-optimizer.mdc",
            root / ".cursor/rules/prompt-optimizer.mdc",
        ),
        "gemini-hook": (
            package_root / "adapters/gemini-cli/hooks/prompt-preflight.py",
            root / ".gemini/hooks/prompt-preflight.py",
        ),
        "claude-block": (package_root / "auto/CLAUDE.snippet.md", root / ("CLAUDE.md" if project else ".claude/CLAUDE.md")),
        "gemini-block": (package_root / "auto/GEMINI.snippet.md", root / ("GEMINI.md" if project else ".gemini/GEMINI.md")),
        "copilot-block": (
            package_root / "auto/AGENTS.snippet.md",
            root / (".github/copilot-instructions.md" if project else ".copilot/copilot-instructions.md"),
        ),
        "codex-block": (package_root / "auto/AGENTS.snippet.md", root / ("AGENTS.md" if project else ".codex/AGENTS.md")),
        "windsurf-block": (
            package_root / ("adapters/windsurf/prompt-optimizer-rule.md" if project else "auto/AGENTS.snippet.md"),
            root / (".windsurf/rules/prompt-optimizer.md" if project else ".codeium/windsurf/memories/global_rules.md"),
        ),
    }


def uninstall_targets(root: Path, package_root: Path, scope: str) -> dict[str, tuple[Path, Path, str]]:
    """Classify managed entries by removal strategy for uninstall and doctor."""
    mapping = managed_file_map(root, package_root, scope)
    targets: dict[str, tuple[Path, Path, str]] = {}
    for logical, (source, destination) in mapping.items():
        if logical == 'windsurf-block' and scope == 'project':
            targets[logical] = (source, destination, "file")
        elif logical in _BLOCK_LOGICAL:
            targets[logical] = (source, destination, "block")
        elif logical in _CONFIG_LOGICAL:
            targets[logical] = (source, destination, "config")
        elif logical in _DIR_LOGICAL:
            targets[logical] = (source, destination, "dir")
        else:
            targets[logical] = (source, destination, "owned_file")
    return targets


_CONFIG_FIELDS = ("schemaVersion", "behavior", "scope", "qualityGate", "unsupportedModel")
_TUI_PLUGIN_NAME = "prompt-optimizer.tsx"
_TUI_PLUGIN_SPEC = "./plugins/prompt-optimizer-tui/prompt-optimizer.tsx"
_SERVER_PLUGIN_SPEC = "./plugins/prompt-optimizer/index.ts"


def build_uninstall_plan(root: Path, package_root: Path, scope: str) -> InstallPlan:
    """Return a declarative uninstall plan over managed destinations.

    Markdown entries use ``delete_block`` (removes only the installer-owned
    block). Files recorded in the inventory use ``delete_owned_file`` (removes
    the artifact even if edited); without an inventory only byte-identical
    package copies or marker-owned content are claimed. Directory trees remove
    only managed entries. Managed JSON config fields, hooks and the TUI
    registration are cleaned explicitly. Runtime state and gitignore cleanup are
    appended last.
    """
    targets = uninstall_targets(root, package_root, scope)
    from .state import owned_path, read_state, state_path
    state = read_state(root, scope)
    has_inventory = state is not None
    owned_files = set(state["files"]) if state else set()
    owns_dsh = bool(state and "deepseek-harness" in state["adapters"])
    native_manifest = (harness.profile_payload_path(root) / "package.json").relative_to(root).as_posix()
    owns_native_dsh = bool(owns_dsh and scope == "global" and state["automatic"]
                           and native_manifest in owned_files)
    operations: list[Operation] = []

    def _tree_owned(destination: Path) -> bool:
        prefix = destination.relative_to(root).as_posix().rstrip("/") + "/"
        return any(path.startswith(prefix) for path in owned_files)

    if owns_native_dsh:
        operations.append(Operation("delete_dsh_manifest", harness.manifest_path(root),
                                    content=json.dumps({"name": harness.BUNDLE_NAME,
                                                        "spec": harness.DEPENDENCY_SPEC}).encode("utf-8"),
                                    label="DeepSeek Harness native bundle registration"))
    managed_shared_paths = set()
    if state and state["automatic"]:
        adapters = set(state["adapters"])
        managed_shared_paths.update(destination for logical, (_, destination, _) in targets.items()
                                    if logical in _BLOCK_LOGICAL and logical.removesuffix("-block") in adapters)
        if "cursor" in adapters and scope == "project":
            managed_shared_paths.add(root / ".cursor/hooks.json")
        if "gemini" in adapters:
            managed_shared_paths.add(root / ".gemini/settings.json")
        if "opencode" in adapters:
            base = root / (".opencode" if scope == "project" else ".config/opencode")
            managed_shared_paths.update((base / "tui.json", base / "opencode.json"))
        if adapters.intersection({"cursor", "gemini"}):
            managed_shared_paths.add(root / ".gitignore")
    for logical, (source, destination, strategy) in targets.items():
        dsh_entry = logical in _DSH_LOGICAL or logical in {"dsh-plugin-skill", "dsh-profile-plugin-skill", "dsh-overlay"}
        if dsh_entry:
            relative = destination.relative_to(root).as_posix()
            owned = relative in owned_files if logical == "dsh-overlay" else _tree_owned(destination)
            if not owns_dsh or not owned:
                continue
        if strategy == "block":
            # Managed blocks are delimited by our markers; only our region goes.
            operations.append(Operation("delete_block", destination, source=source, label=logical))
        elif strategy == "config":
            if has_inventory:
                # Config files are created only by automatic installs; the
                # adapter-namespaced file appears only with OpenCode. Skip the
                # field cleanup when that adapter was never part of the install.
                installed = bool(state["automatic"]) and (
                    logical == "shared-config" or "opencode" in state["adapters"])
                if not installed:
                    continue
            # Field-scoped: user keys in the same namespaced files survive.
            operations.append(Operation("delete_json_fields", destination, source=source, label=logical,
                                        params={"fields": list(_CONFIG_FIELDS)}))
        elif strategy == "dir":
            if logical == "opencode-tui-plugin":
                if has_inventory and not _tree_owned(destination):
                    continue
                tui_config = root / (".opencode/tui.json" if scope == "project" else ".config/opencode/tui.json")
                operations.append(Operation("delete_json_plugin_specs", tui_config, label="opencode-tui-registration",
                                            params={"specs": [_TUI_PLUGIN_SPEC], **({} if has_inventory else {
                                                "owner_directory": destination, "owner_name": _TUI_PLUGIN_NAME,
                                            })}))
                # The TUI target is a whole user-shared directory, so its owned
                # plugin is only removed when the ownership marker establishes it.
                if not has_inventory:
                    operations.append(Operation("delete_tree_if_matches", destination, source=source, label=logical,
                                                params={"owner_name": _TUI_PLUGIN_NAME}))
                continue
            if logical == "opencode-plugin":
                if has_inventory and not _tree_owned(destination):
                    continue
                opencode_config = root / (".opencode/opencode.json" if scope == "project" else ".config/opencode/opencode.json")
                operations.append(Operation("delete_json_plugin_specs", opencode_config,
                                            source=None if has_inventory else source / "index.ts",
                                            label="opencode-server-registration", params={"specs": [_SERVER_PLUGIN_SPEC]}))
            params: dict = {}
            if logical in {"shared-skills", "claude-skills", "dsh-skills", "dsh-plugin-skill", "dsh-profile-plugin-skill"}:
                # Only the package-owned `prompt-optimizer` subtree of a shared root.
                params["include"] = ["prompt-optimizer"]
            elif logical == "opencode-commands":
                params["include"] = ["prompt.md", "prompt-only.md", "prompt-optimizer.md"]
            if has_inventory:
                if not dsh_entry:
                    # Recorded files are removed individually below. A single
                    # inventory entry doesn't confer ownership of its neighbors.
                    continue
                params["remove_unlisted"] = True
            # Without an inventory only byte-identical package files are evidence.
            operations.append(Operation("delete_tree_if_matches", destination, source=source, label=logical, params=params))
        else:
            relative = destination.relative_to(root).as_posix()
            if relative in owned_files:
                # Tracked artifact: remove even when the user edited it.
                operations.append(Operation("delete_owned_file", destination, source=source, label=logical))
            elif not has_inventory:
                # Legacy install without inventory: byte equality is the only
                # positive evidence; a same-named foreign file is preserved.
                operations.append(Operation("delete_file_if_matches", destination, source=source, label=logical))
    if scope == "project":
        operations.append(Operation("delete_json_hooks", root / ".cursor/hooks.json", label="cursor-hooks",
                                    params={"events": ["beforeSubmitPrompt"]}))
    operations.append(Operation("delete_json_hooks", root / ".gemini/settings.json", label="gemini-hooks",
                                params={"events": ["BeforeAgent", "BeforeModel"]}))
    operations.append(Operation("delete_block", root / ".gitignore", label="runtime ignores",
                                params={"start": "# prompt-optimizer:runtime:start", "end": "# prompt-optimizer:runtime:end"}))
    # Backups of shared files belong to the corresponding managed integration.
    backup_paths = {operation.path for operation in operations if state and (
        operation.kind == "delete_json_fields" or operation.path in managed_shared_paths
    )}
    for path in sorted(backup_paths):
        operations.append(Operation("delete_owned_file", path.with_name(path.name + ".prompt-optimizer.bak"), label="installer backup"))
    for runtime in (
        root / ".cursor/.prompt-optimizer-runtime.json",
        root / ".cursor/.prompt-optimizer-session-state.json",
        root / ".gemini/.prompt-optimizer-model-state.json",
        root / ".gemini/.prompt-optimizer-session-state.json",
    ):
        operations.append(Operation("delete_owned_file", runtime, label="runtime state"))
    if state:
        for relative in state.get("created_configs", []):
            operations.append(Operation("delete_json_scaffold", root / relative, label="installer-created configuration"))
        for relative in state["files"]:
            path = owned_path(root, scope, relative)
            operations.extend((Operation("delete_owned_file", path, label="recorded package file"),
                               Operation("delete_owned_file", path.with_name(path.name + ".prompt-optimizer.bak"), label="recorded backup")))
    for runtime in (root / ".cursor/.prompt-optimizer-runtime.json", root / ".cursor/.prompt-optimizer-session-state.json",
                    root / ".gemini/.prompt-optimizer-model-state.json", root / ".gemini/.prompt-optimizer-session-state.json"):
        operations.append(Operation("delete_owned_file", runtime.with_name(runtime.name + ".lock"), label="runtime lock"))
    metadata = state_path(root, scope)
    operations.extend((Operation("delete_owned_file", metadata, label="installation metadata"),
                       Operation("delete_owned_file", metadata.with_name(metadata.name + ".prompt-optimizer.bak"), label="metadata backup")))
    directories: set[Path] = set()
    for operation in operations:
        parent = operation.path.parent
        while parent != root and root in parent.parents:
            directories.add(parent)
            parent = parent.parent
    operations.extend(Operation("prune_empty", path, label="empty installation directory")
                      for path in sorted(directories, key=lambda p: len(p.parts), reverse=True))
    return InstallPlan(tuple(operations))


@dataclass(frozen=True)
class Diagnosis:
    found: int
    errors: tuple[str, ...]
    status: Literal["healthy", "not-installed", "invalid"]


def diagnose(root: Path, package_root: Path, scope: str) -> Diagnosis:
    """Perform a read-only inspection of managed config and markdown blocks."""
    errors: list[str] = []
    found = 0
    config_paths = [destination for _, destination, strategy in uninstall_targets(root, package_root, scope).values() if strategy == "config"]
    for path in config_paths:
        if not path.exists():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("configuration root must be a JSON object")
            behavior = value.get("behavior", "auto")
            if behavior not in {"auto", "preview", "off"}:
                raise ValueError(f"invalid behavior: {behavior}")
            found += 1
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            errors.append(f"invalid config {path}: {exc}")
    for _, destination, strategy in uninstall_targets(root, package_root, scope).values():
        if strategy != "block" or not destination.exists():
            continue
        try:
            text = destination.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            errors.append(f"unreadable managed block {destination}: {exc}")
            continue
        has_start = "<!-- prompt-optimizer:auto:start -->" in text
        has_end = "<!-- prompt-optimizer:auto:end -->" in text
        if has_start != has_end:
            errors.append(f"incomplete managed block: {destination}")
        elif has_start:
            found += 1
    status: Literal["healthy", "not-installed", "invalid"]
    if errors:
        status = "invalid"
    elif found:
        status = "healthy"
    else:
        status = "not-installed"
    return Diagnosis(found=found, errors=tuple(errors), status=status)
