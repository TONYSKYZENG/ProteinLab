"""ReactionChamber, ChamberSnapshot, and SpatialMoleculeDeposit for `core.lab_ops`."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from ase import Atoms

from core.molecules import MoleculeSpec, molecule_similarity, resolve_molecule
from core.physics_engine import Aliquot, ProteinLockedInTestbedError, ProteinPhysicsEngine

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


@dataclass
class SpatialMoleculeDeposit:
    """A localized pool of a multi-atom (or atomic) molecule inside a reaction chamber."""

    spec: MoleculeSpec
    dose: float
    position: Tuple[float, float, float]

    def get_world_atoms(self) -> Atoms:
        """Return the real 3D `ase.Atoms` representation placed at `self.position`."""
        return self.spec.to_ase_atoms(center=self.position)

    def min_distance_to_origin(self) -> float:
        """Closest distance from any atom of this molecule to the pocket origin."""
        if self.spec.local_positions:
            cx, cy, cz = self.position
            return min(
                math.sqrt((cx + lx) ** 2 + (cy + ly) ** 2 + (cz + lz) ** 2)
                for lx, ly, lz in self.spec.local_positions
            )
        return math.dist(self.position, (0.0, 0.0, 0.0))


@dataclass
class ChamberSnapshot:
    """Serializable snapshot of environment state (for Task revert & carry-over)."""

    temp_c: float = 25.0
    ph: float = 7.4
    deposits: List[SpatialMoleculeDeposit] = field(default_factory=list)
    ops_log: List[str] = field(default_factory=list)

    def clone(self) -> "ChamberSnapshot":
        return copy.deepcopy(self)

    def molecule_summary(self) -> Dict[str, float]:
        totals: Dict[str, float] = {}
        for dep in self.deposits:
            totals[dep.spec.name] = totals.get(dep.spec.name, 0.0) + dep.dose
        return {k: round(v, 4) for k, v in sorted(totals.items()) if v > 1e-6}


class ReactionChamber:
    """Shared multi-physics reaction chamber coupling environment stimuli to an optional Aliquot."""

    def __init__(
        self,
        engine: Optional[ProteinPhysicsEngine] = None,
        aliquot: Optional[Aliquot] = None,
        *,
        temp_c: Optional[float] = None,
        ph: Optional[float] = None,
        initial_snapshot: Optional[ChamberSnapshot] = None,
        allow_locked_aliquot: bool = False,
    ) -> None:
        self.engine = engine
        self.aliquot = aliquot
        self.allow_locked_aliquot = allow_locked_aliquot
        self.elapsed_ns: float = 0.0
        self.ops_log: List[str] = []

        if aliquot is not None:
            self.initial_rmsd = float(aliquot._state.active_pocket_rmsd_angstrom)
            self.initial_ss = dict(aliquot._state.secondary_structure)
            default_t = float(aliquot.config.buffer.temperature_c)
            default_ph = float(aliquot.config.buffer.ph)
        else:
            self.initial_rmsd = 0.0
            self.initial_ss = {}
            default_t = 25.0
            default_ph = 7.4

        if initial_snapshot is not None:
            snap = initial_snapshot.clone()
            self.temp_c = float(snap.temp_c)
            self.ph = float(snap.ph)
            self.deposits: List[SpatialMoleculeDeposit] = list(snap.deposits)
        else:
            self.temp_c = float(default_t if temp_c is None else temp_c)
            self.ph = float(default_ph if ph is None else ph)
            self.deposits = []
            if aliquot is not None:
                sub = str(aliquot.config.buffer.substrate_type).upper()
                self.add_molecule(resolve_molecule(sub), dose=5.0, position=(0.0, 0.0, 0.0))

    def snapshot(self) -> ChamberSnapshot:
        return ChamberSnapshot(
            temp_c=float(self.temp_c),
            ph=float(self.ph),
            deposits=copy.deepcopy(self.deposits),
            ops_log=list(self.ops_log),
        )

    def restore(self, snap: ChamberSnapshot) -> None:
        cloned = snap.clone()
        self.temp_c = float(cloned.temp_c)
        self.ph = float(cloned.ph)
        self.deposits = list(cloned.deposits)
        self.ops_log = list(cloned.ops_log)

    def bind_aliquot(self, aliquot: Optional[Aliquot]) -> None:
        self.aliquot = aliquot
        if aliquot is not None:
            self.initial_rmsd = float(aliquot._state.active_pocket_rmsd_angstrom)
            self.initial_ss = dict(aliquot._state.secondary_structure)

    def add_molecule(
        self, spec: MoleculeSpec, dose: float, position: Tuple[float, float, float]
    ) -> None:
        if dose <= 0.0:
            return
        pos = (float(position[0]), float(position[1]), float(position[2]))
        for dep in self.deposits:
            if dep.spec.name == spec.name and math.dist(dep.position, pos) < 0.75:
                dep.dose += float(dose)
                break
        else:
            self.deposits.append(SpatialMoleculeDeposit(spec=spec, dose=float(dose), position=pos))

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
        remaining = float(dose) if dose is not None else float("inf")
        kept: List[SpatialMoleculeDeposit] = []
        for dep in self.deposits:
            matches = molecule_similarity(dep.spec, target, exact=True) >= 0.999
            in_zone = True if position is None else (math.dist(dep.position, position) <= float(radius))
            if matches and in_zone and remaining > 0.0:
                take = min(dep.dose, remaining)
                dep.dose -= take
                removed_total += take
                remaining -= take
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

    @staticmethod
    def _proximity_weight(position: Tuple[float, float, float]) -> float:
        dist = math.dist(position, (0.0, 0.0, 0.0))
        return math.exp(-(dist / 14.0) ** 2)

    @staticmethod
    def _deposit_proximity_weight(dep: SpatialMoleculeDeposit) -> float:
        dist = dep.min_distance_to_origin()
        return math.exp(-(dist / 14.0) ** 2)

    def apply_coupled_step(
        self,
        duration_ns: float,
        particle_events: List[Dict[str, Any]],
        ray_events: List[Dict[str, Any]],
    ) -> None:
        """Advance chamber multi-physics over `duration_ns` under simultaneous stimuli."""
        dt_ns = max(0.0, float(duration_ns))
        dt_fs = dt_ns * 1.0e6
        self.elapsed_ns += dt_ns

        if self.aliquot is None or self.engine is None:
            substrate_avail = sum(
                dep.dose * self._deposit_proximity_weight(dep)
                for dep in self.deposits
                if dep.spec.category == "substrate"
            )
            if substrate_avail > 0.5:
                for ev in particle_events:
                    let = PARTICLE_LET_FACTORS.get(str(ev["particle"]).lower(), 1.0)
                    w = self._proximity_weight(ev["position"])
                    self.add_molecule(resolve_molecule("OH_radical"), 0.04 * float(ev["dose"]) * let * w, ev["position"])
            return

        if self.aliquot.locked_in_testbed and not self.allow_locked_aliquot:
            raise ProteinLockedInTestbedError(
                f"Aliquot '{self.aliquot.aliquot_id}' is locked in a Testbed and cannot be modified externally."
            )

        st = self.aliquot._state
        cfg = self.aliquot.config

        if dt_fs > 0.0:
            if self.allow_locked_aliquot:
                self.engine._advance_locked_aliquot_in_testbed(self.aliquot, dt_fs)
            else:
                self.engine.advance_time(dt_fs, aliquot_ids=[self.aliquot.aliquot_id])

        if st.is_dead:
            st.current_snapshot = self.engine._build_visual_snapshot(cfg, st, phase_rad=0.0)
            return

        # 1) Thermal & pH stress
        tm = st.apparent_tm_c
        temp_excess = max(0.0, self.temp_c - (tm - 6.0))
        ph_excess = max(0.0, 4.3 - self.ph, self.ph - 10.1)
        time_scale = max(0.25, math.log10(1.0 + dt_ns * 2.0 + 1.0))

        if temp_excess > 0.0 or ph_excess > 0.0:
            deform_delta = (0.09 * temp_excess + 0.55 * ph_excess) * time_scale
            st.active_pocket_rmsd_angstrom = float(
                min(16.0, st.active_pocket_rmsd_angstrom + deform_delta)
            )
            if self.temp_c >= tm + 2.5 or ph_excess >= 1.6 or st.active_pocket_rmsd_angstrom >= 8.5:
                self.engine._trigger_aggregation_failure(
                    st,
                    cfg,
                    f"Chamber thermal/pH denaturation (T={self.temp_c:.1f}C vs Tm={tm:.1f}C, pH={self.ph:.2f})",
                )
                return

        # 2) Chemical reactions & catalytic/fusion product generation
        substrate_avail = 0.0
        ox_stress = 0.0
        for dep in self.deposits:
            w = self._deposit_proximity_weight(dep)
            if dep.spec.category == "substrate":
                substrate_avail += dep.dose * w
            if dep.spec.oxidative_power > 0.0:
                ox_stress += dep.spec.oxidative_power * dep.dose * w * 0.035

        if dt_ns > 0.0 and substrate_avail > 0.1 and st.hydrolysis_rate_umol_min > 0.5:
            cat_scale = min(2.5, substrate_avail / 10.0) * (dt_ns / 10.0)
            o2_gen = 0.045 * st.o2_evolution_rate_umol_min * cat_scale
            h2_gen = 0.045 * st.h2_evolution_rate_umol_min * cat_scale
            if o2_gen > 1e-4:
                self.add_molecule(resolve_molecule("O2"), o2_gen, (0.0, 0.5, 0.5))
            if h2_gen > 1e-4:
                self.add_molecule(resolve_molecule("H2"), h2_gen, (0.0, -0.5, 0.5))
            self.remove_molecule(
                resolve_molecule("H2O"),
                dose=min(substrate_avail * 0.3, h2_gen),
                position=(0.0, 0.0, 0.0),
                radius=15.0,
            )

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

        # 3) Simultaneous Particle & Ray Irradiation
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
                if substrate_avail > 0.5 and st.is_folded:
                    self.add_molecule(resolve_molecule("O2"), 0.02 * dose * w, (0.0, 0.4, 0.4))
                    self.add_molecule(resolve_molecule("H2"), 0.04 * dose * w, (0.0, -0.4, 0.4))

        net_ox = max(0.0, ox_damage_inc - 0.12 * repair_capacity * time_scale)
        net_rad = max(0.0, rad_damage_inc - 0.18 * repair_capacity * time_scale)

        st.oxidation_damage = float(st.oxidation_damage + net_ox)
        st.radiation_damage = float(st.radiation_damage + net_rad)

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
