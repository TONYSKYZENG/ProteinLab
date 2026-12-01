"""Testbed execution runtime delegating all chamber/stimulus ops to `core.lab_ops`.

Key guarantees:
1. Once an aliquot is submitted into a Testbed, it is permanently locked
   (`locked_in_testbed = True`) so external callers can no longer manipulate
   the protein directly.
2. `TestbedActuator` subclasses `core.lab_ops.LabOperations` — sharing the exact
   unified particle_source, ray_source, place_molecule, remove_molecule, set_ph,
   set_temperature, delay, and `parallel()` implementation.
3. `TestbedJudge` evaluates True/False predicates for disintegration,
   deformation, and exact/fuzzy molecule concentration comparisons.
4. On completion, emits a PASS/FAIL signal back to `ProteinPhysicsEngine`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from core.lab_ops import ChamberSnapshot, LabOperations, ReactionChamber
from core.molecules import MoleculeSpec, resolve_molecule
from core.physics_engine import ProteinPhysicsEngine


class TestbedExecutionError(RuntimeError):
    """Raised when a testbed cannot execute or receives invalid arguments."""


@dataclass
class JudgeCheckRecord:
    """Structured record of one Judge True/False evaluation."""

    predicate: str
    passed_value: bool
    detail: str


@dataclass
class TestbedRunResult:
    """Complete result returned by TestbedRunner and emitted to ProteinPhysicsEngine."""

    testbed_name: str
    testbed_path: str
    aliquot_id: str
    assembly_name: str
    passed: bool
    elapsed_testbed_ns: float
    final_temp_c: float
    final_ph: float
    disintegrated: bool
    deformed: bool
    final_rmsd_angstrom: float
    molecule_concentrations: Dict[str, float] = field(default_factory=dict)
    actuator_log: List[str] = field(default_factory=list)
    judge_checks: List[JudgeCheckRecord] = field(default_factory=list)
    error_message: str = ""


class TestbedActuator(LabOperations):
    """Testbed stimulus actuator built directly on unified `core.lab_ops.LabOperations`."""

    def __init__(self, chamber: ReactionChamber) -> None:
        # Testbed scripts cannot invoke external wet-lab instruments directly;
        # they act on the sealed chamber exclusively via core LabOperations.
        super().__init__(chamber=chamber, instruments=None)


class TestbedJudge:
    """Boolean predicate judge for protein integrity and exact/fuzzy product concentrations."""

    def __init__(self, chamber: ReactionChamber) -> None:
        self._chamber = chamber
        self.checks: List[JudgeCheckRecord] = []

    def is_disintegrated(self) -> bool:
        """Return True if the protein has irreversibly disintegrated."""
        assert self._chamber.aliquot is not None
        st = self._chamber.aliquot._state
        dis = bool(
            st.is_dead
            or st.oxidation_damage >= 1.0
            or st.radiation_damage >= 1.0
            or st.active_pocket_rmsd_angstrom >= 8.0
        )
        self.checks.append(
            JudgeCheckRecord(
                predicate="is_disintegrated()",
                passed_value=dis,
                detail=(
                    f"disintegrated={dis} (agg={st.is_aggregated}, ox={st.is_oxidized}, "
                    f"carb={st.is_carbonized}, rmsd={st.active_pocket_rmsd_angstrom:.2f}Å)"
                ),
            )
        )
        return dis

    def is_deformed(self, rmsd_threshold: float = 2.6) -> bool:
        """Return True if the protein active pocket is deformed beyond `rmsd_threshold` Å."""
        assert self._chamber.aliquot is not None
        st = self._chamber.aliquot._state
        rmsd = float(st.active_pocket_rmsd_angstrom)
        delta_rmsd = rmsd - self._chamber.initial_rmsd
        deformed = bool(st.is_dead or rmsd > float(rmsd_threshold) or delta_rmsd > 1.8)
        self.checks.append(
            JudgeCheckRecord(
                predicate=f"is_deformed(rmsd>{rmsd_threshold})",
                passed_value=deformed,
                detail=f"deformed={deformed} (rmsd={rmsd:.2f}Å, Δrmsd={delta_rmsd:+.2f}Å, thr={rmsd_threshold}Å)",
            )
        )
        return deformed

    def get_molecule_concentration(
        self,
        molecule: Union[str, MoleculeSpec, Dict[str, Any]],
        match_mode: str = "exact",
        similarity_threshold: float = 0.80,
        position: Optional[Tuple[float, float, float]] = None,
        radius: Optional[float] = None,
    ) -> float:
        spec = resolve_molecule(molecule)
        return self._chamber.query_concentration(
            target=spec,
            match_mode=match_mode,
            similarity_threshold=similarity_threshold,
            position=position,
            radius=radius,
        )

    def has_molecule_concentration(
        self,
        molecule: Union[str, MoleculeSpec, Dict[str, Any]],
        op: str = ">=",
        target: float = 0.1,
        match_mode: str = "exact",
        similarity_threshold: float = 0.80,
        tol: float = 1e-3,
        position: Optional[Tuple[float, float, float]] = None,
        radius: Optional[float] = None,
    ) -> bool:
        """Evaluate concentration comparison (`==`, `>`, `<`, `>=`, `<=`) with exact or fuzzy matching."""
        if op not in ("==", ">", "<", ">=", "<="):
            raise ValueError(f"Unsupported comparison operator '{op}'. Use ==, >, <, >=, <=.")
        if match_mode.lower() not in ("exact", "fuzzy"):
            raise ValueError(f"Unsupported match_mode '{match_mode}'. Use 'exact' or 'fuzzy'.")

        spec = resolve_molecule(molecule)
        conc = self._chamber.query_concentration(
            target=spec,
            match_mode=match_mode,
            similarity_threshold=similarity_threshold,
            position=position,
            radius=radius,
        )
        t = float(target)
        if op == "==":
            result = abs(conc - t) <= float(tol)
        elif op == ">":
            result = conc > t
        elif op == "<":
            result = conc < t
        elif op == ">=":
            result = conc >= t - float(tol)
        else:
            result = conc <= t + float(tol)

        mode_str = "exact" if match_mode.lower() == "exact" else f"fuzzy>={similarity_threshold:.2f}"
        self.checks.append(
            JudgeCheckRecord(
                predicate=f"conc({spec.name}, {mode_str}) {op} {t}",
                passed_value=bool(result),
                detail=f"observed={conc:.4f} {op} target={t} -> {result} ({mode_str})",
            )
        )
        return bool(result)


class TestbedRunner:
    """Locks a synthesized aliquot into a Testbed, executes it, and signals the engine."""

    def __init__(self, engine: ProteinPhysicsEngine) -> None:
        self._engine = engine

    def run(
        self,
        aliquot_id: str,
        testbed_fn: Callable[[TestbedActuator, TestbedJudge], Any],
        testbed_name: str = "CustomTestbed",
        testbed_path: str = "",
        initial_chamber_snapshot: Optional[ChamberSnapshot] = None,
    ) -> TestbedRunResult:
        """Submit `aliquot_id` into the Testbed (irreversibly locking the protein)."""
        aliquot = self._engine._get_aliquot(aliquot_id)
        if aliquot.status == "RUINED":
            raise TestbedExecutionError(
                f"Aliquot '{aliquot_id}' is RUINED and cannot be submitted to Testbed."
            )
        if aliquot.locked_in_testbed:
            raise TestbedExecutionError(
                f"Aliquot '{aliquot_id}' is already locked in a Testbed and cannot be operated on again."
            )

        self._engine.lock_aliquot_for_testbed(aliquot_id)

        chamber = ReactionChamber(
            engine=self._engine,
            aliquot=aliquot,
            initial_snapshot=initial_chamber_snapshot,
            allow_locked_aliquot=True,
        )
        actuator = TestbedActuator(chamber)
        judge = TestbedJudge(chamber)

        passed = False
        error_msg = ""
        try:
            verdict = testbed_fn(actuator, judge)
            passed = bool(verdict)
        except Exception as exc:
            passed = False
            error_msg = f"{type(exc).__name__}: {exc}"

        st = aliquot._state
        dis = bool(st.is_dead or st.active_pocket_rmsd_angstrom >= 8.0)
        deformed = bool(
            dis
            or st.active_pocket_rmsd_angstrom > 2.6
            or (st.active_pocket_rmsd_angstrom - chamber.initial_rmsd) > 1.8
        )

        result = TestbedRunResult(
            testbed_name=testbed_name,
            testbed_path=testbed_path,
            aliquot_id=aliquot_id,
            assembly_name=aliquot.config.name,
            passed=passed,
            elapsed_testbed_ns=round(chamber.elapsed_ns, 3),
            final_temp_c=round(chamber.temp_c, 2),
            final_ph=round(chamber.ph, 2),
            disintegrated=dis,
            deformed=deformed,
            final_rmsd_angstrom=round(float(st.active_pocket_rmsd_angstrom), 2),
            molecule_concentrations=chamber.total_concentrations(),
            actuator_log=list(chamber.ops_log),
            judge_checks=list(judge.checks),
            error_message=error_msg,
        )

        aliquot.testbed_verdict = passed
        aliquot.status = "TESTBED_PASSED" if passed else "TESTBED_FAILED"
        self._engine.receive_testbed_signal(result)
        return result
