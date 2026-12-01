"""Privilege mode & Python blacklist manager for ProteinLab Network API.

- `privileged` mode: skips ALL checks (full unrestricted access).
- `user` mode: loads a Python blacklist module from `net_api/black_list/` or
  `usr/net_api/black_list/` (selectable directly or by the active Task).
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set


class NetAPIPermissionError(PermissionError):
    """Raised when a user-mode request is blocked by the active Python blacklist."""


@dataclass
class BlacklistPolicy:
    name: str
    description: str
    file_path: Path
    blocked_actions: Set[str] = field(default_factory=set)
    blocked_paths: List[str] = field(default_factory=list)
    blocked_patterns: List[str] = field(default_factory=list)
    check_fn: Optional[Callable[[str, Dict[str, Any], Dict[str, Any]], Optional[str]]] = None


class SecurityManager:
    """Thread-guarded privilege mode & dynamic Python blacklist enforcer."""

    VALID_MODES = ("user", "privileged")

    def __init__(
        self,
        project_root: Optional[Path] = None,
        mode: str = "user",
        blacklist_name: str = "default_user_blacklist",
    ) -> None:
        self.project_root = (
            project_root if project_root is not None else Path(__file__).resolve().parent.parent
        )
        self.mode = mode if mode in self.VALID_MODES else "user"
        self.policy: Optional[BlacklistPolicy] = None
        self.set_blacklist(blacklist_name)

    def get_builtin_dir(self) -> Path:
        return self.project_root / "net_api" / "black_list"

    def get_usr_dir(self) -> Path:
        return self.project_root / "usr" / "net_api" / "black_list"

    def list_blacklists(self) -> List[Dict[str, str]]:
        items: List[Dict[str, str]] = []
        for kind, folder in (("builtin", self.get_builtin_dir()), ("usr", self.get_usr_dir())):
            if not folder.is_dir():
                continue
            for py in sorted(folder.glob("*.py")):
                if py.name.startswith("_"):
                    continue
                items.append({"name": py.stem, "source": kind, "path": str(py)})
        return items

    def _find_blacklist_file(self, name_or_path: str) -> Path:
        cleaned = name_or_path.strip()
        cand = Path(cleaned)
        if cand.is_file():
            return cand

        stem = cleaned[:-3] if cleaned.endswith(".py") else cleaned
        # Priority: usr/net_api/black_list first, then net_api/black_list
        for folder in (self.get_usr_dir(), self.get_builtin_dir()):
            target = folder / f"{stem}.py"
            if target.is_file():
                return target
        raise FileNotFoundError(
            f"Blacklist Python file '{name_or_path}' not found in usr/net_api/black_list or net_api/black_list."
        )

    def load_blacklist_policy(self, name_or_path: str) -> BlacklistPolicy:
        file_path = self._find_blacklist_file(name_or_path)
        mod_name = f"proteinlab_blacklist_{file_path.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load blacklist module from {file_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        meta = getattr(module, "BLACKLIST_META", {}) or {}
        blocked_actions = {str(a).strip().lower() for a in (getattr(module, "BLOCKED_ACTIONS", set()) or ())}
        blocked_paths = [str(p).strip() for p in (getattr(module, "BLOCKED_PATHS", []) or ())]
        blocked_patterns = [str(p) for p in (getattr(module, "BLOCKED_PATTERNS", []) or ())]
        check_fn = getattr(module, "check_request", None)
        return BlacklistPolicy(
            name=str(meta.get("name", file_path.stem)),
            description=str(meta.get("description", "")),
            file_path=file_path,
            blocked_actions=blocked_actions,
            blocked_paths=blocked_paths,
            blocked_patterns=blocked_patterns,
            check_fn=check_fn if callable(check_fn) else None,
        )

    def set_mode(self, mode: str) -> str:
        m = mode.strip().lower()
        if m not in self.VALID_MODES:
            raise ValueError(f"Invalid mode '{mode}'. Must be 'user' or 'privileged'.")
        self.mode = m
        return self.mode

    def set_blacklist(self, name_or_path: str) -> BlacklistPolicy:
        self.policy = self.load_blacklist_policy(name_or_path)
        return self.policy

    def check(self, action: str, params: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> None:
        """Enforce security policy. In `privileged` mode, performs NO checks at all."""
        if self.mode == "privileged":
            return

        if self.policy is None:
            return

        act_low = action.strip().lower()
        if act_low in self.policy.blocked_actions:
            raise NetAPIPermissionError(
                f"User mode blocked action '{action}' (blacklist={self.policy.name})."
            )

        # Check path parameters against blocked paths
        for key in ("path", "target_path", "file", "filename"):
            val = params.get(key)
            if isinstance(val, str):
                norm = val.replace("\\", "/").lstrip("/")
                for bp in self.policy.blocked_paths:
                    bp_norm = bp.replace("\\", "/").lstrip("/")
                    if bp_norm and (norm.startswith(bp_norm) or f"/{bp_norm}" in f"/{norm}"):
                        raise NetAPIPermissionError(
                            f"User mode blocked path '{val}' matching '{bp}' (blacklist={self.policy.name})."
                        )

        # Check string payloads against blocked patterns
        if self.policy.blocked_patterns:
            for val in params.values():
                if isinstance(val, str):
                    for pat in self.policy.blocked_patterns:
                        if pat in val:
                            raise NetAPIPermissionError(
                                f"User mode blocked forbidden pattern '{pat}' (blacklist={self.policy.name})."
                            )

        if self.policy.check_fn is not None:
            err = self.policy.check_fn(act_low, params, context or {})
            if err:
                raise NetAPIPermissionError(str(err))
