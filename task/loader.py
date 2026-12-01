"""Loader for plain-Python Task files from `task/presets/` and `usr/task/`."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, List, Optional

from task.runtime import MaterialConstraints, TaskCycleSpec, TaskSession


@dataclass
class TaskEntry:
    """Loaded plain-Python Task definition."""

    key: str
    name: str
    description: str
    source_kind: str  # "preset" | "usr"
    file_path: Path
    source_code: str
    scenario_id: str = "hydrolysis"
    starter_template: str = "hydrolysis"
    constraints: MaterialConstraints = field(default_factory=MaterialConstraints)
    cycles: List[TaskCycleSpec] = field(default_factory=list)
    setup_initial_fn: Optional[Callable[[Any], None]] = None
    net_api_blacklist: Optional[str] = None
    net_api_mode: Optional[str] = None
    error: Optional[str] = None

    @property
    def is_valid(self) -> bool:
        return len(self.cycles) > 0 and self.error is None

    def create_session(self, engine, instruments, testbed_runner) -> TaskSession:
        if not self.is_valid:
            raise ValueError(f"Cannot start invalid task '{self.name}': {self.error}")
        return TaskSession(
            task_name=self.name,
            description=self.description,
            constraints=self.constraints,
            cycles=self.cycles,
            setup_initial_fn=self.setup_initial_fn,
            engine=engine,
            instruments=instruments,
            testbed_runner=testbed_runner,
            starter_template=self.starter_template,
            scenario_id=self.scenario_id,
        )


def get_task_presets_dir(project_root: Optional[Path] = None) -> Path:
    root = project_root if project_root is not None else Path(__file__).resolve().parent.parent
    return root / "task" / "presets"


def get_usr_task_dir(project_root: Optional[Path] = None) -> Path:
    root = project_root if project_root is not None else Path(__file__).resolve().parent.parent
    return root / "usr" / "task"


def load_task_file(file_path: Path, source_kind: str = "preset") -> TaskEntry:
    """Load a plain-Python Task file defining constraints, initial ops, and cycles."""
    prefix = "[task/preset]" if source_kind == "preset" else "[usr/task]"
    try:
        source_code = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        return TaskEntry(
            key=f"{source_kind}::{file_path.name}",
            name=f"{prefix} {file_path.name} [READ ERROR]",
            description="",
            source_kind=source_kind,
            file_path=file_path,
            source_code="",
            error=str(exc),
        )

    try:
        mod_name = f"proteinlab_task_{source_kind}_{file_path.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot create module spec for {file_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        meta = getattr(module, "TASK_META", {}) or {}
        raw_constraints = getattr(module, "MATERIAL_CONSTRAINTS", {}) or {}
        raw_cycles = getattr(module, "CYCLES", None)
        setup_fn = getattr(module, "setup_initial_conditions", None)

        if not isinstance(raw_cycles, (list, tuple)) or len(raw_cycles) == 0:
            raise ValueError("Task Python file must define non-empty list `CYCLES`.")
        if setup_fn is not None and not callable(setup_fn):
            raise TypeError("`setup_initial_conditions` must be callable(ops).")

        cycles: List[TaskCycleSpec] = []
        for idx, item in enumerate(raw_cycles, start=1):
            if isinstance(item, dict):
                tb = str(item.get("testbed", "")).strip()
                cname = str(item.get("name", f"Cycle {idx}")).strip()
            elif isinstance(item, str):
                tb = item.strip()
                cname = f"Cycle {idx}"
            else:
                raise TypeError(f"CYCLES[{idx - 1}] must be a dict or testbed string.")
            if not tb:
                raise ValueError(f"CYCLES[{idx - 1}] is missing 'testbed'.")
            cycles.append(TaskCycleSpec(name=cname, testbed=tb))

        constraints = MaterialConstraints.from_dict(raw_constraints)
        display_name = str(meta.get("name", file_path.stem))
        desc = str(meta.get("description", ""))
        scenario_id = str(meta.get("scenario_id", "hydrolysis"))
        starter = str(meta.get("starter_template", scenario_id))
        net_bl = getattr(module, "NET_API_BLACKLIST", None) or meta.get("net_api_blacklist")
        net_mode = getattr(module, "NET_API_MODE", None) or meta.get("net_api_mode")

        return TaskEntry(
            key=f"{source_kind}::{file_path.name}",
            name=f"{prefix} {display_name}",
            description=desc,
            source_kind=source_kind,
            file_path=file_path,
            source_code=source_code,
            scenario_id=scenario_id,
            starter_template=starter,
            constraints=constraints,
            cycles=cycles,
            setup_initial_fn=setup_fn,
            net_api_blacklist=str(net_bl) if net_bl else None,
            net_api_mode=str(net_mode) if net_mode else None,
        )
    except Exception as exc:
        return TaskEntry(
            key=f"{source_kind}::{file_path.name}",
            name=f"{prefix} {file_path.name} [INVALID]",
            description="",
            source_kind=source_kind,
            file_path=file_path,
            source_code=source_code,
            error=f"{type(exc).__name__}: {exc}",
        )


def scan_tasks(
    project_root: Optional[Path] = None,
    include_usr: bool = True,
    create_usr_dir: bool = True,
) -> List[TaskEntry]:
    """Discover all preset Tasks in `task/presets/` and custom ones in `usr/task/`."""
    entries: List[TaskEntry] = []

    presets_dir = get_task_presets_dir(project_root)
    if presets_dir.is_dir():
        for py_file in sorted(presets_dir.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            entries.append(load_task_file(py_file, source_kind="preset"))

    if include_usr:
        usr_dir = get_usr_task_dir(project_root)
        if create_usr_dir and not usr_dir.exists():
            usr_dir.mkdir(parents=True, exist_ok=True)
        if usr_dir.is_dir():
            for py_file in sorted(usr_dir.glob("*.py")):
                if py_file.name.startswith("_"):
                    continue
                entries.append(load_task_file(py_file, source_kind="usr"))

    return entries


def save_usr_task(
    filename: str,
    source_code: str,
    project_root: Optional[Path] = None,
) -> Path:
    """Save a generated/custom Task Python file into `usr/task/` and verify it loads."""
    usr_dir = get_usr_task_dir(project_root)
    usr_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    if not safe_name.endswith(".py"):
        safe_name += ".py"
    target = usr_dir / safe_name
    target.write_text(source_code, encoding="utf-8")
    entry = load_task_file(target, source_kind="usr")
    if not entry.is_valid:
        raise ValueError(f"Saved task failed validation: {entry.error}")
    return target
