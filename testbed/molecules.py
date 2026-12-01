"""Backwards-compatible re-export of unified molecule API from `core.molecules`."""

from core.molecules import (
    ISOTOPE_ALIASES,
    PRESET_MOLECULES,
    MoleculeSpec,
    list_known_molecules,
    make_molecule,
    molecule_similarity,
    parse_formula_composition,
    register_molecule,
    resolve_molecule,
)

__all__ = [
    "ISOTOPE_ALIASES",
    "PRESET_MOLECULES",
    "MoleculeSpec",
    "list_known_molecules",
    "make_molecule",
    "molecule_similarity",
    "parse_formula_composition",
    "register_molecule",
    "resolve_molecule",
]
