"""Unified molecule model for Testbed presets and user-defined molecules.

Both built-in molecules (H2O, O2, H2, D2, HD, H2O2, O_radical, He4, etc.) and
arbitrary user-defined molecules share the exact same `MoleculeSpec` schema,
element-composition vector, and exact/fuzzy structural similarity metrics.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union

from ase.data import atomic_masses, atomic_numbers

_FORMULA_RE = re.compile(r"([A-Z][a-z]?)(\d*)")

# Isotope aliases mapped onto canonical element + mass metadata so 2H/D/T work smoothly
ISOTOPE_ALIASES: Dict[str, Tuple[str, float]] = {
    "D": ("H", 2.0141),
    "T": ("H", 3.0160),
}


@dataclass(frozen=True)
class MoleculeSpec:
    """Unified molecular representation for preset and user-defined species."""

    name: str
    formula: str
    composition: Tuple[Tuple[str, int], ...]
    molecular_weight: float
    isotope_tag: str = ""  # e.g. "2H", "4He", ""
    category: str = "neutral"  # neutral | substrate | oxidizer | radical | gas | fusion_product | acid | base | custom
    reactivity: float = 0.2  # 0..1 chemical reactivity with protein pocket
    oxidative_power: float = 0.0  # >0 causes oxidative stress when near protein
    ph_shift_per_mm: float = 0.0  # optional acid/base shift when placed
    fingerprint: Tuple[float, ...] = field(default_factory=tuple)

    @property
    def canonical_formula(self) -> str:
        parts = []
        for sym, cnt in sorted(self.composition):
            parts.append(f"{sym}{cnt if cnt > 1 else ''}")
        base = "".join(parts)
        return f"{base}[{self.isotope_tag}]" if self.isotope_tag else base


def parse_formula_composition(formula: str) -> Tuple[Tuple[Tuple[str, int], ...], float, str]:
    """Parse chemical formula (including D/T deuterium/tritium) into composition & MW."""
    cleaned = formula.strip()
    if not cleaned:
        raise ValueError("Molecule formula cannot be empty.")

    # Handle explicit isotope prefixes like "2H" or "4He"
    iso_tag = ""
    if cleaned in ("2H", "D2", "HD", "D2O", "HDO"):
        iso_tag = "2H"
    elif cleaned in ("4He", "He4"):
        cleaned = "He"
        iso_tag = "4He"
    elif cleaned.endswith("_radical") or cleaned.endswith("*"):
        cleaned = cleaned.replace("_radical", "").rstrip("*")

    counts: Dict[str, int] = {}
    mw = 0.0
    pos = 0
    for m in _FORMULA_RE.finditer(cleaned):
        if m.start() != pos:
            raise ValueError(f"Invalid formula token near '{cleaned[pos:]}' in '{formula}'.")
        sym, cnt_str = m.group(1), m.group(2)
        cnt = int(cnt_str) if cnt_str else 1
        if sym in ISOTOPE_ALIASES:
            base_el, iso_mass = ISOTOPE_ALIASES[sym]
            counts[base_el] = counts.get(base_el, 0) + cnt
            mw += iso_mass * cnt
            iso_tag = "2H" if sym == "D" else "3H"
        elif sym in atomic_numbers and atomic_numbers[sym] > 0:
            counts[sym] = counts.get(sym, 0) + cnt
            mw += float(atomic_masses[atomic_numbers[sym]]) * cnt
        else:
            raise ValueError(f"Unknown chemical element '{sym}' in formula '{formula}'.")
        pos = m.end()

    if pos != len(cleaned) or not counts:
        raise ValueError(f"Unable to parse molecular formula '{formula}'.")

    comp = tuple(sorted(counts.items()))
    return comp, round(mw, 3), iso_tag


def _build_fingerprint(
    composition: Tuple[Tuple[str, int], ...],
    mw: float,
    isotope_tag: str,
    category: str,
) -> Tuple[float, ...]:
    """Construct a compact physicochemical vector for fuzzy structural similarity."""
    comp_dict = dict(composition)
    total_atoms = max(1, sum(comp_dict.values()))
    # Track key biochemical/nuclear element fractions + heavy-element + isotope/class bits
    key_elements = ("H", "C", "N", "O", "S", "P", "He", "Fe", "Mn", "Ca")
    el_vec = [comp_dict.get(el, 0) / total_atoms for el in key_elements]
    heavy_frac = sum(
        cnt for el, cnt in comp_dict.items() if atomic_numbers.get(el, 0) >= 26
    ) / total_atoms
    mw_norm = math.tanh(mw / 80.0)
    iso_d = 1.0 if isotope_tag == "2H" else 0.0
    iso_he = 1.0 if isotope_tag == "4He" else 0.0
    is_rad = 1.0 if category in ("radical", "oxidizer") else 0.0
    return tuple(el_vec + [heavy_frac, mw_norm, iso_d, iso_he, is_rad])


def make_molecule(
    name: str,
    formula: str,
    *,
    category: str = "custom",
    reactivity: float = 0.25,
    oxidative_power: float = 0.0,
    ph_shift_per_mm: float = 0.0,
    isotope_tag: Optional[str] = None,
) -> MoleculeSpec:
    """Create a unified `MoleculeSpec` for either preset or user-defined molecules."""
    comp, mw, parsed_iso = parse_formula_composition(formula)
    iso = parsed_iso if isotope_tag is None else isotope_tag
    fp = _build_fingerprint(comp, mw, iso, category)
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
    )


# ---------------------------------------------------------------------------
# Unified Registry (Preset Molecules + Runtime User-Registered Molecules)
# ---------------------------------------------------------------------------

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
    """Return sorted list of all preset + custom registered molecule names."""
    return sorted(set(PRESET_MOLECULES.keys()) | set(_CUSTOM_MOLECULES.keys()))


def resolve_molecule(
    mol: Union[str, MoleculeSpec, Dict[str, Any]],
) -> MoleculeSpec:
    """Resolve a preset name, formula string, dict, or MoleculeSpec uniformly."""
    if isinstance(mol, MoleculeSpec):
        return mol
    if isinstance(mol, dict):
        name = str(mol.get("name") or mol.get("formula") or "CustomMol")
        formula = str(mol.get("formula") or name)
        return make_molecule(
            name=name,
            formula=formula,
            category=str(mol.get("category", "custom")),
            reactivity=float(mol.get("reactivity", 0.25)),
            oxidative_power=float(mol.get("oxidative_power", 0.0)),
            ph_shift_per_mm=float(mol.get("ph_shift_per_mm", 0.0)),
            isotope_tag=mol.get("isotope_tag", None),
        )
    if isinstance(mol, str):
        key = mol.strip()
        if key in _CUSTOM_MOLECULES:
            return _CUSTOM_MOLECULES[key]
        if key in PRESET_MOLECULES:
            return PRESET_MOLECULES[key]
        # Case-insensitive lookup in registries
        low = key.lower()
        for reg in (_CUSTOM_MOLECULES, PRESET_MOLECULES):
            for k, v in reg.items():
                if k.lower() == low:
                    return v
        # Treat arbitrary valid chemical formula string (e.g., "C2H5OH", "H2SO4") as user-defined molecule!
        return make_molecule(name=key, formula=key, category="custom")
    raise TypeError(f"Unsupported molecule descriptor: {mol!r}")


def molecule_similarity(a: MoleculeSpec, b: MoleculeSpec, exact: bool = False) -> float:
    """Compute exact (0/1) or fuzzy structural similarity in [0.0, 1.0]."""
    same_mw = abs(a.molecular_weight - b.molecular_weight) < 0.05
    if a.name.lower() == b.name.lower() or (
        a.canonical_formula == b.canonical_formula and a.category == b.category and same_mw
    ):
        return 1.0
    if exact:
        # Exact structural/formula match (same elemental composition, isotope tag, and exact isotope mass)
        if a.composition == b.composition and a.isotope_tag == b.isotope_tag and same_mw:
            # Distinguish radical vs neutral if one is explicitly a radical
            if (a.category == "radical") != (b.category == "radical"):
                return 0.0
            return 1.0
        return 0.0

    # Fuzzy similarity: weighted blend of element-composition Tanimoto & physicochemical cosine similarity
    dict_a = dict(a.composition)
    dict_b = dict(b.composition)
    all_els = set(dict_a.keys()) | set(dict_b.keys())
    inter = sum(min(dict_a.get(el, 0), dict_b.get(el, 0)) for el in all_els)
    union = max(1, sum(max(dict_a.get(el, 0), dict_b.get(el, 0)) for el in all_els))
    el_tanimoto = inter / union

    dot = sum(x * y for x, y in zip(a.fingerprint, b.fingerprint))
    na = math.sqrt(sum(x * x for x in a.fingerprint))
    nb = math.sqrt(sum(y * y for y in b.fingerprint))
    fp_cos = (dot / (na * nb)) if (na > 1e-9 and nb > 1e-9) else 0.0

    # MW closeness factor
    mw_sim = math.exp(-abs(a.molecular_weight - b.molecular_weight) / max(10.0, 0.5 * (a.molecular_weight + b.molecular_weight)))
    score = 0.50 * el_tanimoto + 0.35 * fp_cos + 0.15 * mw_sim
    return float(max(0.0, min(1.0, score)))
