"""Radiation operations group: tunable `particle_source` & `ray_source`."""

from __future__ import annotations

from typing import Tuple


class RadiationOpsMixin:
    """Operation group for particle-beam and electromagnetic/ionizing ray sources."""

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
