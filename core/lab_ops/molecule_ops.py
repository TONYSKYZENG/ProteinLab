"""Molecule placement & removal operation group (unified preset, formula, & ASE Atoms)."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple, Union

from ase import Atoms

from core.molecules import MoleculeSpec


class MoleculeOpsMixin:
    """Operation group for spatially placing and clearing multi-atom molecules."""

    def place_molecule(
        self,
        molecule: Union[str, MoleculeSpec, Atoms, Dict[str, Any]],
        dose: float = 10.0,
        position: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        """Place a specific dose of a preset or user-defined multi-atom molecule at `position`."""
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
        molecule: Union[str, MoleculeSpec, Atoms, Dict[str, Any]],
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
