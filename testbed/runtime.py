"""Testbed execution runtime: Actuator (with `parallel`), Judge, and TestbedRunner.

Key guarantees:
1. Once an aliquot is submitted into a Testbed, it is permanently locked
   (`locked_in_testbed = True`) so external callers can no longer manipulate
   the protein directly.
2. Actuator supports particle sources, ray sources, spatially localized
   molecule placement/removal (unified preset + custom), pH, temperature,
   delay, and `with actuator.parallel():` simultaneous multi-field execution.
3. Judge provides True/False predicates for disintegration, deformation, and
   exact/fuzzy molecule concentration comparisons (`==`, `>`, `<`, `>=`, `<=`).
4. On completion, the Testbed emits a PASS/FAIL signal back to the engine,
   retrievable via `engine.get_last_testbed_signal()` and
   `engine.get_last_testbed_result()`.
"""

from __future__ import annotations

import copy
import math
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Union

import numpy as np

from core.physics_engine import Aliquot, ProteinPhysicsEngine
from testbed.molecules import (
    MoleculeSpec,
    molecule_similarity,
    resolve_molecule,
)


class TestbedExecutionError(RuntimeError):
    """Raised when a testbed cannot execute or receives invalid arguments."""


@dataclass
class SpatialMoleculeDeposit:
    """A localized pool of a molecule inside the Testbed reaction chamber."""

    spec: MoleculeSpec
    dose: float  # concentration / dose in mM-equivalent units
    position: Tuple[float, float, float]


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
    passed: bool  # Final PASS (True) / FAIL (False) signal emitted to engine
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


PARTICLE_LET_FACTORS: Dict[str, float] = {
    "proton": 1.0,
    "neutron": 1.45,
    "alpha": 2.40,
    "electron": 0.45,
    "positron": 0.85,
}

RAY_DAMAGE_FACTORS: Dict[str, float] = {
    "gamma": 1.35,
    "xray": 0.95,
    "uv": 0.55,
    "thz": 0.08,
    "microwave": 0.05,
}


class _TestbedChamber:
    """Internal physical state of the sealed Testbed chamber holding one locked aliquot."""

    def __init__(self, engine: ProteinPhysicsEngine, aliquot: Aliquot) -> None:
        self.engine = engine
        self.aliquot = aliquot
        # Snapshot initial folded RMSD & secondary structure for deformation detection
        self.initial_rmsd = float(aliquot._state.active_pocket_rmsd_angstrom)
        self.initial_ss = dict(aliquot._state.secondary_structure)
        self.temp_c = float(aliquot.config.buffer.temperature_c)
        self.ph = float(aliquot.config.buffer.ph)
        self.elapsed_ns = 0.0
        self.deposits: List[SpatialMoleculeDeposit] = []
        self.actuator_log: List[str] = []

        # Seed baseline substrate if buffer has H2O / D2O
        sub = str(aliquot.config.buffer.substrate_type).upper()
        self.add_molecule(resolve_molecule(sub), dose=5.0, position=(0.0, 0.0, 0.0))

    def add_molecule(
        self, spec: MoleculeSpec, dose: float, position: Tuple[float, float, float]
    ) -> None:
        if dose <= 0.0:
            return
        pos = (float(position[0]), float(position[1]), float(position[2]))
        # Merge into existing deposit if same molecule at nearly identical position
        for dep in self.deposits:
            dist = math.dist(dep.position, pos)
            if dep.spec.name == spec.name and dist < 0.75:
                dep.dose += float(dose)
                break
        else:
            self.deposits.append(SpatialMoleculeDeposit(spec=spec, dose=float(dose), position=pos))

        # Apply acid/base pH shift if applicable
        if abs(spec.ph_shift_per_mm) > 1e-6:
            self.ph = float(np.clip(self.ph + spec.ph_shift_per_mm * dose, 0.5, 13.5))

    def remove_molecule(
        self,
        target: MoleculeSpec,
        dose: Optional[float] = None,
        position: Optional[Tuple[float, float, float]] = None,
        radius: float = 6.0,
    ) -> float:
        removed_total = 0.0
        remaining_to_remove = float(dose) if dose is not None else float("inf")
        kept: List[SpatialMoleculeDeposit] = []

        for dep in self.deposits:
            matches = molecule_similarity(dep.spec, target, exact=True) >= 0.999
            in_zone = True
            if position is not None:
                in_zone = math.dist(dep.position, position) <= float(radius)

            if matches and in_zone and remaining_to_remove > 0.0:
                take = min(dep.dose, remaining_to_remove)
                dep.dose -= take
                removed_total += take
                remaining_to_remove -= take

            if dep.dose > 1e-7:
                kept.append(dep)

        self.deposits = kept
        return removed_total

    def total_concentrations(self) -> Dict[str, float]:
        totals: Dict[str, float] = {}
        for dep in self.deposits:
            totals[dep.spec.name] = totals.get(dep.spec.name, 0.0) + dep.dose
        return {k: round(v, 4) for k, v in sorted(totals.items()) if v > 1e-6}

    def query_concentration(
        self,
        target: MoleculeSpec,
        match_mode: str = "exact",
        similarity_threshold: float = 0.80,
        position: Optional[Tuple[float, float, float]] = None,
        radius: Optional[float] = None,
    ) -> float:
        exact = match_mode.lower() == "exact"
        total = 0.0
        for dep in self.deposits:
            if position is not None and radius is not None:
                if math.dist(dep.position, position) > float(radius):
                    continue
            sim = molecule_similarity(dep.spec, target, exact=exact)
            if (exact and sim >= 0.999) or (not exact and sim >= similarity_threshold):
                total += dep.dose
        return float(total)

    def _proximity_weight(self, position: Tuple[float, float, float]) -> float:
        """Spatial attenuation: stimuli/molecules near active pocket (0,0,0) couple strongest."""
        dist = math.dist(position, (0.0, 0.0, 0.0))
        return math.exp(-(dist / 14.0) ** 2)

    def apply_coupled_step(
        self,
        duration_ns: float,
        particle_events: List[Dict[str, Any]],
        ray_events: List[Dict[str, Any]],
    ) -> None:
        """Advance chamber physics over `duration_ns` under simultaneous stimuli."""
        st = self.aliquot._state
        cfg = self.aliquot.config

        dt_ns = max(0.0, float(duration_ns))
        dt_fs = dt_ns * 1.0e6
        self.elapsed_ns += dt_ns

        # Advance engine clock & internal physics (bypassing external lockout via internal method)
        if dt_fs > 0.0:
            self.engine._advance_locked_aliquot_in_testbed(self.aliquot, dt_fs)

        # If already dead, only track clock & external environmental chemistry
        if st.is_dead:
            st.current_snapshot = self.engine._build_visual_snapshot(cfg, st, phase_rad=0.0)
            return

        # 1) Thermal & pH stress from Testbed chamber conditions
        tm = st.apparent_tm_c
        temp_excess = max(0.0, self.temp_c - (tm - 6.0))
        ph_excess = max(0.0, 4.3 - self.ph, self.ph - 10.1)
        time_scale = max(0.25, math.log10(1.0 + dt_ns * 2.0 + 1.0))

        if temp_excess > 0.0 or ph_excess > 0.0:
            deform_delta = (0.09 * temp_excess + 0.55 * ph_excess) * time_scale
            st.active_pocket_rmsd_angstrom = float(
                min(16.0, st.active_pocket_rmsd_angstrom + deform_delta)
            )
            # Severe thermal or pH shock causes irreversible aggregation/denaturation
            if self.temp_c >= tm + 2.5 or ph_excess >= 1.6 or st.active_pocket_rmsd_angstrom >= 8.5:
                self.engine._trigger_aggregation_failure(
                    st,
                    cfg,
                    f"Testbed thermal/pH denaturation (T={self.temp_c:.1f}C vs Tm={tm:.1f}C, pH={self.ph:.2f})",
                )
                return

        # 2) Chemical reactions with molecules placed in the Testbed chamber
        substrate_avail = 0.0
        ox_stress = 0.0
        for dep in self.deposits:
            w = self._proximity_weight(dep.position)
            if dep.spec.category == "substrate":
                substrate_avail += dep.dose * w
            if dep.spec.oxidative_power > 0.0:
                ox_stress += dep.spec.oxidative_power * dep.dose * w * 0.035

        # Catalytic product generation when folded & substrate present
        if dt_ns > 0.0 and substrate_avail > 0.1 and st.hydrolysis_rate_umol_min > 0.5:
            # Yield scaled cleanly to observable mM-equivalent chamber concentrations
            cat_scale = min(2.5, substrate_avail / 10.0) * (dt_ns / 10.0)
            o2_gen = 0.045 * st.o2_evolution_rate_umol_min * cat_scale
            h2_gen = 0.045 * st.h2_evolution_rate_umol_min * cat_scale
            if o2_gen > 1e-4:
                self.add_molecule(resolve_molecule("O2"), o2_gen, (0.0, 0.5, 0.5))
            if h2_gen > 1e-4:
                self.add_molecule(resolve_molecule("H2"), h2_gen, (0.0, -0.5, 0.5))
            # Consume proportional substrate
            self.remove_molecule(resolve_molecule("H2O"), dose=min(substrate_avail * 0.3, h2_gen), position=(0.0, 0.0, 0.0), radius=15.0)

        # Fusion products (HD / D2 / He4) generated in Testbed if fusion is active
        if dt_ns > 0.0 and st.fusion_rate_hz > 1.0:
            fus_scale = (st.fusion_rate_hz / 100.0) * (dt_ns / 10.0)
            hd_gen = 0.35 * fus_scale
            d2_gen = 0.12 * fus_scale
            he4_gen = 0.015 * fus_scale
            if hd_gen > 1e-4:
                self.add_molecule(resolve_molecule("HD"), hd_gen, (0.0, 0.0, 1.0))
            if d2_gen > 1e-4:
                self.add_molecule(resolve_molecule("D2"), d2_gen, (0.0, 0.0, 1.2))
            if he4_gen > 1e-4:
                self.add_molecule(resolve_molecule("He4"), he4_gen, (0.0, 0.0, 1.5))

        # 3) Simultaneous Particle Source & Ray Source Irradiation
        rad_damage_inc = 0.0
        ox_damage_inc = ox_stress * time_scale

        shield_attenuation = max(0.14, 1.0 - 0.72 * st.radiation_shielding)
        repair_capacity = float(cfg.pulse_protocol.self_repair_rate) * (0.40 + 0.60 * st.radiation_shielding)

        for ev in particle_events:
            p_type = str(ev["particle"]).lower()
            let = PARTICLE_LET_FACTORS.get(p_type, 1.0)
            w = self._proximity_weight(ev["position"])
            e_factor = math.sqrt(max(1.0, float(ev["energy_kev"])) / 100.0)
            dur_factor = max(0.2, float(ev["duration_ns"]) / 5.0)
            dose = float(ev["dose"])
            rad_damage_inc += 0.012 * dose * let * e_factor * dur_factor * w * shield_attenuation
            # Radiolysis of water produces OH/O radicals
            if substrate_avail > 0.5:
                rad_yield = 0.04 * dose * let * w
                self.add_molecule(resolve_molecule("OH_radical"), rad_yield, ev["position"])
                ox_damage_inc += 0.008 * dose * let * w * (1.0 - 0.55 * st.exhaust_efficiency)

        for ev in ray_events:
            r_type = str(ev["ray_type"]).lower()
            rf = RAY_DAMAGE_FACTORS.get(r_type, 1.0)
            w = self._proximity_weight(ev["position"])
            e_factor = (max(1.0, float(ev["energy_kev"])) / 511.0) ** 0.65 if r_type in ("gamma", "xray") else 0.5
            dur_factor = max(0.2, float(ev["duration_ns"]) / 5.0)
            dose = float(ev["dose"])
            if r_type in ("gamma", "xray"):
                rad_damage_inc += 0.014 * dose * rf * e_factor * dur_factor * w * shield_attenuation
            elif r_type == "uv":
                ox_damage_inc += 0.012 * dose * rf * dur_factor * w
            elif r_type in ("thz", "microwave"):
                # Non-ionizing THz/microwave excites dipole / water cleavage gently
                if substrate_avail > 0.5 and st.is_folded:
                    self.add_molecule(resolve_molecule("O2"), 0.02 * dose * w, (0.0, 0.4, 0.4))
                    self.add_molecule(resolve_molecule("H2"), 0.04 * dose * w, (0.0, -0.4, 0.4))

        # Apply net oxidative & radiation damage against self-repair capacity
        net_ox = max(0.0, ox_damage_inc - 0.12 * repair_capacity * time_scale)
        net_rad = max(0.0, rad_damage_inc - 0.18 * repair_capacity * time_scale)

        st.oxidation_damage = float(st.oxidation_damage + net_ox)
        st.radiation_damage = float(st.radiation_damage + net_rad)

        # Sub-lethal structural deformation from irradiation / chemical stress
        if net_ox > 0.0 or net_rad > 0.0:
            st.active_pocket_rmsd_angstrom = float(
                min(16.0, st.active_pocket_rmsd_angstrom + 1.45 * net_ox + 1.85 * net_rad)
            )

        if st.radiation_damage >= 1.0:
            self.engine._trigger_carbonization_failure(st, cfg)
            return
        if st.oxidation_damage >= 1.0:
            self.engine._trigger_oxidation_failure(st, cfg)
            return

        st.current_snapshot = self.engine._build_visual_snapshot(cfg, st, phase_rad=self.elapsed_ns * 0.4)


class TestbedActuator:
    """Declarative/imperative physical stimulus actuator with `parallel()` block support."""

    def __init__(self, chamber: _TestbedChamber) -> None:
        self._chamber = chamber
        self._parallel_depth = 0
        self._parallel_queue: List[Tuple[str, Dict[str, Any]]] = []

    @contextmanager
    def parallel(self) -> Iterator[None]:
        """Execute all actuator calls inside this `with` block simultaneously."""
        self._parallel_depth += 1
        try:
            yield
        finally:
            self._parallel_depth -= 1
            if self._parallel_depth == 0:
                self._flush_parallel_queue()

    def _enqueue_or_execute(self, kind: str, payload: Dict[str, Any]) -> None:
        if self._parallel_depth > 0:
            self._parallel_queue.append((kind, payload))
        else:
            self._execute_batch([(kind, payload)], is_parallel=False)

    def _flush_parallel_queue(self) -> None:
        if not self._parallel_queue:
            return
        batch = list(self._parallel_queue)
        self._parallel_queue.clear()
        self._execute_batch(batch, is_parallel=True)

    def _execute_batch(self, batch: List[Tuple[str, Dict[str, Any]]], is_parallel: bool) -> None:
        particle_events: List[Dict[str, Any]] = []
        ray_events: List[Dict[str, Any]] = []
        durations: List[float] = []
        desc_parts: List[str] = []

        for kind, p in batch:
            if kind == "set_ph":
                self._chamber.ph = float(np.clip(p["ph"], 0.0, 14.0))
                desc_parts.append(f"set_ph({self._chamber.ph:.2f})")
            elif kind == "set_temperature":
                self._chamber.temp_c = float(np.clip(p["temp_c"], -50.0, 250.0))
                desc_parts.append(f"set_temperature({self._chamber.temp_c:.1f}°C)")
            elif kind == "place_molecule":
                spec = resolve_molecule(p["molecule"])
                self._chamber.add_molecule(spec, float(p["dose"]), p["position"])
                desc_parts.append(f"place({spec.name}, dose={p['dose']}, pos={p['position']})")
            elif kind == "remove_molecule":
                spec = resolve_molecule(p["molecule"])
                removed = self._chamber.remove_molecule(
                    spec, dose=p["dose"], position=p["position"], radius=p["radius"]
                )
                desc_parts.append(f"remove({spec.name}, removed={removed:.2f})")
            elif kind == "particle_source":
                particle_events.append(p)
                durations.append(float(p["duration_ns"]))
                desc_parts.append(
                    f"particle({p['particle']}, dose={p['dose']}, t={p['duration_ns']}ns, E={p['energy_kev']}keV)"
                )
            elif kind == "ray_source":
                ray_events.append(p)
                durations.append(float(p["duration_ns"]))
                desc_parts.append(
                    f"ray({p['ray_type']}, dose={p['dose']}, t={p['duration_ns']}ns, E={p['energy_kev']}keV)"
                )
            elif kind == "delay":
                dur_ns = float(p["duration_ns"]) + float(p["duration_fs"]) * 1e-6
                durations.append(dur_ns)
                desc_parts.append(f"delay({dur_ns:.4g}ns)")

        # Simultaneous parallel window lasts max(durations); instantaneous ops trigger 0.1 ns relaxation check
        eff_dur = max(durations) if durations else 0.1
        self._chamber.apply_coupled_step(
            duration_ns=eff_dur,
            particle_events=particle_events,
            ray_events=ray_events,
        )
        prefix = "[PARALLEL]" if is_parallel else "[STEP]"
        self._chamber.actuator_log.append(f"{prefix} " + " || ".join(desc_parts))

    # --- Public Actuator API ---

    def particle_source(
        self,
        particle: str = "proton",
        dose: float = 10.0,
        duration_ns: float = 5.0,
        energy_kev: float = 100.0,
        position: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        """Irradiate the chamber with a tunable-dose & duration particle source."""
        self._enqueue_or_execute(
            "particle_source",
            {
                "particle": str(particle),
                "dose": max(0.0, float(dose)),
                "duration_ns": max(0.0, float(duration_ns)),
                "energy_kev": max(0.1, float(energy_kev)),
                "position": tuple(float(v) for v in position),
            },
        )

    def ray_source(
        self,
        ray_type: str = "gamma",
        dose: float = 10.0,
        duration_ns: float = 5.0,
        energy_kev: float = 511.0,
        position: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        """Irradiate the chamber with a tunable-dose & duration ray source."""
        self._enqueue_or_execute(
            "ray_source",
            {
                "ray_type": str(ray_type),
                "dose": max(0.0, float(dose)),
                "duration_ns": max(0.0, float(duration_ns)),
                "energy_kev": max(0.01, float(energy_kev)),
                "position": tuple(float(v) for v in position),
            },
        )

    def place_molecule(
        self,
        molecule: Union[str, MoleculeSpec, Dict[str, Any]],
        dose: float = 10.0,
        position: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        """Place a specific dose of a preset or user-defined molecule at `position`."""
        self._enqueue_or_execute(
            "place_molecule",
            {
                "molecule": molecule,
                "dose": max(0.0, float(dose)),
                "position": tuple(float(v) for v in position),
            },
        )

    def remove_molecule(
        self,
        molecule: Union[str, MoleculeSpec, Dict[str, Any]],
        dose: Optional[float] = None,
        position: Optional[Tuple[float, float, float]] = None,
        radius: float = 6.0,
    ) -> None:
        """Clear or reduce a specific dose of a preset or user-defined molecule."""
        self._enqueue_or_execute(
            "remove_molecule",
            {
                "molecule": molecule,
                "dose": None if dose is None else max(0.0, float(dose)),
                "position": None if position is None else tuple(float(v) for v in position),
                "radius": max(0.1, float(radius)),
            },
        )

    def set_ph(self, ph: float) -> None:
        """Set chamber pH (0.0 - 14.0)."""
        self._enqueue_or_execute("set_ph", {"ph": float(ph)})

    def set_temperature(self, temp_c: float) -> None:
        """Set chamber temperature in Celsius."""
        self._enqueue_or_execute("set_temperature", {"temp_c": float(temp_c)})

    def delay(self, duration_ns: float = 10.0, duration_fs: float = 0.0) -> None:
        """Pause/evolve physics for `duration_ns` nanoseconds (+ optional `duration_fs`)."""
        self._enqueue_or_execute(
            "delay",
            {"duration_ns": max(0.0, float(duration_ns)), "duration_fs": max(0.0, float(duration_fs))},
        )


class TestbedJudge:
    """Boolean predicate judge for protein integrity and exact/fuzzy product concentrations."""

    def __init__(self, chamber: _TestbedChamber) -> None:
        self._chamber = chamber
        self.checks: List[JudgeCheckRecord] = []

    def is_disintegrated(self) -> bool:
        """Return True if the protein has irreversibly disintegrated (aggregated/oxidized/carbonized)."""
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
        """Query exact or fuzzy-matched concentration of a preset/custom molecule."""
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
        else:  # "<="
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

        # REQUIREMENT #1: Lock protein permanently upon entering Testbed!
        self._engine.lock_aliquot_for_testbed(aliquot_id)

        chamber = _TestbedChamber(self._engine, aliquot)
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
        deformed = bool(dis or st.active_pocket_rmsd_angstrom > 2.6 or (st.active_pocket_rmsd_angstrom - chamber.initial_rmsd) > 1.8)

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
            actuator_log=list(chamber.actuator_log),
            judge_checks=list(judge.checks),
            error_message=error_msg,
        )

        # Finalize locked aliquot badge and emit PASS/FAIL signal back to engine
        aliquot.testbed_verdict = passed
        aliquot.status = "TESTBED_PASSED" if passed else "TESTBED_FAILED"
        self._engine.receive_testbed_signal(result)
        return result
