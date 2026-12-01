"""Molecular specification dataclass (`MoleculeSpec`) with 3D multi-atom structure."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Tuple

from ase import Atoms


@dataclass(frozen=True)
class MoleculeSpec:
    """Unified molecular representation for preset, ASE, and user-defined molecules.

    Supports both single atoms (e.g. O*, He4) and full multi-atom 3D molecules
    (e.g. H2O, H2O2, C2H5OH, Ca(OH)2, ase.Atoms) with atom symbols, 3D local
    coordinates, and covalent bond connectivity.
    """

    name: str
    formula: str
    composition: Tuple[Tuple[str, int], ...]
    molecular_weight: float
    isotope_tag: str = ""
    category: str = "neutral"
    reactivity: float = 0.2
    oxidative_power: float = 0.0
    ph_shift_per_mm: float = 0.0
    fingerprint: Tuple[float, ...] = field(default_factory=tuple)
    atom_symbols: Tuple[str, ...] = field(default_factory=tuple)
    local_positions: Tuple[Tuple[float, float, float], ...] = field(default_factory=tuple)
    bonds: Tuple[Tuple[int, int], ...] = field(default_factory=tuple)

    @property
    def atom_count(self) -> int:
        return len(self.atom_symbols) if self.atom_symbols else sum(c for _, c in self.composition)

    @property
    def is_single_atom(self) -> bool:
        return self.atom_count == 1

    @property
    def canonical_formula(self) -> str:
        parts = []
        for sym, cnt in sorted(self.composition):
            parts.append(f"{sym}{cnt if cnt > 1 else ''}")
        base = "".join(parts)
        return f"{base}[{self.isotope_tag}]" if self.isotope_tag else base

    def to_ase_atoms(self, center: Tuple[float, float, float] = (0.0, 0.0, 0.0)) -> Atoms:
        """Instantiate a 3D `ase.Atoms` molecule translated to `center`."""
        symbols = list(self.atom_symbols)
        if not symbols:
            for sym, cnt in self.composition:
                symbols.extend([sym] * cnt)
        if self.local_positions and len(self.local_positions) == len(symbols):
            pos = [[x + center[0], y + center[1], z + center[2]] for x, y, z in self.local_positions]
        else:
            pos = [[center[0], center[1], center[2]] for _ in symbols]
        return Atoms(symbols=symbols, positions=pos)
