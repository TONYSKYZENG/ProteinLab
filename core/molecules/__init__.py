"""Modular `core.molecules` package for unified preset, formula, and 3D ASE molecules."""

from core.molecules.parser import (
    ISOTOPE_ALIASES,
    build_3d_molecule_geometry,
    infer_bonds_from_geometry,
    make_molecule,
    parse_formula_composition,
)
from core.molecules.registry import (
    PRESET_MOLECULES,
    list_known_molecules,
    register_molecule,
    resolve_molecule,
)
from core.molecules.similarity import molecule_similarity
from core.molecules.spec import MoleculeSpec

__all__ = [
    "MoleculeSpec",
    "ISOTOPE_ALIASES",
    "PRESET_MOLECULES",
    "parse_formula_composition",
    "infer_bonds_from_geometry",
    "build_3d_molecule_geometry",
    "make_molecule",
    "register_molecule",
    "list_known_molecules",
    "resolve_molecule",
    "molecule_similarity",
]
