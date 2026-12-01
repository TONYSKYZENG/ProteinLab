"""Task subsystem runtime: MaterialConstraints, multi-cycle TaskSession, & state carry-over.

Implements:
- Material constraint enforcement on protein synthesis & free-interaction lab ops.
- Initial condition setup via unified `core.lab_ops.LabOperations`.
- Multi-cycle Free-Interaction <-> Testbed loop where each cycle specifies its own Testbed.
- Free-interaction editing of all core lab ops + revert-to-initial + automatic
  persistence of the pre-testbed environment state across cycles.
- Collection of per-cycle Testbed PASS/FAIL verdicts and structured diagnostics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.instruments import InstrumentSuite
from core.lab_ops import ChamberSnapshot, LabOperations, ReactionChamber
from core.molecules import resolve_molecule
from core.physics_engine import ProteinPhysicsEngine
from core.schema import AssemblyConfig
from testbed.loader import TestbedEntry, scan_testbeds
from testbed.runtime import JudgeCheckRecord, TestbedRunResult, TestbedRunner


class MaterialConstraintViolationError(ValueError):
    """Raised when a design or operation violates the active Task's material constraints."""


class TaskLifecycleError(RuntimeError):
    """Raised when an invalid Task cycle transition is attempted."""


@dataclass(frozen=True)
class MaterialConstraints:
    """Declarative material & resource bounds defined at the start of a Task."""

    max_batches: int = 5
    aliquots_per_batch: int = 5
    allowed_elements: Optional[Tuple[str, ...]] = None
    forbidden_elements: Tuple[str, ...] = ()
    max_domains: int = 6
    max_clusters: int = 4
    max_sequence_length: int = 300
    allowed_molecules: Optional[Tuple[str, ...]] = None
    max_particle_dose: Optional[float] = None
    max_ray_dose: Optional[float] = None

    @classmethod
    def from_dict(cls, raw: Optional[Dict[str, Any]]) -> "MaterialConstraints":
        data = dict(raw or {})
        allowed_el = data.get("allowed_elements")
        forbid_el = data.get("forbidden_elements") or ()
        allowed_mol = data.get("allowed_molecules")
        return cls(
            max_batches=max(1, int(data.get("max_batches", 5))),
            aliquots_per_batch=max(1, min(12, int(data.get("aliquots_per_batch", 5)))),
            allowed_elements=tuple(str(x) for x in allowed_el) if allowed_el else None,
            forbidden_elements=tuple(str(x) for x in forbid_el),
            max_domains=max(1, int(data.get("max_domains", 6))),
            max_clusters=max(1, int(data.get("max_clusters", 4))),
            max_sequence_length=max(8, int(data.get("max_sequence_length", 300))),
            allowed_molecules=tuple(str(x) for x in allowed_mol) if allowed_mol else None,
            max_particle_dose=None if data.get("max_particle_dose") is None else float(data["max_particle_dose"]),
            max_ray_dose=None if data.get("max_ray_dose") is None else float(data["max_ray_dose"]),
        )

    def validate_assembly(self, config: AssemblyConfig) -> None:
        """Enforce task material constraints before synthesizing a protein assembly."""
        if len(config.domains) > self.max_domains:
            raise MaterialConstraintViolationError(
                f"物料约束违反：多肽结构域数量 ({len(config.domains)}) 超过本任务上限 ({self.max_domains})。"
            )
        if len(config.clusters) > self.max_clusters:
            raise MaterialConstraintViolationError(
                f"物料约束违反：金属簇数量 ({len(config.clusters)}) 超过本任务上限 ({self.max_clusters})。"
            )
        for dom in config.domains:
            if len(dom.sequence) > self.max_sequence_length:
                raise MaterialConstraintViolationError(
                    f"物料约束违反：结构域 '{dom.name}' 长度 ({len(dom.sequence)} aa) 超过本任务上限 ({self.max_sequence_length} aa)。"
                )
        for cl in config.clusters:
            for el in cl.elements:
                if el in self.forbidden_elements:
                    raise MaterialConstraintViolationError(
                        f"物料约束违反：金属簇 '{cl.name}' 使用了本任务禁用元素 '{el}' (禁用列表: {list(self.forbidden_elements)})。"
                    )
                if self.allowed_elements is not None and el not in self.allowed_elements:
                    raise MaterialConstraintViolationError(
                        f"物料约束违反：金属簇 '{cl.name}' 使用了未授权元素 '{el}' (仅允许: {list(self.allowed_elements)})。"
                    )

    def validate_lab_op(self, kind: str, payload: Dict[str, Any]) -> None:
        """Enforce task material constraints on free-interaction lab operations."""
        if kind == "place_molecule" and self.allowed_molecules is not None:
            spec = resolve_molecule(payload["molecule"])
            allowed_lower = {m.lower() for m in self.allowed_molecules}
            if spec.name.lower() not in allowed_lower and spec.formula.lower() not in allowed_lower:
                raise MaterialConstraintViolationError(
                    f"物料约束违反：本任务仅允许投放分子 {list(self.allowed_molecules)}，禁止投放 '{spec.name}'。"
                )
        if kind == "particle_source" and self.max_particle_dose is not None:
            if float(payload["dose"]) > self.max_particle_dose:
                raise MaterialConstraintViolationError(
                    f"物料约束违反：粒子源剂量 ({payload['dose']}) 超过任务上限 ({self.max_particle_dose})。"
                )
        if kind == "ray_source" and self.max_ray_dose is not None:
            if float(payload["dose"]) > self.max_ray_dose:
                raise MaterialConstraintViolationError(
                    f"物料约束违反：射线源剂量 ({payload['dose']}) 超过任务上限 ({self.max_ray_dose})。"
                )

    def summary_text(self) -> str:
        parts = [f"批次≤{self.max_batches}", f"结构域≤{self.max_domains}", f"簇≤{self.max_clusters}"]
        if self.allowed_elements is not None:
            parts.append(f"允许元素={','.join(self.allowed_elements)}")
        if self.forbidden_elements:
            parts.append(f"禁用元素={','.join(self.forbidden_elements)}")
        if self.allowed_molecules is not None:
            parts.append(f"允许分子={','.join(self.allowed_molecules)}")
        if self.max_particle_dose is not None:
            parts.append(f"粒子剂量≤{self.max_particle_dose}")
        if self.max_ray_dose is not None:
            parts.append(f"射线剂量≤{self.max_ray_dose}")
        return " | ".join(parts)


@dataclass(frozen=True)
class TaskCycleSpec:
    """One Free-Interaction -> Testbed cycle inside a Task."""

    name: str
    testbed: str  # e.g., "preset::preset_hydrolysis_stress.py", "usr::my_tb.py", or filename


@dataclass
class TaskCycleRecord:
    """Collected verdict and telemetry from one completed Task cycle."""

    cycle_index: int  # 1-based
    cycle_name: str
    testbed_ref: str
    testbed_name: str
    aliquot_id: str
    assembly_name: str
    passed: bool
    disintegrated: bool
    deformed: bool
    final_rmsd_angstrom: float
    pre_testbed_env: Dict[str, Any]
    molecule_concentrations: Dict[str, float] = field(default_factory=dict)
    judge_checks: List[JudgeCheckRecord] = field(default_factory=list)
    raw_result: Optional[TestbedRunResult] = None


class TaskSession:
    """Stateful controller for a multi-cycle Task with environment carry-over & revert."""

    def __init__(
        self,
        *,
        task_name: str,
        description: str,
        constraints: MaterialConstraints,
        cycles: List[TaskCycleSpec],
        setup_initial_fn: Optional[Callable[[LabOperations], None]],
        engine: ProteinPhysicsEngine,
        instruments: InstrumentSuite,
        testbed_runner: TestbedRunner,
        starter_template: str = "hydrolysis",
        scenario_id: str = "hydrolysis",
    ) -> None:
        if not cycles:
            raise ValueError("Task must define at least one cycle in CYCLES.")

        self.task_name = task_name
        self.description = description
        self.constraints = constraints
        self.cycles = list(cycles)
        self.starter_template = starter_template
        self.scenario_id = scenario_id
        self._engine = engine
        self._instruments = instruments
        self._testbed_runner = testbed_runner

        # Configure engine budget according to Task material constraints
        self._engine.max_batches = self.constraints.max_batches
        self._engine.reset_experiment_budget()

        # Build initial chamber state via unified core LabOperations
        self._chamber = ReactionChamber(engine=None, aliquot=None, temp_c=25.0, ph=7.4)
        self._free_ops = LabOperations(
            chamber=self._chamber,
            instruments=self._instruments,
            validator=self.constraints.validate_lab_op,
        )
        if setup_initial_fn is not None:
            setup_initial_fn(self._free_ops)

        # Save immutable baseline snapshot for revert-to-initial (Requirement #5)
        self._initial_env_snapshot: ChamberSnapshot = self._chamber.snapshot()

        # Cycle tracking & collected results (Requirements #4 & #6)
        self.current_cycle_index: int = 0
        self.cycle_records: List[TaskCycleRecord] = []

    @property
    def total_cycles(self) -> int:
        return len(self.cycles)

    @property
    def is_completed(self) -> bool:
        return self.current_cycle_index >= len(self.cycles)

    @property
    def current_cycle(self) -> Optional[TaskCycleSpec]:
        if self.is_completed:
            return None
        return self.cycles[self.current_cycle_index]

    def get_environment_summary(self) -> Dict[str, Any]:
        return {
            "temp_c": round(self._chamber.temp_c, 2),
            "ph": round(self._chamber.ph, 2),
            "molecules": self._chamber.total_concentrations(),
            "ops_count": len(self._chamber.ops_log),
        }

    def get_free_ops(self, aliquot_id: Optional[str] = None) -> LabOperations:
        """Return unified `core.lab_ops.LabOperations` for free-interaction environment editing.

        If `aliquot_id` is supplied (and unlocked/active), live stimuli act on that
        aliquot in addition to updating the persistent chamber environment state.
        """
        if aliquot_id:
            alq = self._engine._get_aliquot(aliquot_id)
            self._chamber.engine = self._engine
            self._chamber.bind_aliquot(alq)
        else:
            self._chamber.engine = None
            self._chamber.bind_aliquot(None)
        return self._free_ops

    def revert_to_initial_conditions(self) -> ChamberSnapshot:
        """Restore the free-interaction chamber back to the Task's initial conditions."""
        self._chamber.engine = None
        self._chamber.bind_aliquot(None)
        self._chamber.restore(self._initial_env_snapshot)
        return self._chamber.snapshot()

    def synthesize_assembly(self, config: AssemblyConfig) -> List[str]:
        """Validate against Task material constraints, then synthesize a batch."""
        self.constraints.validate_assembly(config)
        return self._instruments.synthesize_batch(
            config, num_aliquots=self.constraints.aliquots_per_batch
        )

    @staticmethod
    def resolve_testbed_entry(testbed_ref: str) -> TestbedEntry:
        """Resolve a cycle's testbed reference across `testbed/presets/` and `usr/testbed/`."""
        entries = scan_testbeds(include_usr=True, create_usr_dir=True)
        ref = testbed_ref.strip()
        # 1) Exact key match (e.g. "preset::preset_hydrolysis_stress.py" or "usr::foo.py")
        for e in entries:
            if e.key == ref and e.is_valid:
                return e
        # 2) Filename / stem match
        for e in entries:
            if e.is_valid and (e.file_path.name == ref or e.file_path.stem == ref):
                return e
        raise TaskLifecycleError(
            f"无法定位周期指定的 Testbed '{testbed_ref}'（已扫描 testbed/presets/ 与 usr/testbed/）。"
        )

    def submit_current_cycle(self, aliquot_id: str) -> TaskCycleRecord:
        """Submit the active product into the current cycle's Testbed and advance cycle."""
        if self.is_completed or self.current_cycle is None:
            raise TaskLifecycleError(
                f"任务 '{self.task_name}' 的全部 {self.total_cycles} 个周期均已完成。"
            )

        cycle_spec = self.current_cycle
        tb_entry = self.resolve_testbed_entry(cycle_spec.testbed)

        # Snapshot pre-testbed free-interaction environment (Requirement #5:
        # carried into this Testbed AND preserved untouched for the next cycle!)
        pre_testbed_snapshot = self._chamber.snapshot()
        pre_env_summary = {
            "temp_c": round(pre_testbed_snapshot.temp_c, 2),
            "ph": round(pre_testbed_snapshot.ph, 2),
            "molecules": pre_testbed_snapshot.molecule_summary(),
        }

        result = self._testbed_runner.run(
            aliquot_id=aliquot_id,
            testbed_fn=tb_entry.run_fn,
            testbed_name=tb_entry.name,
            testbed_path=str(tb_entry.file_path),
            initial_chamber_snapshot=pre_testbed_snapshot,
        )

        # Preserve pre-testbed free-interaction environment for the next cycle (unbind locked protein)
        self._chamber.engine = None
        self._chamber.bind_aliquot(None)
        self._chamber.restore(pre_testbed_snapshot)

        record = TaskCycleRecord(
            cycle_index=self.current_cycle_index + 1,
            cycle_name=cycle_spec.name,
            testbed_ref=cycle_spec.testbed,
            testbed_name=tb_entry.name,
            aliquot_id=aliquot_id,
            assembly_name=result.assembly_name,
            passed=result.passed,
            disintegrated=result.disintegrated,
            deformed=result.deformed,
            final_rmsd_angstrom=result.final_rmsd_angstrom,
            pre_testbed_env=pre_env_summary,
            molecule_concentrations=dict(result.molecule_concentrations),
            judge_checks=list(result.judge_checks),
            raw_result=result,
        )
        self.cycle_records.append(record)
        self.current_cycle_index += 1
        return record

    def get_collected_results(self) -> List[TaskCycleRecord]:
        return list(self.cycle_records)

    def get_summary(self) -> Dict[str, Any]:
        passed_cnt = sum(1 for r in self.cycle_records if r.passed)
        failed_cnt = sum(1 for r in self.cycle_records if not r.passed)
        return {
            "task_name": self.task_name,
            "completed_cycles": len(self.cycle_records),
            "total_cycles": self.total_cycles,
            "is_completed": self.is_completed,
            "passed_cycles": passed_cnt,
            "failed_cycles": failed_cnt,
            "all_passed": self.is_completed and failed_cnt == 0,
            "records": [
                {
                    "cycle": r.cycle_index,
                    "cycle_name": r.cycle_name,
                    "testbed": r.testbed_name,
                    "aliquot_id": r.aliquot_id,
                    "passed": r.passed,
                    "rmsd": r.final_rmsd_angstrom,
                    "disintegrated": r.disintegrated,
                    "deformed": r.deformed,
                    "pre_env": r.pre_testbed_env,
                }
                for r in self.cycle_records
            ],
        }
