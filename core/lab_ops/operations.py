"""Unified `LabOperations` facade combining all operation groups + `parallel()`."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import numpy as np

from core.instruments import InstrumentSuite
from core.lab_ops.chamber import ReactionChamber
from core.lab_ops.environment import EnvironmentOpsMixin
from core.lab_ops.instrument_ops import InstrumentOpsMixin
from core.lab_ops.molecule_ops import MoleculeOpsMixin
from core.lab_ops.radiation import RadiationOpsMixin
from core.molecules import resolve_molecule


class LabOperations(
    RadiationOpsMixin,
    MoleculeOpsMixin,
    EnvironmentOpsMixin,
    InstrumentOpsMixin,
):
    """Unified Core API for environment stimuli, `parallel()` blocks, and instruments."""

    def __init__(
        self,
        chamber: ReactionChamber,
        instruments: Optional[InstrumentSuite] = None,
        validator: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        self._chamber = chamber
        self._instruments = instruments
        self._validator = validator
        self._parallel_depth = 0
        self._parallel_queue: List[Tuple[str, Dict[str, Any]]] = []

    @property
    def chamber(self) -> ReactionChamber:
        return self._chamber

    @contextmanager
    def parallel(self) -> Iterator[None]:
        """Execute all operations inside this `with` block simultaneously."""
        self._parallel_depth += 1
        try:
            yield
        finally:
            self._parallel_depth -= 1
            if self._parallel_depth == 0:
                self._flush_parallel_queue()

    def _enqueue_or_execute(self, kind: str, payload: Dict[str, Any]) -> None:
        if self._validator is not None:
            self._validator(kind, payload)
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
                desc_parts.append(
                    f"place({spec.name}[{spec.atom_count}atoms], dose={p['dose']}, pos={p['position']})"
                )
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

        eff_dur = max(durations) if durations else 0.1
        self._chamber.apply_coupled_step(
            duration_ns=eff_dur,
            particle_events=particle_events,
            ray_events=ray_events,
        )
        prefix = "[PARALLEL]" if is_parallel else "[STEP]"
        self._chamber.ops_log.append(f"{prefix} " + " || ".join(desc_parts))
