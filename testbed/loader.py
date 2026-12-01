"""Loader for plain-Python Testbed files from `testbed/presets/` and `usr/testbed/`."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Optional


@dataclass
class TestbedEntry:
    """Loaded plain-Python Testbed definition."""

    key: str
    name: str
    description: str
    source_kind: str  # "preset" | "usr"
    file_path: Path
    source_code: str
    run_fn: Optional[Callable[[Any, Any], Any]] = None
    error: Optional[str] = None

    @property
    def is_valid(self) -> bool:
        return self.run_fn is not None and self.error is None


def get_presets_dir(project_root: Optional[Path] = None) -> Path:
    root = project_root if project_root is not None else Path(__file__).resolve().parent.parent
    return root / "testbed" / "presets"


def get_usr_testbed_dir(project_root: Optional[Path] = None) -> Path:
    root = project_root if project_root is not None else Path(__file__).resolve().parent.parent
    return root / "usr" / "testbed"


def load_testbed_file(file_path: Path, source_kind: str = "preset") -> TestbedEntry:
    """Load a plain Python Testbed file defining `run_testbed(actuator, judge)`."""
    prefix = "[preset]" if source_kind == "preset" else "[usr/testbed]"
    try:
        source_code = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        return TestbedEntry(
            key=f"{source_kind}::{file_path.name}",
            name=f"{prefix} {file_path.name} [READ ERROR]",
            description="",
            source_kind=source_kind,
            file_path=file_path,
            source_code="",
            error=str(exc),
        )

    try:
        mod_name = f"proteinlab_testbed_{source_kind}_{file_path.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot build module spec for {file_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        run_fn = getattr(module, "run_testbed", None)
        if not callable(run_fn):
            raise AttributeError("Testbed Python file must define callable `run_testbed(actuator, judge)`.")
        meta = getattr(module, "TESTBED_META", {}) or {}
        display_name = str(meta.get("name", file_path.stem))
        desc = str(meta.get("description", ""))
        return TestbedEntry(
            key=f"{source_kind}::{file_path.name}",
            name=f"{prefix} {display_name}",
            description=desc,
            source_kind=source_kind,
            file_path=file_path,
            source_code=source_code,
            run_fn=run_fn,
        )
    except Exception as exc:
        return TestbedEntry(
            key=f"{source_kind}::{file_path.name}",
            name=f"{prefix} {file_path.name} [INVALID]",
            description="",
            source_kind=source_kind,
            file_path=file_path,
            source_code=source_code,
            error=f"{type(exc).__name__}: {exc}",
        )


def scan_testbeds(
    project_root: Optional[Path] = None,
    include_usr: bool = True,
    create_usr_dir: bool = True,
) -> List[TestbedEntry]:
    """Discover all preset Testbeds in `testbed/presets/` and custom ones in `usr/testbed/`."""
    entries: List[TestbedEntry] = []

    presets_dir = get_presets_dir(project_root)
    if presets_dir.is_dir():
        for py_file in sorted(presets_dir.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            entries.append(load_testbed_file(py_file, source_kind="preset"))

    if include_usr:
        usr_dir = get_usr_testbed_dir(project_root)
        if create_usr_dir and not usr_dir.exists():
            usr_dir.mkdir(parents=True, exist_ok=True)
        if usr_dir.is_dir():
            for py_file in sorted(usr_dir.glob("*.py")):
                if py_file.name.startswith("_"):
                    continue
                entries.append(load_testbed_file(py_file, source_kind="usr"))

    return entries


def save_usr_testbed(
    filename: str,
    source_code: str,
    project_root: Optional[Path] = None,
) -> Path:
    """Save a generated/custom Testbed Python file into `usr/testbed/`."""
    usr_dir = get_usr_testbed_dir(project_root)
    usr_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    if not safe_name.endswith(".py"):
        safe_name += ".py"
    target = usr_dir / safe_name
    target.write_text(source_code, encoding="utf-8")
    # Validate loadability immediately
    entry = load_testbed_file(target, source_kind="usr")
    if not entry.is_valid:
        raise ValueError(f"Saved testbed failed validation: {entry.error}")
    return target
