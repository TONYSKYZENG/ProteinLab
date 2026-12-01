"""Safe scanner for user-defined Python design classes stored in `usr/`.

The `usr/` directory is git-ignored so researchers/testers can store local
custom `SupramolecularAssembly` classes. When scanning is permitted by the
engine (`allow_usr_scan=True`), every `usr/*.py` file is validated exclusively
through the AST static whitelist (`parse_assembly_code`) — arbitrary code is
NEVER imported or executed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from core.sandbox_parser import (
    SandboxSecurityError,
    SandboxValidationError,
    parse_assembly_code,
)
from core.schema import AssemblyConfig


@dataclass
class UserDesignEntry:
    """Metadata and parsed result for a user-supplied Python file in `usr/`."""

    file_path: Path
    display_name: str
    source_code: str
    config: Optional[AssemblyConfig] = None
    error: Optional[str] = None

    @property
    def is_valid(self) -> bool:
        return self.config is not None and self.error is None


def get_usr_directory(project_root: Optional[Path] = None) -> Path:
    """Return the path to the git-ignored `usr/` directory."""
    root = project_root if project_root is not None else Path(__file__).resolve().parent.parent
    return root / "usr"


def scan_usr_designs(
    project_root: Optional[Path] = None,
    allow_scan: bool = True,
    create_if_missing: bool = True,
) -> List[UserDesignEntry]:
    """Scan `usr/*.py` files via AST sandbox when permitted by the engine."""
    if not allow_scan:
        return []

    usr_dir = get_usr_directory(project_root)
    if create_if_missing and not usr_dir.exists():
        usr_dir.mkdir(parents=True, exist_ok=True)

    if not usr_dir.is_dir():
        return []

    entries: List[UserDesignEntry] = []
    for py_file in sorted(usr_dir.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        try:
            source = py_file.read_text(encoding="utf-8")
        except OSError as exc:
            entries.append(
                UserDesignEntry(
                    file_path=py_file,
                    display_name=f"[usr] {py_file.name} (read error)",
                    source_code="",
                    error=str(exc),
                )
            )
            continue

        try:
            cfg = parse_assembly_code(source, source_label=str(py_file))
            entries.append(
                UserDesignEntry(
                    file_path=py_file,
                    display_name=f"[usr] {cfg.name} ({py_file.name})",
                    source_code=source,
                    config=cfg,
                )
            )
        except (SandboxSecurityError, SandboxValidationError) as exc:
            entries.append(
                UserDesignEntry(
                    file_path=py_file,
                    display_name=f"[usr] {py_file.name} [INVALID]",
                    source_code=source,
                    error=str(exc),
                )
            )
    return entries


def save_usr_design(
    filename: str,
    source_code: str,
    project_root: Optional[Path] = None,
) -> Path:
    """Validate via AST sandbox and save a custom design file into `usr/`."""
    # Validate before writing to ensure safe declarative code
    parse_assembly_code(source_code, source_label=filename)
    usr_dir = get_usr_directory(project_root)
    usr_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    if not safe_name.endswith(".py"):
        safe_name += ".py"
    target = usr_dir / safe_name
    target.write_text(source_code, encoding="utf-8")
    return target
