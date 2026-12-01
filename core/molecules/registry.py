"""Unified molecule registry & resolver for presets, formulas, dicts, and `ase.Atoms`."""

from __future__ import annotations

from typing import Any, Dict, List, Union

from ase import Atoms

from core.molecules.parser import make_molecule
from core.molecules.spec import MoleculeSpec

PRESET_MOLECULES: Dict[str, MoleculeSpec] = {
    "H2O": make_molecule("H2O", "H2O", category="substrate", reactivity=0.35),
    "D2O": make_molecule("D2O", "D2O", category="substrate", reactivity=0.35, isotope_tag="2H"),
    "HDO": make_molecule("HDO", "HDO", category="fusion_product", reactivity=0.20, isotope_tag="2H"),
    "O2": make_molecule("O2", "O2", category="gas", reactivity=0.15),
    "H2": make_molecule("H2", "H2", category="gas", reactivity=0.12),
    "HD": make_molecule("HD", "HD", category="fusion_product", reactivity=0.12, isotope_tag="2H"),
    "D2": make_molecule("D2", "D2", category="fusion_product", reactivity=0.12, isotope_tag="2H"),
    "He4": make_molecule("He4", "He4", category="fusion_product", reactivity=0.0, isotope_tag="4He"),
    "H2O2": make_molecule("H2O2", "H2O2", category="oxidizer", reactivity=0.80, oxidative_power=0.45),
    "O_radical": make_molecule("O_radical", "O", category="radical", reactivity=1.0, oxidative_power=0.85),
    "OH_radical": make_molecule("OH_radical", "OH", category="radical", reactivity=0.95, oxidative_power=0.70),
    "HCl": make_molecule("HCl", "HCl", category="acid", reactivity=0.60, ph_shift_per_mm=-0.12),
    "NaOH": make_molecule("NaOH", "NaOH", category="base", reactivity=0.60, ph_shift_per_mm=+0.12),
    "CO": make_molecule("CO", "CO", category="gas", reactivity=0.55),
    "NO": make_molecule("NO", "NO", category="radical", reactivity=0.65, oxidative_power=0.25),
    "NH3": make_molecule("NH3", "NH3", category="base", reactivity=0.35, ph_shift_per_mm=+0.05),
    "CH4": make_molecule("CH4", "CH4", category="gas", reactivity=0.05),
}

_CUSTOM_MOLECULES: Dict[str, MoleculeSpec] = {}


def register_molecule(spec: MoleculeSpec) -> MoleculeSpec:
    """Register a user-defined molecule so it is addressed identically to presets."""
    _CUSTOM_MOLECULES[spec.name] = spec
    return spec


def list_known_molecules() -> List[str]:
    """Return sorted list of all preset and user-registered molecule names."""
    return sorted(set(PRESET_MOLECULES.keys()) | set(_CUSTOM_MOLECULES.keys()))


def resolve_molecule(mol: Union[str, MoleculeSpec, Atoms, Dict[str, Any]]) -> MoleculeSpec:
    """Resolve a preset name, formula string, `ase.Atoms`, dict, or `MoleculeSpec` uniformly."""
    if isinstance(mol, MoleculeSpec):
        return mol
    if isinstance(mol, Atoms):
        formula = mol.get_chemical_formula()
        return make_molecule(name=formula, formula=formula, category="custom", ase_atoms=mol)
    if isinstance(mol, dict):
        name = str(mol.get("name") or mol.get("formula") or "CustomMol")
        formula = str(mol.get("formula") or name)
        ase_obj = mol.get("ase_atoms")
        if ase_obj is None and "symbols" in mol and "positions" in mol:
            ase_obj = Atoms(symbols=mol["symbols"], positions=mol["positions"])
        return make_molecule(
            name=name,
            formula=formula,
            category=str(mol.get("category", "custom")),
            reactivity=float(mol.get("reactivity", 0.25)),
            oxidative_power=float(mol.get("oxidative_power", 0.0)),
            ph_shift_per_mm=float(mol.get("ph_shift_per_mm", 0.0)),
            isotope_tag=mol.get("isotope_tag", None),
            ase_atoms=ase_obj,
        )
    if isinstance(mol, str):
        key = mol.strip()
        if key in _CUSTOM_MOLECULES:
            return _CUSTOM_MOLECULES[key]
        if key in PRESET_MOLECULES:
            return PRESET_MOLECULES[key]
        low = key.lower()
        for reg in (_CUSTOM_MOLECULES, PRESET_MOLECULES):
            for k, v in reg.items():
                if k.lower() == low:
                    return v
        return make_molecule(name=key, formula=key, category="custom")
    raise TypeError(f"Unsupported molecule descriptor: {mol!r}")
