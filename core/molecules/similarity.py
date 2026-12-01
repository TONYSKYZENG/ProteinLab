"""Exact and fuzzy structural similarity metrics for `MoleculeSpec`."""

from __future__ import annotations

import math

from core.molecules.spec import MoleculeSpec


def molecule_similarity(a: MoleculeSpec, b: MoleculeSpec, exact: bool = False) -> float:
    """Compute exact (0.0/1.0) or fuzzy structural similarity in [0.0, 1.0]."""
    same_mw = abs(a.molecular_weight - b.molecular_weight) < 0.05
    if a.name.lower() == b.name.lower() or (
        a.canonical_formula == b.canonical_formula and a.category == b.category and same_mw
    ):
        return 1.0
    if exact:
        if a.composition == b.composition and a.isotope_tag == b.isotope_tag and same_mw:
            if (a.category == "radical") != (b.category == "radical"):
                return 0.0
            return 1.0
        return 0.0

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

    mw_sim = math.exp(
        -abs(a.molecular_weight - b.molecular_weight)
        / max(10.0, 0.5 * (a.molecular_weight + b.molecular_weight))
    )
    score = 0.50 * el_tanimoto + 0.35 * fp_cos + 0.15 * mw_sim
    return float(max(0.0, min(1.0, score)))
