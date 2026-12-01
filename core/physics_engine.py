"""Core discrete-time physico-chemical & quantum simulation engine (ProteinLab).

Implements:
- Pause-on-Thought discrete time control (clock advances ONLY via explicit
  `synthesize_and_fold`, `advance_time`, or active instrument calls).
- ASE (`ase.Atoms`) + Biopython (`ProteinAnalysis`) structural assembly and
  full-periodic-table heavy-metal / actinide coordination topology.
- `tblite` (GFN2-xTB) + `SciPy` polarizable Stark-field electronic structure
  for O-H bond-order weakening, cleavage kinetics, and singlet oxygen radical
  (O*) oxidative stress vs. exhaust-channel evacuation.
- `QuTiP` time-dependent Lindblad master equation (`mesolve`) for post-cleavage
  di-proton wavepacket compression, triplet (S=1) spin-frustration delay, THz
  phase-locked dual-stage tweezer resonance, heavy-element electron screening,
  and Gamow femtometer p-p tunneling probability.
- Irreversible absorbing failure states (`is_aggregated`, `is_oxidized`,
  `is_carbonized`, `RUINED`) with zero rollback and strict ground-truth
  isolation from the simulated instrument API.
"""

from __future__ import annotations

import copy
import math
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
from ase import Atoms
from ase.data import atomic_masses, atomic_numbers, covalent_radii
from Bio.SeqUtils.ProtParam import ProteinAnalysis
from scipy.linalg import eigh
from scipy.spatial.distance import cdist
from scipy.spatial.transform import Rotation

try:
    import qutip as qt

    HAS_QUTIP = True
except Exception:  # pragma: no cover - graceful degradation
    qt = None
    HAS_QUTIP = False

try:
    from tblite.interface import Calculator as TBLiteCalculator

    HAS_TBLITE = True
except Exception:  # pragma: no cover - graceful degradation
    TBLiteCalculator = None
    HAS_TBLITE = False


BOHR_TO_ANGSTROM = 0.529177210903
V_PER_ANG_TO_AU = 1.0 / 51.4220674763  # 1 a.u. electric field = 51.422 V/A

# Element families for physical parameter estimation
HEAVY_CATALYTIC_METALS = {"Os", "Ir", "W", "Ru", "Re", "Pt", "Pd", "Rh", "Mn", "Fe", "Co", "Ni", "Cu", "Mo"}
LANTHANIDES_ACTINIDES = {
    "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu",
    "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm",
}
CHELATING_RESIDUES = {"C", "H", "D", "E", "M"}


@dataclass
class VisualSnapshot:
    """3D coordinate and visual state snapshot for the viewport renderer."""

    domain_backbones: List[Dict[str, Any]] = field(default_factory=list)
    metal_clusters: List[Dict[str, Any]] = field(default_factory=list)
    water_coords: np.ndarray = field(default_factory=lambda: np.zeros((3, 3)))
    exhaust_vectors: List[Dict[str, Any]] = field(default_factory=list)
    visual_mode: str = "folded"  # folded | aggregated | oxidized | carbonized | ruined
    tweezer_phase_rad: float = 0.0
    jaw_closure: float = 0.0
    gamma_flash_intensity: float = 0.0
    radical_cloud_intensity: float = 0.0


@dataclass
class _HiddenPhysicsState:
    """Strictly private ground-truth physics vector for one aliquot."""

    # Absorbing failure flags (once True, NEVER reset)
    is_folded: bool = False
    is_aggregated: bool = False
    is_oxidized: bool = False
    is_carbonized: bool = False
    is_denatured_by_instrument: bool = False

    # Structural & biophysical ground truth
    delta_g_kcal: float = 0.0
    active_pocket_rmsd_angstrom: float = 10.0
    apparent_tm_c: float = 25.0
    molecular_weight_kda: float = 10.0
    hydrodynamic_radius_nm: float = 4.5
    secondary_structure: Dict[str, float] = field(
        default_factory=lambda: {"helix": 0.33, "sheet": 0.20, "coil": 0.47}
    )
    steric_clash_score: float = 0.0
    hydrophobic_exposure: float = 0.0
    coordination_stability: float = 0.0
    tweezer_alignment_score: float = 0.0
    exhaust_efficiency: float = 0.0
    radiation_shielding: float = 0.0

    # Electronic structure & O-H cleavage (tblite / SciPy)
    qm_backend_used: str = "scipy-surrogate"
    oh_bond_order: float = 0.96
    oh_bond_order_zero_field: float = 0.96
    bond_weakening_fraction: float = 0.0
    hydrolysis_rate_umol_min: float = 0.0
    o2_evolution_rate_umol_min: float = 0.0
    h2_evolution_rate_umol_min: float = 0.0
    o_radical_load: float = 0.0
    oxidation_damage: float = 0.0

    # Quantum dynamics & femtometer p-p fusion (QuTiP + Gamow)
    quantum_backend_used: str = "qutip"
    wavepacket_overlap: float = 0.0
    position_uncertainty_fm: float = 50000.0
    triplet_survival: float = 0.0
    phase_lock_factor: float = 0.0
    electron_screening_ev: float = 0.0
    gamow_probability: float = 0.0
    fusion_rate_hz: float = 0.0
    deuterium_excess_ppm: float = 0.0
    gamma_511kev_cps: float = 0.0
    thermal_surplus_mw: float = 0.0
    radiation_damage: float = 0.0

    # Ground-truth emergent evaluation
    gt_success: bool = False
    failure_reasons: List[str] = field(default_factory=list)

    # Atomic structure & visual cache
    ase_atoms: Optional[Atoms] = None
    base_snapshot: Optional[VisualSnapshot] = None
    current_snapshot: Optional[VisualSnapshot] = None

    @property
    def is_dead(self) -> bool:
        return (
            self.is_aggregated
            or self.is_oxidized
            or self.is_carbonized
            or self.is_denatured_by_instrument
        )


@dataclass
class Aliquot:
    """A single physical sample tube synthesized from an AssemblyConfig."""

    aliquot_id: str
    batch_id: str
    config: Any  # AssemblyConfig
    status: str = "ACTIVE"  # ACTIVE | RUINED | LOCKED_IN_TESTBED | TESTBED_PASSED | TESTBED_FAILED
    created_at_fs: float = 0.0
    elapsed_fs: float = 0.0
    locked_in_testbed: bool = False
    testbed_verdict: Optional[bool] = None
    _state: _HiddenPhysicsState = field(default_factory=_HiddenPhysicsState)


class BudgetExhaustedError(RuntimeError):
    """Raised when the user attempts to synthesize beyond remaining lab budget."""


class AliquotNotFoundError(KeyError):
    """Raised when an invalid aliquot_id is referenced."""


class ProteinLockedInTestbedError(RuntimeError):
    """Raised when attempting to operate on a protein after it was dropped into a Testbed."""


class EnginePausedError(RuntimeError):
    """Raised when a simulation step is requested while the physics engine is paused."""


class ProteinPhysicsEngine:
    """Pause-on-Thought physical, electronic, and quantum simulation kernel."""

    def __init__(self, max_batches: int = 5, seed: int = 2026) -> None:
        self.max_batches = max_batches
        self.used_batches = 0
        self.sim_time_fs: float = 0.0
        self._rng = np.random.default_rng(seed)
        self._seed = seed
        self._aliquots: Dict[str, Aliquot] = {}
        self._batch_counter = 0
        self._last_testbed_result: Optional[Any] = None
        self._testbed_history: List[Any] = []
        self._testbed_signal_callbacks: List[Callable[[Any], None]] = []
        self._lock = threading.RLock()
        self._paused = False
        self._pause_cond = threading.Condition(self._lock)

    # ------------------------------------------------------------------
    # Engine Pause / Resume & Synchronization API
    # ------------------------------------------------------------------

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def pause(self) -> Dict[str, Any]:
        """Pause the background physics engine (blocks new synthesis/time steps)."""
        with self._lock:
            self._paused = True
            return {"paused": True, "sim_time_fs": self.sim_time_fs}

    def resume(self) -> Dict[str, Any]:
        """Resume the background physics engine and notify any waiting threads."""
        with self._pause_cond:
            self._paused = False
            self._pause_cond.notify_all()
            return {"paused": False, "sim_time_fs": self.sim_time_fs}

    def wait_if_paused(self, timeout: Optional[float] = None) -> bool:
        """Block until engine is resumed; returns True if unpaused, False on timeout."""
        with self._pause_cond:
            if not self._paused:
                return True
            return self._pause_cond.wait_for(lambda: not self._paused, timeout=timeout)

    def _ensure_not_paused(self) -> None:
        if self._paused:
            raise EnginePausedError(
                "Physics engine is currently PAUSED. Call resume() before advancing or synthesizing."
            )

    @property
    def remaining_batches(self) -> int:
        return max(0, self.max_batches - self.used_batches)

    @property
    def available_aliquot_count(self) -> int:
        return sum(
            1 for a in self._aliquots.values() if a.status == "ACTIVE" and not a.locked_in_testbed
        )

    def list_aliquots(self) -> List[Dict[str, Any]]:
        """Return public non-leaking inventory of all sample tubes."""
        items: List[Dict[str, Any]] = []
        for alq in self._aliquots.values():
            items.append(
                {
                    "aliquot_id": alq.aliquot_id,
                    "batch_id": alq.batch_id,
                    "assembly_name": alq.config.name,
                    "scenario_id": alq.config.scenario_id,
                    "status": alq.status,
                    "locked_in_testbed": alq.locked_in_testbed,
                    "testbed_verdict": alq.testbed_verdict,
                    "elapsed_fs": alq.elapsed_fs,
                }
            )
        return items

    def reset_experiment_budget(self) -> None:
        """Reset all aliquots, simulation clock, testbed signals, and synthesis budget."""
        self.used_batches = 0
        self.sim_time_fs = 0.0
        self._aliquots.clear()
        self._batch_counter = 0
        self._last_testbed_result = None
        self._testbed_history.clear()
        self._rng = np.random.default_rng(self._seed)

    # ------------------------------------------------------------------
    # Testbed Lockout & PASS/FAIL Signal Export API
    # ------------------------------------------------------------------

    def lock_aliquot_for_testbed(self, aliquot_id: str) -> None:
        """Irreversibly lock an aliquot once dropped into a Testbed."""
        alq = self._get_aliquot(aliquot_id)
        if alq.locked_in_testbed:
            raise ProteinLockedInTestbedError(
                f"Aliquot '{aliquot_id}' is already locked in a Testbed."
            )
        alq.locked_in_testbed = True
        alq.status = "LOCKED_IN_TESTBED"

    def _advance_locked_aliquot_in_testbed(self, alq: Aliquot, dt_fs: float) -> None:
        """Internal hook used exclusively by Testbed chamber to step locked protein physics."""
        if dt_fs <= 0.0:
            return
        with self._lock:
            self._ensure_not_paused()
            self.sim_time_fs += float(dt_fs)
            alq.elapsed_fs += float(dt_fs)
            self._step_aliquot_physics(alq, float(dt_fs))

    def receive_testbed_signal(self, result: Any) -> None:
        """Receive final PASS/FAIL signal from TestbedRunner and notify subscribers."""
        self._last_testbed_result = result
        self._testbed_history.append(result)
        for cb in list(self._testbed_signal_callbacks):
            cb(result)

    def get_last_testbed_signal(self) -> Optional[bool]:
        """Public API: return latest Testbed PASS (True) / FAIL (False) signal, or None."""
        if self._last_testbed_result is None:
            return None
        return bool(self._last_testbed_result.passed)

    def get_last_testbed_result(self) -> Optional[Any]:
        """Public API: return structured TestbedRunResult from the most recent Testbed run."""
        return self._last_testbed_result

    def get_testbed_history(self) -> List[Any]:
        """Public API: return chronological list of all TestbedRunResult signals."""
        return list(self._testbed_history)

    def register_testbed_signal_callback(self, callback: Callable[[Any], None]) -> None:
        """Subscribe to Testbed PASS/FAIL completion signals emitted to the engine."""
        if callback not in self._testbed_signal_callbacks:
            self._testbed_signal_callbacks.append(callback)

    # ------------------------------------------------------------------
    # Public Core Simulation Actions (Pause-on-Thought Discrete Triggers)
    # ------------------------------------------------------------------

    def synthesize_and_fold(self, config: Any, num_aliquots: int = 5) -> List[str]:
        """Synthesize a batch of physical aliquots and equilibrate folding.

        Consumes 1 synthesis batch from budget. Advances simulation clock by
        10 ns (1e7 fs) to represent expression, chelation, and initial folding.
        """
        with self._lock:
            self._ensure_not_paused()
            if self.used_batches >= self.max_batches:
                raise BudgetExhaustedError(
                    f"Synthesis budget exhausted ({self.used_batches}/{self.max_batches} batches used). "
                    "Reset experiment budget to start a new campaign."
                )
            if num_aliquots < 1 or num_aliquots > 12:
                raise ValueError("num_aliquots must be between 1 and 12.")

            self.used_batches += 1
            self._batch_counter += 1
            batch_id = f"B{self._batch_counter:02d}"

            # Advance physical clock discretely for synthesis & initial equilibration
            self.sim_time_fs += 1.0e7  # +10 ns equilibration

            # Compute base physical assembly using ASE + Biopython + tblite/SciPy + QuTiP
            base_state = self._evaluate_initial_synthesis(config)

            created_ids: List[str] = []
            for idx in range(1, num_aliquots + 1):
                aliquot_id = f"{batch_id}-T{idx:02d}"
                aliquot_state = copy.deepcopy(base_state)
                # Small realistic tube-to-tube stochastic heterogeneity
                aliquot_state.active_pocket_rmsd_angstrom = max(
                    0.35,
                    aliquot_state.active_pocket_rmsd_angstrom
                    + float(self._rng.normal(0.0, 0.04)),
                )
                aliquot_state.apparent_tm_c += float(self._rng.normal(0.0, 0.35))
                aliquot_state.current_snapshot = self._build_visual_snapshot(
                    config, aliquot_state, phase_rad=0.0
                )
                self._aliquots[aliquot_id] = Aliquot(
                    aliquot_id=aliquot_id,
                    batch_id=batch_id,
                    config=config,
                    status="ACTIVE",
                    created_at_fs=self.sim_time_fs,
                    elapsed_fs=0.0,
                    _state=aliquot_state,
                )
                created_ids.append(aliquot_id)

            return created_ids

    def advance_time(
        self,
        dt_fs: float,
        aliquot_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Advance physical simulation time discretely by `dt_fs` femtoseconds.

        Pause-on-Thought: this is the primary way time progresses.
        Irreversible absorbing states remain permanently locked once triggered.
        """
        if dt_fs <= 0:
            raise ValueError("dt_fs must be positive.")

        with self._lock:
            self._ensure_not_paused()
            if aliquot_ids is not None:
                targets = [self._get_aliquot(aid) for aid in aliquot_ids]
                for alq in targets:
                    if alq.locked_in_testbed:
                        raise ProteinLockedInTestbedError(
                            f"Aliquot '{alq.aliquot_id}' is locked in a Testbed and cannot be externally manipulated."
                        )
            else:
                targets = [a for a in self._aliquots.values() if not a.locked_in_testbed]

            self.sim_time_fs += float(dt_fs)
            updated = 0
            for alq in targets:
                if alq.status != "ACTIVE" or alq.locked_in_testbed:
                    continue
                alq.elapsed_fs += float(dt_fs)
                self._step_aliquot_physics(alq, float(dt_fs))
                updated += 1

            return {
                "sim_time_fs": self.sim_time_fs,
                "dt_fs": float(dt_fs),
                "updated_aliquots": updated,
            }

    # ------------------------------------------------------------------
    # Internal Accessors (used by instruments.py and optional Debug HUD)
    # ------------------------------------------------------------------

    def _get_aliquot(self, aliquot_id: str) -> Aliquot:
        if aliquot_id not in self._aliquots:
            raise AliquotNotFoundError(f"Aliquot '{aliquot_id}' does not exist.")
        return self._aliquots[aliquot_id]

    def get_visual_snapshot(self, aliquot_id: str) -> VisualSnapshot:
        """Return 3D coordinates/visual state for the 3D viewport."""
        alq = self._get_aliquot(aliquot_id)
        if alq._state.current_snapshot is None:
            alq._state.current_snapshot = self._build_visual_snapshot(
                alq.config, alq._state, phase_rad=0.0
            )
        return alq._state.current_snapshot

    def get_debug_ground_truth(self, aliquot_id: str) -> Dict[str, Any]:
        """DEBUG ONLY: Inspect hidden ground-truth variables when Debug HUD is enabled."""
        alq = self._get_aliquot(aliquot_id)
        st = alq._state
        return {
            "aliquot_id": alq.aliquot_id,
            "status": alq.status,
            "scenario_id": alq.config.scenario_id,
            "is_folded": st.is_folded,
            "is_aggregated": st.is_aggregated,
            "is_oxidized": st.is_oxidized,
            "is_carbonized": st.is_carbonized,
            "is_denatured_by_instrument": st.is_denatured_by_instrument,
            "gt_success": st.gt_success,
            "delta_g_kcal": round(st.delta_g_kcal, 2),
            "rmsd_angstrom": round(st.active_pocket_rmsd_angstrom, 2),
            "apparent_tm_c": round(st.apparent_tm_c, 1),
            "steric_clash_score": round(st.steric_clash_score, 3),
            "hydrophobic_exposure": round(st.hydrophobic_exposure, 3),
            "coordination_stability": round(st.coordination_stability, 3),
            "tweezer_alignment_score": round(st.tweezer_alignment_score, 3),
            "exhaust_efficiency": round(st.exhaust_efficiency, 3),
            "radiation_shielding": round(st.radiation_shielding, 3),
            "qm_backend": st.qm_backend_used,
            "oh_bond_order": round(st.oh_bond_order, 4),
            "hydrolysis_rate_umol_min": round(st.hydrolysis_rate_umol_min, 2),
            "o2_evolution_rate": round(st.o2_evolution_rate_umol_min, 2),
            "h2_evolution_rate": round(st.h2_evolution_rate_umol_min, 2),
            "o_radical_load": round(st.o_radical_load, 3),
            "oxidation_damage": round(st.oxidation_damage, 3),
            "quantum_backend": st.quantum_backend_used,
            "wavepacket_overlap": round(st.wavepacket_overlap, 4),
            "position_uncertainty_fm": round(st.position_uncertainty_fm, 1),
            "triplet_survival": round(st.triplet_survival, 3),
            "phase_lock_factor": round(st.phase_lock_factor, 3),
            "electron_screening_ev": round(st.electron_screening_ev, 1),
            "gamow_probability": st.gamow_probability,
            "fusion_rate_hz": round(st.fusion_rate_hz, 2),
            "deuterium_excess_ppm": round(st.deuterium_excess_ppm, 2),
            "gamma_511kev_cps": round(st.gamma_511kev_cps, 2),
            "thermal_surplus_mw": round(st.thermal_surplus_mw, 3),
            "radiation_damage": round(st.radiation_damage, 3),
            "failure_reasons": list(st.failure_reasons),
        }

    # ------------------------------------------------------------------
    # Stage 1: Structural Assembly via ASE + Biopython
    # ------------------------------------------------------------------

    def _build_ase_topology(
        self, config: Any
    ) -> Tuple[Atoms, List[Dict[str, Any]], List[Dict[str, Any]], np.ndarray]:
        """Construct full-element ASE Atoms and domain/cluster 3D geometry."""
        all_symbols: List[str] = []
        all_positions: List[np.ndarray] = []
        domain_records: List[Dict[str, Any]] = []
        cluster_records: List[Dict[str, Any]] = []

        # 1) Build metal/actinide clusters with true periodic-table symbols
        cluster_centers: List[np.ndarray] = []
        for cluster in config.clusters:
            local_coords = self._generate_cluster_local_coords(
                cluster.elements, cluster.coordination_radius, cluster.geometry
            )
            rot = Rotation.from_euler("xyz", cluster.euler_angles, degrees=True)
            world_coords = rot.apply(local_coords) + np.asarray(cluster.position, dtype=float)
            cluster_centers.append(np.asarray(cluster.position, dtype=float))

            for sym, pos in zip(cluster.elements, world_coords):
                all_symbols.append(sym)
                all_positions.append(pos)

            cluster_records.append(
                {
                    "name": cluster.name,
                    "stage": cluster.stage,
                    "geometry": cluster.geometry,
                    "elements": list(cluster.elements),
                    "center": np.asarray(cluster.position, dtype=float),
                    "euler_angles": tuple(cluster.euler_angles),
                    "coordination_radius": float(cluster.coordination_radius),
                    "local_coords": local_coords,
                    "coords": world_coords,
                }
            )

        focal_center = (
            np.mean(cluster_centers, axis=0) if cluster_centers else np.zeros(3)
        )

        # 2) Build peptide domain backbones (coarse-grained Ca + functional S/Ca markers)
        for domain in config.domains:
            seq = domain.sequence
            n_res = len(seq)
            ss_type = self._infer_domain_ss(domain)
            local_bb = self._generate_backbone_local_coords(n_res, ss_type)
            rot = Rotation.from_euler("xyz", domain.euler_angles, degrees=True)
            world_bb = rot.apply(local_bb) + np.asarray(domain.position, dtype=float)

            thio_coords: List[np.ndarray] = []
            calc_coords: List[np.ndarray] = []

            for i, pos in enumerate(world_bb):
                res_idx = i + 1
                aa = seq[i]
                if res_idx in domain.thio_sites:
                    sym = "S"
                    thio_coords.append(pos.copy())
                elif res_idx in domain.calcification_sites:
                    sym = "Ca"
                    calc_coords.append(pos.copy())
                elif aa == "C":
                    sym = "S"
                elif aa in ("H", "K", "R"):
                    sym = "N"
                elif aa in ("D", "E"):
                    sym = "O"
                else:
                    sym = "C"
                all_symbols.append(sym)
                all_positions.append(pos)

            domain_records.append(
                {
                    "name": domain.name,
                    "role": domain.role,
                    "ss_type": ss_type,
                    "sequence": seq,
                    "center": np.asarray(domain.position, dtype=float),
                    "coords": world_bb,
                    "thio_coords": np.asarray(thio_coords, dtype=float) if thio_coords else np.zeros((0, 3)),
                    "calc_coords": np.asarray(calc_coords, dtype=float) if calc_coords else np.zeros((0, 3)),
                    "exhaust": domain.oxygen_exhaust_channel,
                }
            )

        # 3) Place target substrate H2O molecule in the focal catalytic/tweezer pocket
        water_local = np.array(
            [
                [0.0, 0.0, 0.0],       # O
                [0.757, 0.586, 0.0],   # H1
                [-0.757, 0.586, 0.0],  # H2
            ],
            dtype=float,
        )
        water_world = water_local + focal_center + np.array([0.0, 0.0, 0.45])
        for sym, pos in zip(["O", "H", "H"], water_world):
            all_symbols.append(sym)
            all_positions.append(pos)

        atoms = Atoms(symbols=all_symbols, positions=np.vstack(all_positions))
        return atoms, domain_records, cluster_records, water_world

    @staticmethod
    def _generate_cluster_local_coords(
        elements: Tuple[str, ...], radius: float, geometry: str
    ) -> np.ndarray:
        n = len(elements)
        if n == 1:
            return np.zeros((1, 3), dtype=float)

        coords = np.zeros((n, 3), dtype=float)
        if geometry in ("planar_clamp", "ring"):
            for i in range(n):
                angle = 2.0 * math.pi * i / n
                coords[i] = [radius * math.cos(angle), radius * math.sin(angle), 0.0]
        elif geometry in ("c3_tripod", "tripod", "three_jaw"):
            # C3 symmetric vertical three-jaw chuck oriented along z-axis
            for i in range(n):
                ring_idx = i % 3
                layer = i // 3
                angle = 2.0 * math.pi * ring_idx / 3.0 + layer * (math.pi / 3.0)
                r_layer = radius * (1.0 - 0.15 * layer)
                z_layer = 0.55 * radius * (1.0 if layer % 2 == 0 else -0.6)
                coords[i] = [r_layer * math.cos(angle), r_layer * math.sin(angle), z_layer]
        elif geometry == "cubane":
            signs = [
                (-1, -1, -1), (1, 1, -1), (1, -1, 1), (-1, 1, 1),
                (1, 1, 1), (-1, -1, 1), (-1, 1, -1), (1, -1, -1),
            ]
            scale = radius / math.sqrt(3.0)
            for i in range(n):
                s = signs[i % len(signs)]
                layer = 1.0 + 0.35 * (i // len(signs))
                coords[i] = [s[0] * scale * layer, s[1] * scale * layer, s[2] * scale * layer]
        elif geometry == "tetrahedral":
            verts = np.array(
                [[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]], dtype=float
            ) / math.sqrt(3.0)
            for i in range(n):
                coords[i] = verts[i % 4] * radius * (1.0 + 0.35 * (i // 4))
        elif geometry == "octahedral":
            verts = np.array(
                [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]],
                dtype=float,
            )
            for i in range(n):
                coords[i] = verts[i % 6] * radius * (1.0 + 0.35 * (i // 6))
        elif geometry == "linear":
            xs = np.linspace(-radius, radius, n)
            coords[:, 0] = xs
        else:
            # Fibonacci sphere distribution
            phi = math.pi * (3.0 - math.sqrt(5.0))
            for i in range(n):
                y = 1.0 - (i / max(1, n - 1)) * 2.0
                r_xy = math.sqrt(max(0.0, 1.0 - y * y))
                theta = phi * i
                coords[i] = [radius * math.cos(theta) * r_xy, radius * y, radius * math.sin(theta) * r_xy]
        return coords

    @staticmethod
    def _infer_domain_ss(domain: Any) -> str:
        if domain.secondary_structure_hint in ("helix", "sheet", "loop"):
            return domain.secondary_structure_hint
        pa = ProteinAnalysis(domain.sequence)
        h, t, s = pa.secondary_structure_fraction()
        if h >= s and h >= t:
            return "helix"
        if s >= h and s >= t:
            return "sheet"
        return "loop"

    @staticmethod
    def _generate_backbone_local_coords(n_res: int, ss_type: str) -> np.ndarray:
        coords = np.zeros((n_res, 3), dtype=float)
        if ss_type == "helix":
            # Ideal alpha-helix: 3.6 res/turn, 1.5 A rise/res, 2.3 A radius
            for i in range(n_res):
                theta = i * (2.0 * math.pi / 3.6)
                z = (i - (n_res - 1) / 2.0) * 1.5
                coords[i] = [2.3 * math.cos(theta), 2.3 * math.sin(theta), z]
        elif ss_type == "sheet":
            # Pleated beta-strand
            for i in range(n_res):
                x = (i - (n_res - 1) / 2.0) * 3.1
                y = 0.8 * (1.0 if i % 2 == 0 else -1.0)
                z = 0.4 * math.sin(i * 0.7)
                coords[i] = [x, y, z]
        else:
            # Flexible coil/loop arc
            for i in range(n_res):
                u = (i - (n_res - 1) / 2.0) / max(1, n_res - 1)
                coords[i] = [4.5 * math.sin(u * math.pi * 1.6), 2.5 * math.cos(u * math.pi * 2.1), u * n_res * 1.1]
        return coords

    # ------------------------------------------------------------------
    # Initial Synthesis, Folding & Biophysical Evaluation
    # ------------------------------------------------------------------

    def _evaluate_initial_synthesis(self, config: Any) -> _HiddenPhysicsState:
        st = _HiddenPhysicsState()
        atoms, domain_records, cluster_records, water_world = self._build_ase_topology(config)
        st.ase_atoms = atoms

        # 1) Biopython sequence physicochemical profiling
        total_mw_da = 0.0
        weighted_gravy = 0.0
        total_aa = 0
        helix_sum = 0.0
        sheet_sum = 0.0
        coil_sum = 0.0
        chelating_count = 0
        thio_count = 0
        calc_count = 0
        instability_weighted = 0.0
        net_charge_sum = 0.0

        for dom in config.domains:
            pa = ProteinAnalysis(dom.sequence)
            n = len(dom.sequence)
            total_aa += n
            total_mw_da += pa.molecular_weight()
            weighted_gravy += pa.gravy() * n
            instability_weighted += pa.instability_index() * n
            net_charge_sum += pa.charge_at_pH(config.buffer.ph)

            h_f, t_f, s_f = pa.secondary_structure_fraction()
            if dom.secondary_structure_hint == "helix":
                h_f = min(0.85, h_f + 0.30)
            elif dom.secondary_structure_hint == "sheet":
                s_f = min(0.85, s_f + 0.28)
            elif dom.secondary_structure_hint == "loop":
                t_f = min(0.85, t_f + 0.30)
            norm = max(1e-6, h_f + s_f + t_f)
            helix_sum += (h_f / norm) * n
            sheet_sum += (s_f / norm) * n
            coil_sum += (t_f / norm) * n

            chelating_count += sum(1 for aa in dom.sequence if aa in CHELATING_RESIDUES)
            thio_count += len(dom.thio_sites)
            calc_count += len(dom.calcification_sites)

        # Add metal cluster atomic masses from ASE
        cluster_mass_da = sum(
            atomic_masses[atomic_numbers[el]]
            for cl in config.clusters
            for el in cl.elements
        )
        st.molecular_weight_kda = (total_mw_da + cluster_mass_da) / 1000.0
        # Empirical globular hydrodynamic radius R_h (nm) ~ 0.066 * MW(Da)^(1/3)
        st.hydrodynamic_radius_nm = float(
            np.clip(0.085 * ((total_mw_da + cluster_mass_da) ** (1.0 / 3.0)), 2.8, 12.0)
        )

        avg_gravy = weighted_gravy / max(1, total_aa)
        avg_instability = instability_weighted / max(1, total_aa)
        st.secondary_structure = {
            "helix": helix_sum / max(1, total_aa),
            "sheet": sheet_sum / max(1, total_aa),
            "coil": coil_sum / max(1, total_aa),
        }

        # 2) Steric clash analysis via pairwise distances across distinct domains & clusters
        clash_penalty = 0.0
        min_inter_dist = 99.0
        for i in range(len(domain_records)):
            for j in range(i + 1, len(domain_records)):
                dmat = cdist(domain_records[i]["coords"], domain_records[j]["coords"])
                dmin = float(np.min(dmat))
                min_inter_dist = min(min_inter_dist, dmin)
                severe_pairs = int(np.sum(dmat < 2.4))
                mild_pairs = int(np.sum((dmat >= 2.4) & (dmat < 3.4)))
                clash_penalty += severe_pairs * 0.45 + mild_pairs * 0.08

        # Domain-vs-metal core clash (too close < 1.6 A is steric collision; 2.0-5.5 A is good chelation)
        coordination_contacts = 0
        for dom_rec in domain_records:
            for cl_rec in cluster_records:
                dmat = cdist(dom_rec["coords"], cl_rec["coords"])
                dmin = float(np.min(dmat))
                min_inter_dist = min(min_inter_dist, dmin)
                clash_penalty += int(np.sum(dmat < 1.55)) * 0.65
                coordination_contacts += int(np.sum((dmat >= 1.8) & (dmat <= 6.2)))

        # Cluster-vs-cluster clash
        for i in range(len(cluster_records)):
            for j in range(i + 1, len(cluster_records)):
                dmat = cdist(cluster_records[i]["coords"], cluster_records[j]["coords"])
                dmin = float(np.min(dmat))
                min_inter_dist = min(min_inter_dist, dmin)
                clash_penalty += int(np.sum(dmat < 1.45)) * 0.85

        st.steric_clash_score = float(clash_penalty)

        # 3) Hydrophobic exposure & colloidal stability
        # Optimal amphipathic GRAVY is roughly [-0.75, +0.35]. Excessive GRAVY (> +0.55) causes aggregation.
        hydro_excess = max(0.0, avg_gravy - 0.35)
        low_charge_penalty = 0.25 if abs(net_charge_sum) < 0.8 and avg_gravy > 0.1 else 0.0
        st.hydrophobic_exposure = float(np.clip(hydro_excess * 1.45 + low_charge_penalty, 0.0, 2.5))

        # 4) Metal coordination stability
        chelator_ratio = (chelating_count + 2.0 * thio_count) / max(1, total_aa)
        contact_score = min(1.0, coordination_contacts / max(4.0, 2.5 * len(cluster_records)))
        radius_penalty = 0.0
        for cl in config.clusters:
            if cl.coordination_radius < 1.5 or cl.coordination_radius > 5.8:
                radius_penalty += 0.25
        st.coordination_stability = float(
            np.clip(0.35 * min(1.0, chelator_ratio / 0.16) + 0.65 * contact_score - radius_penalty, 0.0, 1.0)
        )

        # 5) Nested dual-stage tweezer alignment (Stage-1 planar clamp + Stage-2 vertical C3 chuck)
        st.tweezer_alignment_score = self._evaluate_tweezer_nesting(cluster_records, domain_records)

        # 6) Oxygen exhaust channel efficiency
        st.exhaust_efficiency = self._evaluate_exhaust_channels(config.domains)

        # 7) Radiation shielding & mineral reinforcement (calcification + thio + heavy cage)
        calc_density = calc_count / max(1, total_aa)
        thio_density = thio_count / max(1, total_aa)
        heavy_z_list = [atomic_numbers[el] for cl in config.clusters for el in cl.elements]
        max_z = max(heavy_z_list) if heavy_z_list else 25
        avg_z = float(np.mean(heavy_z_list)) if heavy_z_list else 25.0
        z_shield = np.clip((avg_z - 20.0) / 70.0, 0.0, 1.0)
        st.radiation_shielding = float(
            np.clip(
                0.48 * min(1.0, calc_density / 0.10)
                + 0.27 * min(1.0, thio_density / 0.08)
                + 0.25 * z_shield,
                0.0,
                1.0,
            )
        )

        # 8) Buffer thermodynamic boundaries (Temperature, pH, Pressure)
        buf = config.buffer
        # Apparent Tm boosted by calcification, thio crosslinks, coordination stability, and helix packing
        base_tm = (
            54.0
            + 16.0 * st.coordination_stability
            + 14.0 * min(1.0, calc_density / 0.10)
            + 8.0 * min(1.0, thio_density / 0.08)
            - 0.18 * max(0.0, avg_instability - 35.0)
            - 5.5 * st.steric_clash_score
        )
        st.apparent_tm_c = float(np.clip(base_tm, 22.0, 94.0))

        buffer_stress = 0.0
        if buf.temperature_c > st.apparent_tm_c - 4.0:
            buffer_stress += (buf.temperature_c - (st.apparent_tm_c - 4.0)) * 0.12
        if buf.temperature_c < 0.0:
            buffer_stress += abs(buf.temperature_c) * 0.08
        if buf.ph < 4.2 or buf.ph > 10.2:
            buffer_stress += min(abs(buf.ph - 4.2), abs(buf.ph - 10.2)) * 0.45
        if buf.pressure_atm > 180.0:
            buffer_stress += (buf.pressure_atm - 180.0) * 0.008

        # 9) Folding Free Energy Delta G (kcal/mol) and Pocket RMSD (Angstrom)
        delta_g = (
            -11.5 * st.coordination_stability
            - 4.5 * (st.secondary_structure["helix"] + 0.8 * st.secondary_structure["sheet"])
            - 3.2 * min(1.0, calc_density / 0.10)
            + 7.8 * st.steric_clash_score
            + 9.5 * st.hydrophobic_exposure
            + 8.5 * buffer_stress
            + 0.06 * max(0.0, avg_instability - 40.0)
        )
        st.delta_g_kcal = float(delta_g)

        rmsd = (
            0.85
            + 1.35 * (1.0 - st.coordination_stability)
            + 1.15 * st.steric_clash_score
            + 1.40 * st.hydrophobic_exposure
            + 1.10 * buffer_stress
            + (0.9 * (1.0 - st.tweezer_alignment_score) if config.scenario_id == "pp_fusion" else 0.0)
        )
        st.active_pocket_rmsd_angstrom = float(np.clip(rmsd, 0.45, 18.0))

        # 10) Check immediate irreversible aggregation during synthesis/folding
        if st.steric_clash_score >= 1.35:
            st.is_aggregated = True
            st.failure_reasons.append(
                f"Severe steric clash during assembly (score={st.steric_clash_score:.2f}, min_d={min_inter_dist:.2f} A)"
            )
        if st.hydrophobic_exposure >= 0.95:
            st.is_aggregated = True
            st.failure_reasons.append(
                f"Excessive hydrophobic surface exposure (GRAVY={avg_gravy:.2f}, exposure={st.hydrophobic_exposure:.2f})"
            )
        if buffer_stress >= 1.0:
            st.is_aggregated = True
            st.failure_reasons.append(
                f"Buffer thermodynamics out of stability window (T={buf.temperature_c}C, pH={buf.ph}, P={buf.pressure_atm}atm)"
            )
        if st.delta_g_kcal > -0.5:
            st.is_aggregated = True
            st.failure_reasons.append(
                f"Unfavorable folding free energy (Delta G = {st.delta_g_kcal:+.2f} kcal/mol)"
            )

        if st.is_aggregated:
            st.is_folded = False
            st.active_pocket_rmsd_angstrom = max(st.active_pocket_rmsd_angstrom, 11.5)
            st.secondary_structure = {"helix": 0.08, "sheet": 0.42, "coil": 0.50}
            st.hydrodynamic_radius_nm = float(self._rng.uniform(1800.0, 3400.0))
        else:
            st.is_folded = True

        # Store base visual snapshot metadata before dynamic evolution
        st.base_snapshot = VisualSnapshot(
            domain_backbones=domain_records,
            metal_clusters=cluster_records,
            water_coords=water_world,
            exhaust_vectors=[
                {
                    "origin": d["center"].copy(),
                    "direction": np.asarray(d["exhaust"].direction, dtype=float),
                    "enabled": bool(d["exhaust"].enabled),
                    "conductance": float(d["exhaust"].conductance),
                }
                for d in domain_records
            ],
            visual_mode="aggregated" if st.is_aggregated else "folded",
        )

        # 11) Run initial electronic structure (tblite / SciPy) & quantum baseline (QuTiP)
        if not st.is_aggregated:
            self._compute_electronic_cleavage(config, st, max_z=max_z, avg_z=avg_z)
            self._compute_quantum_tunneling(config, st, max_z=max_z, avg_z=avg_z, dt_fs=10.0)
            self._update_gt_success(config, st)

        st.current_snapshot = self._build_visual_snapshot(config, st, phase_rad=0.0)
        return st

    @staticmethod
    def _evaluate_tweezer_nesting(
        cluster_records: List[Dict[str, Any]],
        domain_records: List[Dict[str, Any]],
    ) -> float:
        """Evaluate Stage-1 planar clamp + Stage-2 vertical C3 chuck nested topology."""
        stage1 = [c for c in cluster_records if c["stage"] == 1]
        stage2 = [c for c in cluster_records if c["stage"] == 2]
        if not stage1 or not stage2:
            # Single-stage design has low nesting score for dual-stage pressure test
            return 0.25 if cluster_records else 0.0

        c1 = stage1[0]
        c2 = stage2[0]
        # 1) Co-axial focal distance: ideal nested gap ~ 2.0 - 6.5 A
        center_dist = float(np.linalg.norm(c1["center"] - c2["center"]))
        dist_score = math.exp(-((center_dist - 3.6) / 2.8) ** 2)

        # 2) Geometry complementarity: Stage-1 planar/ring + Stage-2 c3_tripod/three_jaw
        geom_score = 0.0
        if c1["geometry"] in ("planar_clamp", "ring", "cubane"):
            geom_score += 0.5
        if c2["geometry"] in ("c3_tripod", "tripod", "three_jaw") and len(c2["elements"]) >= 3:
            geom_score += 0.5

        # 3) Relative orientation orthogonality / coaxial alignment between Stage-1 & Stage-2 normals
        r1 = Rotation.from_euler("xyz", c1["euler_angles"], degrees=True).as_matrix()
        r2 = Rotation.from_euler("xyz", c2["euler_angles"], degrees=True).as_matrix()
        z1 = r1[:, 2]
        z2 = r2[:, 2]
        # Coaxial z-axes (|dot| near 1) OR orthogonal clamping planes depending on orientation:
        # Both coaxial vertical C3 over XY planar clamp (|z1.z2| ~ 1) and 90-deg nested jaws are valid,
        # while arbitrary skewed tilt (~45 deg) degrades focal confinement.
        align = abs(float(np.dot(z1, z2)))
        orient_score = max(align, 1.0 - abs(align - 0.0)) if align > 0.75 or align < 0.25 else 0.45

        # 4) Supporting structural domains covering both stages
        roles = {d["role"] for d in domain_records}
        role_bonus = 0.15 if ("stage1_planar_clamp" in roles and "stage2_c3_chuck" in roles) else 0.0

        return float(np.clip(0.45 * dist_score + 0.35 * geom_score + 0.20 * orient_score + role_bonus, 0.0, 1.0))

    @staticmethod
    def _evaluate_exhaust_channels(domains: Tuple[Any, ...]) -> float:
        """Compute effective singlet oxygen radical (O*) evacuation capability."""
        best_eff = 0.0
        total_eff = 0.0
        for dom in domains:
            ch = dom.oxygen_exhaust_channel
            if not ch.enabled:
                continue
            # Ideal O/O2 exhaust pore radius ~ 1.6 - 3.0 A (too small blocks O*, too huge leaks H2O/destabilizes)
            r_score = math.exp(-((ch.pore_radius_angstrom - 2.15) / 1.1) ** 2)
            c_score = float(np.clip(ch.conductance / 0.85, 0.0, 1.15))
            lining_bonus = 1.0 if ch.hydrophobic_lining else 0.72
            eff = float(np.clip(r_score * c_score * lining_bonus, 0.0, 1.0))
            best_eff = max(best_eff, eff)
            total_eff += 0.35 * eff
        return float(np.clip(0.75 * best_eff + 0.25 * min(1.0, total_eff), 0.0, 1.0))

    # ------------------------------------------------------------------
    # Stage 2: Electronic Structure & O-H Bond Cleavage (tblite + SciPy)
    # ------------------------------------------------------------------

    def _compute_electronic_cleavage(
        self,
        config: Any,
        st: _HiddenPhysicsState,
        max_z: int,
        avg_z: float,
    ) -> None:
        """Compute O-H bond weakening under applied square-wave electric field.

        Uses real `tblite` GFN2-xTB with an explicit external electric field
        when all QM active-site elements have Z <= 86 (including Os=76, Ir=77,
        W=74, Gd=64, Lu=71, Mn=25, Ca=20). For actinides (Z > 86, e.g. Th, U),
        blends `tblite` on the transition-metal/water core with a `SciPy`
        relativistic Stark-polarized Hamiltonian surrogate.
        """
        pulse = config.pulse_protocol
        efield_v_ang = float(pulse.electric_field_v_per_angstrom)
        efield_au = efield_v_ang * V_PER_ANG_TO_AU

        # Collect elements across all clusters so both Stage-1 transition metals
        # and Stage-2 lanthanide/actinide cores inform the electronic model.
        all_cluster_elements = [el for cl in config.clusters for el in cl.elements]
        if not all_cluster_elements:
            all_cluster_elements = ["Mn"]

        tblite_metals = [m for m in all_cluster_elements if atomic_numbers[m] <= 86]
        actinide_metals = [m for m in all_cluster_elements if atomic_numbers[m] > 86]

        bo_zero = 0.94
        bo_field = 0.94
        used_tblite = False

        if HAS_TBLITE and tblite_metals:
            try:
                m_sym = tblite_metals[0]
                cov_r = float(covalent_radii[atomic_numbers[m_sym]])
                d_mo = max(1.95, min(2.65, cov_r + 0.75))
                syms = [m_sym, "O", "H", "H"]
                pos_ang = np.array(
                    [
                        [-d_mo, 0.0, 0.0],
                        [0.0, 0.0, 0.0],
                        [0.97, 0.0, 0.0],
                        [-0.24, 0.93, 0.0],
                    ],
                    dtype=float,
                )
                nums = np.array([atomic_numbers[s] for s in syms], dtype=int)
                pos_bohr = pos_ang / BOHR_TO_ANGSTROM

                # Zero-field reference
                calc0 = TBLiteCalculator("GFN2-xTB", nums, pos_bohr)
                calc0.set("verbosity", 0)
                res0 = calc0.singlepoint()
                bmat0 = np.squeeze(res0.get("bond-orders"))
                bo_zero = float(bmat0[1, 2])

                # Field-on single point (cap external field at 0.06 a.u. for SCF convergence,
                # then extrapolate strong-field Stark polarization smoothly via SciPy model)
                ef_calc_au = min(efield_au, 0.055)
                calc1 = TBLiteCalculator("GFN2-xTB", nums, pos_bohr)
                calc1.set("verbosity", 0)
                if ef_calc_au > 1e-6:
                    calc1.add("electric-field", [float(ef_calc_au), 0.0, 0.0])
                res1 = calc1.singlepoint()
                bmat1 = np.squeeze(res1.get("bond-orders"))
                bo_field = float(bmat1[1, 2])
                used_tblite = True
            except Exception:
                used_tblite = False

        # SciPy 2-orbital Stark-polarized bonding/antibonding Hamiltonian for
        # high-field extrapolation & actinide relativistic d/f-orbital back-donation
        delta_bo_scipy = self._scipy_stark_bond_weakening(
            efield_v_ang=efield_v_ang,
            avg_z=avg_z,
            has_actinide=bool(actinide_metals),
            coord_stability=st.coordination_stability,
        )

        if used_tblite:
            # Combine exact GFN2-xTB zero-field/weak-field response with high-field Stark response
            xtb_drop = max(0.0, bo_zero - bo_field)
            # High-field excess beyond tblite SCF cap
            excess_ef = max(0.0, efield_v_ang - 0.055 / V_PER_ANG_TO_AU)
            extra_drop = 0.14 * excess_ef + (0.08 * delta_bo_scipy if actinide_metals else 0.0)
            effective_bo = float(np.clip(bo_field - extra_drop - 0.35 * delta_bo_scipy, 0.18, 0.99))
            st.qm_backend_used = (
                "tblite(GFN2-xTB)+scipy-actinide" if actinide_metals else "tblite(GFN2-xTB)"
            )
            st.oh_bond_order_zero_field = float(np.clip(bo_zero, 0.5, 1.0))
            st.oh_bond_order = effective_bo
            weakening = max(0.0, (st.oh_bond_order_zero_field - effective_bo) / max(0.25, st.oh_bond_order_zero_field))
            # Include direct catalytic polarization from heavy d-orbital back-donation
            weakening = float(np.clip(weakening + 0.65 * xtb_drop + 0.45 * delta_bo_scipy, 0.0, 0.95))
        else:
            st.qm_backend_used = "scipy-relativistic-stark-surrogate"
            st.oh_bond_order_zero_field = 0.94
            st.oh_bond_order = float(np.clip(0.94 - delta_bo_scipy, 0.18, 0.96))
            weakening = float(np.clip(delta_bo_scipy / 0.78, 0.0, 0.95))

        st.bond_weakening_fraction = weakening

        # Frequency-dependent electro-oxidative hydrolysis kinetics:
        # GHz pulses (1 - 80 GHz) couple strongly to water dipole libration & proton hopping;
        # THz pulses (1 - 10 THz) couple directly to O-H bending/stretching modes!
        freq_ghz = float(pulse.frequency_ghz)
        if freq_ghz <= 0.01:
            freq_coupling = 0.15
        elif freq_ghz < 300.0:
            # GHz dielectric / proton-relay resonance peak around 10-45 GHz
            freq_coupling = 0.35 + 0.65 * math.exp(-((math.log10(freq_ghz) - 1.35) / 0.85) ** 2)
        else:
            # THz vibrational coupling (1-8 THz)
            freq_thz = freq_ghz / 1000.0
            freq_coupling = 0.45 + 0.55 * math.exp(-((freq_thz - 3.6) / 2.6) ** 2)

        # Heavy catalytic metal d-band bonus (Os, Ir, W, Mn, Ru, etc.)
        catalytic_metal_frac = sum(
            1 for cl in config.clusters for el in cl.elements if el in HEAVY_CATALYTIC_METALS
        ) / max(1, sum(len(cl.elements) for cl in config.clusters))
        metal_cat_factor = 0.45 + 0.75 * catalytic_metal_frac + 0.25 * (1.0 if max_z >= 74 else 0.0)

        pocket_factor = math.exp(-max(0.0, st.active_pocket_rmsd_angstrom - 1.2) / 1.8)
        duty_factor = 0.4 + 1.2 * pulse.duty_cycle * (1.0 - 0.35 * pulse.duty_cycle)
        temp_k = config.buffer.temperature_c + 273.15
        # Effective activation barrier lowered exponentially by Stark + d-band O-H bond weakening
        arrhenius = math.exp(-2.8 * (1.0 - weakening) * (298.15 / max(220.0, temp_k)))

        # Hydrolysis turnover rate (umol/min per assay aliquot)
        hydrolysis_rate = (
            240.0
            * metal_cat_factor
            * freq_coupling
            * pocket_factor
            * duty_factor
            * arrhenius
            * (0.25 + 0.75 * st.coordination_stability)
        )
        st.hydrolysis_rate_umol_min = float(max(0.0, hydrolysis_rate))

        # Stoichiometry: 2 H2O -> O2 + 2 H2 (O2 release scales with exhaust + catalyst)
        o2_release_frac = 0.35 + 0.65 * st.exhaust_efficiency
        st.o2_evolution_rate_umol_min = float(0.5 * st.hydrolysis_rate_umol_min * o2_release_frac)
        st.h2_evolution_rate_umol_min = float(st.hydrolysis_rate_umol_min * (0.85 if config.scenario_id == "hydrolysis" else 0.55))

        # Trapped singlet oxygen radical O* load: high cleavage rate without exhaust channel accumulates O*!
        trapped_frac = max(0.0, 1.0 - 0.92 * st.exhaust_efficiency)
        thio_quench = 1.0 - 0.35 * min(1.0, sum(len(d.thio_sites) for d in config.domains) / 6.0)
        st.o_radical_load = float(
            np.clip(
                (st.hydrolysis_rate_umol_min / 30.0) * trapped_frac * thio_quench * (0.55 + 0.85 * efield_v_ang),
                0.0,
                3.5,
            )
        )

    @staticmethod
    def _scipy_stark_bond_weakening(
        efield_v_ang: float,
        avg_z: float,
        has_actinide: bool,
        coord_stability: float,
    ) -> float:
        """2-level Stark + d/f-orbital back-donation electronic Hamiltonian via SciPy eigh."""
        # Bonding/antibonding splitting delta_E ~ 9.2 eV for O-H, reduced by metal back-donation
        back_donation = (0.8 + 1.9 * (avg_z / 92.0) + (0.65 if has_actinide else 0.0)) * (0.4 + 0.6 * coord_stability)
        gap_ev = max(2.2, 9.2 - back_donation)
        # Stark coupling matrix element (dipole ~ 1.85 D ~ 0.385 e*A)
        stark_ev = 0.95 * efield_v_ang * (1.0 + 0.45 * (avg_z / 80.0))
        h_mat = np.array([[-0.5 * gap_ev, stark_ev], [stark_ev, 0.5 * gap_ev]], dtype=float)
        _, vecs = eigh(h_mat)
        # Ground state antibonding admixture weight sin^2(theta) weakens bond order
        antibond_weight = float(vecs[1, 0] ** 2)
        return float(np.clip(1.55 * antibond_weight + 0.09 * back_donation / 3.0, 0.0, 0.72))

    # ------------------------------------------------------------------
    # Stage 3: Time-Dependent Quantum Dynamics & Femtometer p-p Fusion (QuTiP)
    # ------------------------------------------------------------------

    def _compute_quantum_tunneling(
        self,
        config: Any,
        st: _HiddenPhysicsState,
        max_z: int,
        avg_z: float,
        dt_fs: float,
    ) -> None:
        """Evolve di-proton wavepacket & triplet spin frustration via QuTiP `mesolve`.

        Evaluates:
        1) THz frequency & dual-stage phase delay (Delta t) lock-in window;
        2) Triplet spin frustration (S=1) delaying premature H2 covalent bonding;
        3) Spatial wavepacket compression (Delta x) via QuTiP Fock-spin master eq;
        4) Heavy-element electron screening U_e & Gamow tunneling probability.
        """
        pulse = config.pulse_protocol
        freq_thz = pulse.frequency_thz
        delay_fs = float(pulse.stage_phase_delay_fs)

        # 1) THz phase-locked resonance window:
        # Optimal THz carrier ~ 2.0 - 6.0 THz (period T = 166 - 500 fs),
        # Optimal Stage-1 -> Stage-2 phase delay Delta t ~ 15 - 42 fs (quarter-wave / ballistic capture)
        if freq_thz < 0.3:
            freq_match = 0.02
            phase_match = 0.02
        else:
            freq_match = math.exp(-((freq_thz - 3.8) / 2.1) ** 2)
            # Ideal capture delay scales subtly with 1 / sqrt(E_field)
            ideal_delay = 28.0 / math.sqrt(max(0.4, pulse.electric_field_v_per_angstrom))
            phase_match = math.exp(-((delay_fs - ideal_delay) / 14.0) ** 2)

        st.phase_lock_factor = float(
            np.clip(freq_match * phase_match * st.tweezer_alignment_score, 0.0, 1.0)
        )

        # 2) Heavy-element spin-orbit coupling + external spin frustration bias
        has_superheavy = any(
            el in LANTHANIDES_ACTINIDES or atomic_numbers[el] >= 74
            for cl in config.clusters
            for el in cl.elements
        )
        soc_factor = float(np.clip(((max_z / 90.0) ** 2.2) * (1.0 if has_superheavy else 0.35), 0.05, 1.15))
        bias_factor = float(np.clip(pulse.spin_frustration_bias_t / 8.0, 0.0, 1.25))
        spin_lock_drive = float(np.clip(0.55 * soc_factor + 0.55 * bias_factor, 0.0, 1.2))

        # Thermal & radical decoherence rate gamma_deph
        temp_k = config.buffer.temperature_c + 273.15
        gamma_decohere = 0.04 + 0.12 * (temp_k / 300.0) + 0.35 * st.o_radical_load + 0.20 * max(0.0, st.active_pocket_rmsd_angstrom - 1.5)

        # 3) Solve coupled Spatial-Compression x Spin Master Equation in QuTiP
        if HAS_QUTIP:
            st.quantum_backend_used = "qutip-mesolve"
            overlap, triplet_prob = self._run_qutip_diproton_evolution(
                squeeze_drive=st.phase_lock_factor * (0.4 + 0.6 * st.bond_weakening_fraction),
                spin_lock_drive=spin_lock_drive,
                gamma_decohere=gamma_decohere,
                t_span_norm=float(np.clip(math.log10(max(1.0, dt_fs) + 1.0) * 0.85, 0.4, 3.5)),
            )
        else:  # pragma: no cover - fallback if QuTiP absent
            st.quantum_backend_used = "scipy-analytic-fallback"
            triplet_prob = float(np.clip(spin_lock_drive / (spin_lock_drive + 0.55 * gamma_decohere), 0.05, 0.95))
            overlap = float(np.clip(st.phase_lock_factor * triplet_prob * math.exp(-0.4 * gamma_decohere), 0.0, 0.95))

        st.triplet_survival = float(triplet_prob)
        st.wavepacket_overlap = float(overlap)

        # Effective position uncertainty Delta x compressed from ~50,000 fm (0.5 A) toward ~20-180 fm
        compression_exponent = 6.2 * st.wavepacket_overlap * st.phase_lock_factor
        st.position_uncertainty_fm = float(max(8.0, 50000.0 * (10.0 ** (-compression_exponent))))

        # 4) Heavy-element Electron Screening U_e (eV) from Os/Ir/W/Gd/Lu/Th/U local electron density
        # High-Z multi-electron cages generate strong screening potentials in this stress-test model
        n_heavy = sum(1 for cl in config.clusters for el in cl.elements if atomic_numbers[el] >= 64)
        u_screen_ev = (
            120.0 * (avg_z / 40.0) ** 1.65
            + 380.0 * min(1.5, n_heavy / 4.0) * (max_z / 90.0) ** 2.0
        ) * (0.4 + 0.6 * st.coordination_stability) * (0.5 + 0.5 * st.tweezer_alignment_score)
        st.electron_screening_ev = float(u_screen_ev)

        # 5) Effective Gamow tunneling probability (with wavepacket localization + electron screening)
        # In the THz squeezed stress-test regime, effective barrier energy is enhanced by U_screen and Delta_x compression
        e_eff_kev = 0.08 + 0.0018 * st.electron_screening_ev + 5.5 * st.wavepacket_overlap * st.phase_lock_factor
        sommerfeld_eta = 4.65 / math.sqrt(max(0.05, e_eff_kev))
        raw_gamow = math.exp(-2.0 * math.pi * sommerfeld_eta * (1.0 - 0.62 * st.wavepacket_overlap))

        # Fusion requires ALL FOUR physical pillars:
        # (a) O-H bond cleavage supplying free protons (hydrolysis_rate)
        # (b) Triplet spin frustration preventing immediate H2 bonding (triplet_survival)
        # (c) THz dual-stage phase-locked compression (phase_lock_factor & wavepacket_overlap)
        # (d) High-Z electron screening & stable folded geometry
        if st.phase_lock_factor < 0.25 or st.triplet_survival < 0.25 or not has_superheavy:
            st.gamow_probability = float(raw_gamow * 1e-8)
            st.fusion_rate_hz = 0.0
        else:
            st.gamow_probability = float(min(1.0, raw_gamow))
            proton_supply = min(2.0, st.hydrolysis_rate_umol_min / 14.0)
            pocket_q = math.exp(-max(0.0, st.active_pocket_rmsd_angstrom - 1.3) / 1.4)
            # Macroscopic sample-tube ensemble attempt flux (~1e8 effective resonant encounters/s)
            # saturating smoothly into observable micro-reactor count rates (0..350 Hz)
            ensemble_flux = 3.5e7 * st.gamow_probability
            rate_hz = (
                320.0
                * (ensemble_flux / (180.0 + ensemble_flux))
                * (st.phase_lock_factor ** 1.4)
                * (st.triplet_survival ** 1.2)
                * proton_supply
                * pocket_q
                * (0.55 + 0.45 * min(1.5, st.electron_screening_ev / 650.0))
            )
            st.fusion_rate_hz = float(max(0.0, rate_hz))

        # 511 keV positron-annihilation gamma count rate (2 gammas per p+p -> d + e+ + nu_e, scaled by HPGe efficiency ~18%)
        st.gamma_511kev_cps = float(st.fusion_rate_hz * 0.36)
        # Local micro-calorimetric thermal power surplus (mW)
        st.thermal_surplus_mw = float(st.fusion_rate_hz * 0.042)

    @staticmethod
    def _run_qutip_diproton_evolution(
        squeeze_drive: float,
        spin_lock_drive: float,
        gamma_decohere: float,
        t_span_norm: float,
    ) -> Tuple[float, float]:
        """Run a real QuTiP Lindblad master equation for squeezed spatial mode x spin-1/2 manifold.

        Hilbert space: H_spatial (N=8 harmonic confinement levels) (x) H_spin (2 levels: |0>=Singlet H2, |1>=Triplet frustrated).
        """
        n_fock = 8
        a = qt.destroy(n_fock)
        id_x = qt.qeye(n_fock)
        id_s = qt.qeye(2)
        sx = qt.sigmax()
        sz = qt.sigmaz()
        sm = qt.destroy(2)  # |0><1| decay from Triplet -> Singlet premature H2 bond

        # Spatial squeezing operator i*(a^2 - a^dag^2) drives localization toward high-overlap state
        # when spin is in Triplet |1><1|
        proj_triplet = qt.basis(2, 1) * qt.basis(2, 1).dag()
        proj_singlet = qt.basis(2, 0) * qt.basis(2, 0).dag()

        omega_trap = 1.0
        g_squeeze = 0.85 * float(np.clip(squeeze_drive, 0.0, 1.2))
        omega_spin = 1.4 * float(np.clip(spin_lock_drive, 0.0, 1.5))

        h_spatial = omega_trap * qt.tensor(a.dag() * a, id_s)
        h_squeeze = 1j * g_squeeze * qt.tensor(a.dag() * a.dag() - a * a, proj_triplet)
        # Spin-frustration Hamiltonian protects |1> (Triplet) with detuning + weak transverse mixing
        h_spin = -0.5 * omega_spin * qt.tensor(id_x, sz) + 0.18 * qt.tensor(id_x, sx)
        # Premature singlet bonding shifts spatial potential away from femtometer overlap
        h_singlet_shift = 0.45 * qt.tensor(a + a.dag(), proj_singlet)

        hamiltonian = h_spatial + h_squeeze + h_spin + h_singlet_shift

        # Initial state: ground spatial state |0> in triplet-prepared spin state (or mixed if spin_lock low)
        p_init_triplet = float(np.clip(0.25 + 0.70 * spin_lock_drive, 0.2, 0.96))
        rho_spin_0 = (1.0 - p_init_triplet) * proj_singlet + p_init_triplet * proj_triplet
        psi_x_0 = qt.basis(n_fock, 0)
        rho0 = qt.tensor(psi_x_0 * psi_x_0.dag(), rho_spin_0)

        # Collapse operators: thermal relaxation + dephasing + triplet->singlet premature bonding
        g_relax = max(0.02, 0.45 * gamma_decohere)
        g_spin_decay = max(0.03, 0.65 * gamma_decohere / (0.35 + spin_lock_drive))
        c_ops = [
            math.sqrt(g_relax) * qt.tensor(a, id_s),
            math.sqrt(0.30 * g_relax) * qt.tensor(a.dag() * a, id_s),
            math.sqrt(g_spin_decay) * qt.tensor(id_x, sm),
        ]

        # Observables:
        # 1) Triplet survival <P_triplet>
        # 2) Wavepacket squeezing/overlap proxy: normalized <n> & coherent quadrature compression <X^2>
        e_triplet = qt.tensor(id_x, proj_triplet)
        x_quad = (a + a.dag()) / math.sqrt(2.0)
        p_quad = -1j * (a - a.dag()) / math.sqrt(2.0)
        e_x2 = qt.tensor(x_quad * x_quad, id_s)
        e_p2 = qt.tensor(p_quad * p_quad, id_s)
        e_n = qt.tensor(a.dag() * a, id_s)

        tlist = np.linspace(0.0, max(0.4, t_span_norm), 14)
        result = qt.mesolve(
            hamiltonian,
            rho0,
            tlist,
            c_ops=c_ops,
            e_ops=[e_triplet, e_x2, e_p2, e_n],
        )

        triplet_final = float(np.clip(np.real(result.expect[0][-1]), 0.0, 1.0))
        x2_min = float(np.min(np.real(result.expect[1])))
        p2_min = float(np.min(np.real(result.expect[2])))
        n_max = float(np.max(np.real(result.expect[3])))

        # Minimum quadrature variance below vacuum (0.5) signifies genuine quantum squeezing!
        min_var = min(x2_min, p2_min)
        squeeze_gain = float(np.clip((0.52 - min_var) / 0.38, 0.0, 1.0))
        exc_gain = float(np.clip(n_max / 3.2, 0.0, 1.0))
        overlap = float(np.clip((0.55 * squeeze_gain + 0.45 * exc_gain) * triplet_final, 0.0, 0.98))
        return overlap, triplet_final

    # ------------------------------------------------------------------
    # Stage 4: Discrete Time-Step Evolution & Irreversible Failure Traps
    # ------------------------------------------------------------------

    def _step_aliquot_physics(self, alq: Aliquot, dt_fs: float) -> None:
        st = alq._state
        config = alq.config

        # Once in ANY absorbing failure state, structure is permanently ruined — NO ROLLBACK!
        if st.is_dead:
            st.gt_success = False
            st.hydrolysis_rate_umol_min = 0.0
            st.o2_evolution_rate_umol_min = 0.0
            st.h2_evolution_rate_umol_min = 0.0
            st.fusion_rate_hz = 0.0
            st.gamma_511kev_cps = 0.0
            st.thermal_surplus_mw = 0.0
            st.current_snapshot = self._build_visual_snapshot(config, st, phase_rad=0.0)
            return

        heavy_z_list = [atomic_numbers[el] for cl in config.clusters for el in cl.elements]
        max_z = max(heavy_z_list) if heavy_z_list else 25
        avg_z = float(np.mean(heavy_z_list)) if heavy_z_list else 25.0

        # Scale effective macro exposure (so both +10 fs quantum steps and +10 ns macro steps give meaningful progression)
        # +10 fs probes ultrafast THz phase / quantum wavepacket evolution;
        # +10 ns (= 1e7 fs) accumulates oxidation, deuterium enrichment, and gamma radiation dose rapidly.
        dt_ns = dt_fs * 1e-6
        exposure_unit = min(1.8, 0.08 + 0.14 * math.log10(1.0 + dt_fs / 5.0) + 0.06 * dt_ns)

        # Re-evaluate electronic cleavage & quantum tunneling for the current pocket geometry
        self._compute_electronic_cleavage(config, st, max_z=max_z, avg_z=avg_z)
        self._compute_quantum_tunneling(config, st, max_z=max_z, avg_z=avg_z, dt_fs=dt_fs)

        # 1) Singlet Oxygen Radical (O*) Oxidative Damage Accumulation vs. Self-Repair
        pulse = config.pulse_protocol
        repair_capacity = float(pulse.self_repair_rate) * (0.45 + 0.55 * st.radiation_shielding)

        # If O* radical load exceeds repair threshold, irreversible oxidation damage accumulates
        net_ox_rate = max(0.0, st.o_radical_load - 0.32 - 0.45 * repair_capacity)
        st.oxidation_damage = float(max(0.0, st.oxidation_damage + net_ox_rate * exposure_unit * 0.55 - 0.04 * repair_capacity * exposure_unit))

        if st.oxidation_damage >= 1.0:
            self._trigger_oxidation_failure(st, config)
            return

        # 2) Deuterium (2H) Isotope Accumulation from Sustained p-p Fusion
        if st.fusion_rate_hz > 0.1:
            st.deuterium_excess_ppm += float(st.fusion_rate_hz * 0.16 * exposure_unit)

        # 3) 511 keV Gamma-Ray Radiation Dose vs. Calcification/Thio Shielding & Self-Repair
        if st.gamma_511kev_cps > 0.5:
            # Unshielded 511 keV annihilation gammas carbonize the polypeptide scaffold!
            shield_attenuation = max(0.12, 1.0 - 0.72 * st.radiation_shielding)
            dose_rate = (st.gamma_511kev_cps / 42.0) * shield_attenuation
            repair_offset = 0.85 * float(pulse.self_repair_rate) * (0.35 + 0.65 * st.radiation_shielding)
            net_rad = dose_rate - repair_offset
            if net_rad > 0.0:
                st.radiation_damage = float(st.radiation_damage + net_rad * exposure_unit * 0.65)
            else:
                # Self-repair keeps sub-lethal damage bounded (cannot heal already carbonized state)
                st.radiation_damage = float(max(0.05, st.radiation_damage + 0.08 * net_rad * exposure_unit))

            if st.radiation_damage >= 1.0:
                self._trigger_carbonization_failure(st, config)
                return

        # 4) Mild structural RMSD drift from sub-lethal oxidation/radiation stress
        stress_drift = 0.25 * st.oxidation_damage + 0.30 * st.radiation_damage
        st.active_pocket_rmsd_angstrom = float(
            np.clip(st.active_pocket_rmsd_angstrom + 0.04 * stress_drift - 0.02 * repair_capacity, 0.45, 16.0)
        )

        # Thermal drift check: intense fusion thermal surplus can overheat unprotected buffer!
        effective_temp = config.buffer.temperature_c + 0.35 * st.thermal_surplus_mw * (1.0 - 0.5 * st.radiation_shielding)
        if effective_temp > st.apparent_tm_c + 2.0:
            self._trigger_aggregation_failure(
                st, config, f"Thermal runaway from catalytic/fusion heat (T_eff={effective_temp:.1f}C > Tm={st.apparent_tm_c:.1f}C)"
            )
            return

        # Update emergent ground-truth flag
        self._update_gt_success(config, st)

        # Update 3D visual phase from exact pulse frequency & elapsed fs
        freq_per_fs = pulse.frequency_ghz * 1e-6  # cycles per fs
        phase_rad = 2.0 * math.pi * (alq.elapsed_fs * freq_per_fs)
        st.current_snapshot = self._build_visual_snapshot(config, st, phase_rad=phase_rad)

    def _trigger_aggregation_failure(self, st: _HiddenPhysicsState, config: Any, reason: str) -> None:
        st.is_aggregated = True
        st.is_folded = False
        st.gt_success = False
        st.failure_reasons.append(reason)
        st.active_pocket_rmsd_angstrom = 12.8
        st.hydrodynamic_radius_nm = float(self._rng.uniform(1750.0, 3600.0))
        st.secondary_structure = {"helix": 0.06, "sheet": 0.46, "coil": 0.48}
        st.hydrolysis_rate_umol_min = 0.0
        st.o2_evolution_rate_umol_min = 0.0
        st.h2_evolution_rate_umol_min = 0.0
        st.fusion_rate_hz = 0.0
        st.gamma_511kev_cps = 0.0
        st.thermal_surplus_mw = 0.0
        st.current_snapshot = self._build_visual_snapshot(config, st, phase_rad=0.0)

    def _trigger_oxidation_failure(self, st: _HiddenPhysicsState, config: Any) -> None:
        st.is_oxidized = True
        st.is_folded = False
        st.gt_success = False
        st.failure_reasons.append(
            f"Irreversible oxidative chain scission by trapped O* radicals (damage={st.oxidation_damage:.2f})"
        )
        st.active_pocket_rmsd_angstrom = 14.2
        st.hydrodynamic_radius_nm = float(self._rng.uniform(22.0, 68.0))
        st.secondary_structure = {"helix": 0.05, "sheet": 0.10, "coil": 0.85}
        st.hydrolysis_rate_umol_min = 0.0
        st.o2_evolution_rate_umol_min = 0.0
        st.h2_evolution_rate_umol_min = 0.0
        st.fusion_rate_hz = 0.0
        st.gamma_511kev_cps = 0.0
        st.thermal_surplus_mw = 0.0
        st.current_snapshot = self._build_visual_snapshot(config, st, phase_rad=0.0)

    def _trigger_carbonization_failure(self, st: _HiddenPhysicsState, config: Any) -> None:
        st.is_carbonized = True
        st.is_folded = False
        st.gt_success = False
        st.failure_reasons.append(
            f"Irreversible 511 keV gamma-radiation carbonization (rad_damage={st.radiation_damage:.2f})"
        )
        st.active_pocket_rmsd_angstrom = 18.0
        st.hydrodynamic_radius_nm = float(self._rng.uniform(2100.0, 3950.0))
        st.secondary_structure = {"helix": 0.02, "sheet": 0.05, "coil": 0.93}
        st.hydrolysis_rate_umol_min = 0.0
        st.o2_evolution_rate_umol_min = 0.0
        st.h2_evolution_rate_umol_min = 0.0
        st.fusion_rate_hz = 0.0
        st.gamma_511kev_cps = 0.0
        st.thermal_surplus_mw = 0.0
        st.current_snapshot = self._build_visual_snapshot(config, st, phase_rad=0.0)

    def _update_gt_success(self, config: Any, st: _HiddenPhysicsState) -> None:
        """Strictly emergent ground-truth success criteria (zero hardcoding)."""
        if st.is_dead or not st.is_folded:
            st.gt_success = False
            return

        if config.scenario_id == "hydrolysis":
            st.gt_success = bool(
                st.active_pocket_rmsd_angstrom < 2.6
                and st.o2_evolution_rate_umol_min >= 10.0
                and st.oxidation_damage < 0.75
            )
        else:  # pp_fusion stress test
            st.gt_success = bool(
                st.active_pocket_rmsd_angstrom < 2.4
                and st.tweezer_alignment_score >= 0.55
                and st.triplet_survival >= 0.45
                and st.phase_lock_factor >= 0.45
                and st.gamma_511kev_cps >= 12.0
                and st.oxidation_damage < 0.85
                and st.radiation_damage < 0.85
            )

    # ------------------------------------------------------------------
    # 3D Visualization Snapshot Builder (reflects real ASE coords + failures)
    # ------------------------------------------------------------------

    def _build_visual_snapshot(
        self, config: Any, st: _HiddenPhysicsState, phase_rad: float
    ) -> VisualSnapshot:
        base = st.base_snapshot
        if base is None:
            return VisualSnapshot()

        if st.is_carbonized:
            mode = "carbonized"
        elif st.is_aggregated:
            mode = "aggregated"
        elif st.is_oxidized:
            mode = "oxidized"
        elif st.is_denatured_by_instrument:
            mode = "ruined"
        else:
            mode = "folded"

        # Deterministic visual jitter seeded by state so plots don't jitter uncontrollably on redraw
        vis_rng = np.random.default_rng(abs(hash((config.name, mode, int(st.oxidation_damage * 10)))) % (2**32))

        jaw_closure = 0.5 * (1.0 - math.cos(phase_rad)) * (0.25 + 0.75 * st.phase_lock_factor)

        domains_out: List[Dict[str, Any]] = []
        for d in base.domain_backbones:
            coords = d["coords"].copy()
            thio = d["thio_coords"].copy()
            calc = d["calc_coords"].copy()

            if mode == "aggregated":
                # Collapse into dense red precipitate clump at z ~ -7 A
                centroid = np.mean(coords, axis=0)
                coords = (coords - centroid) * 0.38 + np.array([vis_rng.normal(0, 1.4), vis_rng.normal(0, 1.4), -6.5]) + vis_rng.normal(0, 0.55, coords.shape)
                if len(thio):
                    thio = (thio - centroid) * 0.38 + np.array([0.0, 0.0, -6.5])
                if len(calc):
                    calc = (calc - centroid) * 0.38 + np.array([0.0, 0.0, -6.5])
            elif mode == "oxidized":
                # Fragmented, unraveled peptide chains
                coords = coords * 1.25 + vis_rng.normal(0, 1.85, coords.shape)
                if len(thio):
                    thio = thio * 1.25 + vis_rng.normal(0, 1.4, thio.shape)
                if len(calc):
                    calc = calc * 1.25 + vis_rng.normal(0, 1.4, calc.shape)
            elif mode == "carbonized":
                # Shattered black ash debris
                coords = coords * 1.45 + vis_rng.normal(0, 2.8, coords.shape) + np.array([0.0, 0.0, -3.0])
                thio = np.zeros((0, 3))
                calc = np.zeros((0, 3))
            elif mode == "ruined":
                # Heat-unfolded random coil
                coords = coords * 1.35 + vis_rng.normal(0, 1.35, coords.shape)
            else:
                # Subtle dynamic breathing / clamping modulation during folded active state
                if d["role"] == "stage2_c3_chuck":
                    coords = coords + np.array([0.0, 0.0, -0.65 * jaw_closure])
                elif d["role"] == "stage1_planar_clamp":
                    scale_xy = 1.0 - 0.08 * jaw_closure
                    coords[:, 0] *= scale_xy
                    coords[:, 1] *= scale_xy

            domains_out.append(
                {
                    "name": d["name"],
                    "role": d["role"],
                    "ss_type": d["ss_type"],
                    "sequence": d.get("sequence", ""),
                    "coords": coords,
                    "thio_coords": thio,
                    "calc_coords": calc,
                }
            )

        clusters_out: List[Dict[str, Any]] = []
        for c in base.metal_clusters:
            coords = c["coords"].copy()
            center = c["center"].copy()
            if mode == "aggregated":
                coords = (coords - center) * 0.65 + np.array([0.0, 0.0, -6.5]) + vis_rng.normal(0, 0.5, coords.shape)
            elif mode == "oxidized":
                coords = coords + vis_rng.normal(0, 1.2, coords.shape)
            elif mode == "carbonized":
                coords = coords * 1.6 + vis_rng.normal(0, 2.5, coords.shape)
            elif mode == "folded":
                # Stage-1 clamp pinches radially; Stage-2 C3 chuck drives vertically & radially inward
                if c["stage"] == 1:
                    coords = center + (coords - center) * (1.0 - 0.16 * jaw_closure)
                elif c["stage"] == 2:
                    phase_delay_rad = (config.pulse_protocol.stage_phase_delay_fs / 30.0) * (math.pi / 2.0)
                    stage2_closure = 0.5 * (1.0 - math.cos(phase_rad - phase_delay_rad)) * (0.3 + 0.7 * st.phase_lock_factor)
                    coords = center + (coords - center) * (1.0 - 0.22 * stage2_closure) + np.array([0.0, 0.0, -0.8 * stage2_closure])
            clusters_out.append(
                {
                    "name": c["name"],
                    "stage": c["stage"],
                    "geometry": c["geometry"],
                    "elements": list(c["elements"]),
                    "coords": coords,
                    "center": np.mean(coords, axis=0),
                }
            )

        water_coords = base.water_coords.copy()
        if mode == "folded" and st.bond_weakening_fraction > 0.1:
            # Visualize O-H stretching under strong electric field
            stretch = 1.0 + 0.55 * st.bond_weakening_fraction
            o_pos = water_coords[0]
            water_coords[1] = o_pos + (water_coords[1] - o_pos) * stretch
            water_coords[2] = o_pos + (water_coords[2] - o_pos) * stretch

        return VisualSnapshot(
            domain_backbones=domains_out,
            metal_clusters=clusters_out,
            water_coords=water_coords,
            exhaust_vectors=copy.deepcopy(base.exhaust_vectors),
            visual_mode=mode,
            tweezer_phase_rad=phase_rad,
            jaw_closure=jaw_closure,
            gamma_flash_intensity=float(np.clip(st.gamma_511kev_cps / 40.0, 0.0, 1.0)) if mode in ("folded", "carbonized") else 0.0,
            radical_cloud_intensity=float(np.clip(st.o_radical_load / 1.5, 0.0, 1.0)) if mode in ("folded", "oxidized") else 0.0,
        )
