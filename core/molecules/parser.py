"""Chemical formula parser (with parentheses & isotopes) & 3D molecular geometry builder."""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from ase import Atoms
from ase.build import molecule as ase_build_molecule
from ase.data import atomic_masses, atomic_numbers, covalent_radii
from ase.data.g2 import data as ase_g2_data

from core.molecules.spec import MoleculeSpec

_TOKEN_RE = re.compile(r"([A-Z][a-z]?|\(|\)|\d+)")

ISOTOPE_ALIASES: Dict[str, Tuple[str, float]] = {
    "D": ("H", 2.0141),
    "T": ("H", 3.0160),
}

# Map common formulas/names to ASE G2 3D molecule database keys
_ASE_G2_ALIASES: Dict[str, str] = {
    "H2O": "H2O",
    "D2O": "H2O",
    "HDO": "H2O",
    "O2": "O2",
    "H2": "H2",
    "HD": "H2",
    "D2": "H2",
    "H2O2": "H2O2",
    "HCl": "HCl",
    "CO": "CO",
    "NO": "NO",
    "NH3": "NH3",
    "CH4": "CH4",
    "CH3OH": "CH3OH",
    "C2H5OH": "CH3CH2OH",
    "CH3CH2OH": "CH3CH2OH",
    "C6H6": "C6H6",
    "CO2": "CO2",
    "N2": "N2",
    "SO2": "SO2",
    "H2S": "H2S",
    "OH": "OH",
    "OH_radical": "OH",
}


def parse_formula_composition(formula: str) -> Tuple[Tuple[Tuple[str, int], ...], float, str]:
    """Parse chemical formulas (including parentheses like `Ca(OH)2` & D/T isotopes)."""
    cleaned = formula.strip()
    if not cleaned:
        raise ValueError("Molecule formula cannot be empty.")

    iso_tag = ""
    if cleaned in ("2H", "D2", "HD", "D2O", "HDO"):
        iso_tag = "2H"
    elif cleaned in ("4He", "He4"):
        cleaned = "He"
        iso_tag = "4He"
    elif cleaned.endswith("_radical") or cleaned.endswith("*"):
        cleaned = cleaned.replace("_radical", "").rstrip("*")

    tokens = _TOKEN_RE.findall(cleaned)
    if "".join(tokens) != cleaned:
        raise ValueError(f"Invalid formula syntax in '{formula}'.")

    stack: List[Dict[str, Tuple[int, float]]] = [{}]
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "(":
            stack.append({})
            idx += 1
        elif tok == ")":
            if len(stack) == 1:
                raise ValueError(f"Unmatched ')' in formula '{formula}'.")
            group = stack.pop()
            idx += 1
            mult = 1
            if idx < len(tokens) and tokens[idx].isdigit():
                mult = int(tokens[idx])
                idx += 1
            top = stack[-1]
            for el, (cnt, mass) in group.items():
                prev_cnt, prev_mass = top.get(el, (0, 0.0))
                top[el] = (prev_cnt + cnt * mult, prev_mass + mass * mult)
        elif tok.isdigit():
            raise ValueError(f"Unexpected leading number '{tok}' in formula '{formula}'.")
        else:
            # Element symbol
            if tok in ISOTOPE_ALIASES:
                base_el, unit_mass = ISOTOPE_ALIASES[tok]
                iso_tag = "2H" if tok == "D" else "3H"
            elif tok in atomic_numbers and atomic_numbers[tok] > 0:
                base_el = tok
                unit_mass = float(atomic_masses[atomic_numbers[tok]])
            else:
                raise ValueError(f"Unknown chemical element '{tok}' in formula '{formula}'.")
            idx += 1
            mult = 1
            if idx < len(tokens) and tokens[idx].isdigit():
                mult = int(tokens[idx])
                idx += 1
            top = stack[-1]
            prev_cnt, prev_mass = top.get(base_el, (0, 0.0))
            top[base_el] = (prev_cnt + mult, prev_mass + unit_mass * mult)

    if len(stack) != 1:
        raise ValueError(f"Unclosed '(' in formula '{formula}'.")

    raw = stack[0]
    if not raw:
        raise ValueError(f"Unable to parse molecular formula '{formula}'.")

    comp = tuple(sorted((el, cnt) for el, (cnt, _) in raw.items()))
    mw = sum(mass for _, mass in raw.values())
    return comp, round(mw, 3), iso_tag


def infer_bonds_from_geometry(
    symbols: Sequence[str], positions: np.ndarray, scale: float = 1.28
) -> Tuple[Tuple[int, int], ...]:
    """Infer covalent bonds from 3D coordinates using ASE covalent radii."""
    n = len(symbols)
    if n <= 1:
        return ()
    bonds: List[Tuple[int, int]] = []
    radii = [float(covalent_radii[atomic_numbers[s]]) for s in symbols]
    for i in range(n):
        for j in range(i + 1, n):
            d = float(np.linalg.norm(positions[i] - positions[j]))
            cutoff = scale * (radii[i] + radii[j])
            if 0.35 <= d <= cutoff:
                bonds.append((i, j))
    return tuple(bonds)


def build_3d_molecule_geometry(
    formula: str,
    composition: Tuple[Tuple[str, int], ...],
) -> Tuple[Tuple[str, ...], Tuple[Tuple[float, float, float], ...], Tuple[Tuple[int, int], ...]]:
    """Build authentic 3D multi-atom coordinates & bonds for a molecule.

    Uses `ase.build.molecule` (G2 database) when available; otherwise constructs
    a physically spaced 3D star/chain molecular geometry around the central atom.
    """
    g2_key = _ASE_G2_ALIASES.get(formula) or (formula if formula in ase_g2_data else None)
    if g2_key is not None:
        try:
            atoms = ase_build_molecule(g2_key)
            pos = atoms.get_positions()
            pos = pos - np.mean(pos, axis=0)
            syms = tuple(atoms.get_chemical_symbols())
            bonds = infer_bonds_from_geometry(syms, pos)
            coords = tuple((round(float(r[0]), 4), round(float(r[1]), 4), round(float(r[2]), 4)) for r in pos)
            return syms, coords, bonds
        except Exception:
            pass

    # Fallback: construct 3D multi-atom geometry (heavy central atom + bonded ligands)
    expanded: List[str] = []
    for sym, cnt in composition:
        expanded.extend([sym] * cnt)
    n = len(expanded)
    if n == 1:
        return (expanded[0],), ((0.0, 0.0, 0.0),), ()

    # Place heaviest non-H atom first as central scaffold
    expanded.sort(key=lambda s: (s == "H", -atomic_numbers.get(s, 1)))
    positions = np.zeros((n, 3), dtype=float)
    bonds_list: List[Tuple[int, int]] = []
    r0 = float(covalent_radii[atomic_numbers[expanded[0]]])
    phi = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(1, n):
        ri = float(covalent_radii[atomic_numbers[expanded[i]]])
        bond_len = max(0.95, r0 + ri)
        y = 1.0 - (2.0 * (i - 1) / max(1, n - 2)) if n > 2 else 0.0
        r_xy = math.sqrt(max(0.0, 1.0 - y * y))
        theta = phi * i
        positions[i] = [bond_len * math.cos(theta) * r_xy, bond_len * y, bond_len * math.sin(theta) * r_xy]
        bonds_list.append((0, i))

    positions = positions - np.mean(positions, axis=0)
    coords = tuple((round(float(r[0]), 4), round(float(r[1]), 4), round(float(r[2]), 4)) for r in positions)
    return tuple(expanded), coords, tuple(bonds_list)


def build_fingerprint(
    composition: Tuple[Tuple[str, int], ...],
    mw: float,
    isotope_tag: str,
    category: str,
    bond_count: int = 0,
) -> Tuple[float, ...]:
    comp_dict = dict(composition)
    total_atoms = max(1, sum(comp_dict.values()))
    key_elements = ("H", "C", "N", "O", "S", "P", "He", "Fe", "Mn", "Ca")
    el_vec = [comp_dict.get(el, 0) / total_atoms for el in key_elements]
    heavy_frac = sum(
        cnt for el, cnt in comp_dict.items() if atomic_numbers.get(el, 0) >= 26
    ) / total_atoms
    mw_norm = math.tanh(mw / 80.0)
    iso_d = 1.0 if isotope_tag == "2H" else 0.0
    iso_he = 1.0 if isotope_tag == "4He" else 0.0
    is_rad = 1.0 if category in ("radical", "oxidizer") else 0.0
    bond_density = min(1.5, bond_count / max(1, total_atoms))
    return tuple(el_vec + [heavy_frac, mw_norm, iso_d, iso_he, is_rad, bond_density])


def make_molecule(
    name: str,
    formula: str,
    *,
    category: str = "custom",
    reactivity: float = 0.25,
    oxidative_power: float = 0.0,
    ph_shift_per_mm: float = 0.0,
    isotope_tag: Optional[str] = None,
    ase_atoms: Optional[Atoms] = None,
) -> MoleculeSpec:
    """Create a unified multi-atom `MoleculeSpec` from formula or `ase.Atoms`."""
    if ase_atoms is not None:
        syms = tuple(ase_atoms.get_chemical_symbols())
        if not syms:
            raise ValueError("ase.Atoms molecule cannot be empty.")
        counts: Dict[str, int] = {}
        for s in syms:
            counts[s] = counts.get(s, 0) + 1
        comp = tuple(sorted(counts.items()))
        mw = round(float(sum(ase_atoms.get_masses())), 3)
        pos = ase_atoms.get_positions()
        pos = pos - np.mean(pos, axis=0)
        coords = tuple((round(float(r[0]), 4), round(float(r[1]), 4), round(float(r[2]), 4)) for r in pos)
        bonds = infer_bonds_from_geometry(syms, pos)
        iso = isotope_tag or ""
        fp = build_fingerprint(comp, mw, iso, category, bond_count=len(bonds))
        return MoleculeSpec(
            name=name,
            formula=formula or ase_atoms.get_chemical_formula(),
            composition=comp,
            molecular_weight=mw,
            isotope_tag=iso,
            category=category,
            reactivity=float(reactivity),
            oxidative_power=float(oxidative_power),
            ph_shift_per_mm=float(ph_shift_per_mm),
            fingerprint=fp,
            atom_symbols=syms,
            local_positions=coords,
            bonds=bonds,
        )

    comp, mw, parsed_iso = parse_formula_composition(formula)
    iso = parsed_iso if isotope_tag is None else isotope_tag
    syms, coords, bonds = build_3d_molecule_geometry(formula, comp)
    fp = build_fingerprint(comp, mw, iso, category, bond_count=len(bonds))
    return MoleculeSpec(
        name=name,
        formula=formula,
        composition=comp,
        molecular_weight=mw,
        isotope_tag=iso,
        category=category,
        reactivity=float(reactivity),
        oxidative_power=float(oxidative_power),
        ph_shift_per_mm=float(ph_shift_per_mm),
        fingerprint=fp,
        atom_symbols=syms,
        local_positions=coords,
        bonds=bonds,
    )
