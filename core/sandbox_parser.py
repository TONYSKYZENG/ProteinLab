"""AST Static Whitelist Sandbox Parser for ProteinLab.

Strictly parses declarative Python `class` definitions via Python's standard
library `ast` module. Never executes user code (`exec`/`eval` are forbidden)
and strictly blocks attempts to override protected physical state attributes
such as `is_aggregated`, `is_oxidized`, `is_carbonized`, `rmsd`, `delta_g`,
or `gt_success`.
"""

from __future__ import annotations

import ast
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from ase.data import atomic_numbers

from core.schema import (
    AssemblyConfig,
    BufferSpec,
    ExhaustChannelSpec,
    MetalClusterSpec,
    PeptideDomainSpec,
    PulseProtocolSpec,
)


class SandboxSecurityError(ValueError):
    """Raised when submitted code violates AST whitelist or anti-cheat rules."""


class SandboxValidationError(ValueError):
    """Raised when submitted declarative parameters are physically invalid."""


# Protected physics/engine attributes that user code may NEVER declare or mutate.
FORBIDDEN_ATTRIBUTES: Set[str] = {
    "is_aggregated",
    "is_oxidized",
    "is_carbonized",
    "is_folded",
    "is_denatured",
    "is_denatured_by_instrument",
    "rmsd",
    "active_pocket_rmsd",
    "active_pocket_rmsd_angstrom",
    "delta_g",
    "delta_g_kcal",
    "free_energy",
    "gt_success",
    "ground_truth",
    "fusion_cross_section",
    "fusion_rate",
    "fusion_rate_hz",
    "wavepacket_overlap",
    "triplet_survival",
    "gamow_probability",
    "oxygen_radical_load",
    "o_radical_load",
    "oxidation_damage",
    "radiation_damage",
    "gamma_511kev_cps",
    "deuterium_excess_ppm",
    "thermal_surplus_mw",
    "apparent_tm_c",
    "status",
    "aliquot_status",
    "budget",
    "remaining_batches",
    "sim_time_fs",
    "sim_time_ns",
}

ALLOWED_IMPORT_MODULES: Set[str] = {
    "core.schema",
    "protein_iroe_sim.core.schema",
    "schema",
    "typing",
    "__future__",
}

ALLOWED_LIB_MODULES: Dict[str, str] = {
    "lib.amino_acids": "amino_acids.py",
    "lib.peptides": "peptides.py",
    "lib.hemoglobin": "hemoglobin.py",
    "lib.photosystem": "photosystem.py",
}

ALLOWED_SCHEMA_BASES: Set[str] = {
    "PeptideDomain",
    "MetalCluster",
    "PulseProtocol",
    "BufferConditions",
    "OxygenExhaustChannel",
    "SupramolecularAssembly",
}

ALLOWED_DOMAIN_FIELDS: Set[str] = {
    "name",
    "sequence",
    "position",
    "euler_angles",
    "thio_sites",
    "calcification_sites",
    "oxygen_exhaust_channel",
    "secondary_structure_hint",
    "role",
}

ALLOWED_CLUSTER_FIELDS: Set[str] = {
    "name",
    "elements",
    "formula",
    "coordination_radius",
    "position",
    "euler_angles",
    "geometry",
    "stage",
    "oxidation_state",
}

ALLOWED_PULSE_FIELDS: Set[str] = {
    "waveform",
    "frequency_ghz",
    "frequency_thz",
    "electric_field_v_per_angstrom",
    "duty_cycle",
    "stage_phase_delay_fs",
    "spin_frustration_bias_t",
    "self_repair_rate",
}

ALLOWED_BUFFER_FIELDS: Set[str] = {
    "temperature_c",
    "ph",
    "pressure_atm",
    "ionic_strength_m",
    "substrate_type",
}

ALLOWED_ASSEMBLY_FIELDS: Set[str] = {
    "name",
    "scenario_id",
    "domains",
    "clusters",
    "pulse_protocol",
    "buffer",
}

ALLOWED_EXHAUST_FIELDS: Set[str] = {
    "enabled",
    "pore_radius_angstrom",
    "conductance",
    "hydrophobic_lining",
    "direction",
}

VALID_AMINO_ACIDS: Set[str] = set("ACDEFGHIKLMNPQRSTVWY")

_FORMULA_TOKEN_RE = re.compile(r"([A-Z][a-z]?)(\d*)")


def _check_attr_name_allowed(name: str, line: int) -> None:
    lowered = name.lower()
    if name.startswith("_") or lowered in FORBIDDEN_ATTRIBUTES:
        raise SandboxSecurityError(
            f"Line {line}: Forbidden attribute '{name}' detected. "
            "Overriding private or ground-truth physics state attributes is strictly prohibited."
        )


def _parse_chemical_formula(formula: str) -> List[str]:
    """Expand a chemical formula like 'Os2IrW' or 'ThLu2Gd' into an element list."""
    cleaned = formula.strip()
    if not cleaned:
        return []
    pos = 0
    elements: List[str] = []
    for match in _FORMULA_TOKEN_RE.finditer(cleaned):
        if match.start() != pos:
            raise SandboxValidationError(
                f"Invalid chemical formula syntax near '{cleaned[pos:]}' in '{formula}'."
            )
        symbol, count_str = match.group(1), match.group(2)
        if symbol not in atomic_numbers or atomic_numbers[symbol] == 0:
            raise SandboxValidationError(
                f"Unknown chemical element '{symbol}' in formula '{formula}'."
            )
        count = int(count_str) if count_str else 1
        if count <= 0 or count > 64:
            raise SandboxValidationError(
                f"Element count {count} for '{symbol}' out of allowed range (1..64)."
            )
        elements.extend([symbol] * count)
        pos = match.end()
    if pos != len(cleaned):
        raise SandboxValidationError(
            f"Invalid trailing characters in chemical formula '{formula}'."
        )
    return elements


def _to_vec3(value: Any, field_name: str) -> Tuple[float, float, float]:
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise SandboxValidationError(
            f"Field '{field_name}' must be a 3-element tuple/list of numbers, got {value!r}."
        )
    out: List[float] = []
    for elem in value:
        if isinstance(elem, bool) or not isinstance(elem, (int, float)):
            raise SandboxValidationError(
                f"Field '{field_name}' elements must be numeric, got {elem!r}."
            )
        fval = float(elem)
        if not math.isfinite(fval):
            raise SandboxValidationError(f"Field '{field_name}' contains non-finite value.")
        out.append(fval)
    return (out[0], out[1], out[2])


def _to_float(value: Any, field_name: str, min_val: Optional[float] = None, max_val: Optional[float] = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SandboxValidationError(
            f"Field '{field_name}' must be numeric, got {value!r}."
        )
    fval = float(value)
    if not math.isfinite(fval):
        raise SandboxValidationError(f"Field '{field_name}' must be finite.")
    if min_val is not None and fval < min_val:
        raise SandboxValidationError(f"Field '{field_name}' ({fval}) must be >= {min_val}.")
    if max_val is not None and fval > max_val:
        raise SandboxValidationError(f"Field '{field_name}' ({fval}) must be <= {max_val}.")
    return fval


def _to_int_tuple(value: Any, field_name: str, seq_len: int) -> Tuple[int, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise SandboxValidationError(f"Field '{field_name}' must be a list/tuple of residue indices.")
    result: List[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise SandboxValidationError(f"Field '{field_name}' indices must be integers, got {item!r}.")
        if item < 1 or item > seq_len:
            raise SandboxValidationError(
                f"Residue index {item} in '{field_name}' out of bounds for sequence length {seq_len} (1-based)."
            )
        result.append(item)
    return tuple(sorted(set(result)))


class _DeclaredClass:
    def __init__(self, name: str, base: str, attrs: Dict[str, Any]) -> None:
        self.name = name
        self.base = base
        self.attrs = attrs


class _SandboxASTExtractor:
    """Walks a parsed AST and safely extracts declarative ProteinLab structures."""

    def __init__(self) -> None:
        self.constants: Dict[str, Any] = {}
        self.classes: Dict[str, _DeclaredClass] = {}

    def _parse_module_definitions(self, source_code: str, source_label: str) -> None:
        """Populate `self.constants` and `self.classes` purely via static AST walk."""
        try:
            tree = ast.parse(source_code, filename=source_label, mode="exec")
        except SyntaxError as exc:
            raise SandboxValidationError(
                f"Python syntax error at line {exc.lineno}: {exc.msg}"
            ) from exc

        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                self._validate_import_from(node)
            elif isinstance(node, ast.Import):
                raise SandboxSecurityError(
                    f"Line {node.lineno}: Arbitrary 'import' statements are blocked in sandbox. "
                    "Only 'from core.schema import ...' and 'from lib.<preset> import ...' are permitted."
                )
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                # Module docstring is permitted.
                continue
            elif isinstance(node, ast.Assign):
                self._handle_module_assign(node)
            elif isinstance(node, ast.AnnAssign):
                self._handle_module_ann_assign(node)
            elif isinstance(node, ast.ClassDef):
                self._handle_class_def(node)
            else:
                raise SandboxSecurityError(
                    f"Line {getattr(node, 'lineno', '?')}: Disallowed statement '{type(node).__name__}'. "
                    "Only declarative class definitions and constant assignments are permitted."
                )

    def parse(self, source_code: str, source_label: str = "editor") -> AssemblyConfig:
        if not source_code or not source_code.strip():
            raise SandboxValidationError("Submitted design code is empty.")

        self._parse_module_definitions(source_code, source_label=source_label)

        # Locate the target SupramolecularAssembly subclass
        assembly_classes = [
            c for c in self.classes.values() if c.base == "SupramolecularAssembly"
        ]
        if not assembly_classes:
            raise SandboxValidationError(
                "No class inheriting from 'SupramolecularAssembly' was found in the submitted code."
            )
        # Use the last declared SupramolecularAssembly subclass as the active design
        target_cls = assembly_classes[-1]
        return self._build_assembly_config(target_cls, source_label)

    def _validate_import_from(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        if mod in ALLOWED_IMPORT_MODULES:
            for alias in node.names:
                if alias.name.startswith("_"):
                    raise SandboxSecurityError(
                        f"Line {node.lineno}: Importing private symbol '{alias.name}' is forbidden."
                    )
            return

        if mod in ALLOWED_LIB_MODULES:
            lib_file = Path(__file__).resolve().parent.parent / "lib" / ALLOWED_LIB_MODULES[mod]
            if not lib_file.is_file():
                raise SandboxValidationError(
                    f"Line {node.lineno}: Preset library file for '{mod}' not found."
                )
            sub_extractor = _SandboxASTExtractor()
            sub_extractor._parse_module_definitions(
                lib_file.read_text(encoding="utf-8"), source_label=str(lib_file)
            )
            for alias in node.names:
                orig_name = alias.name
                bind_name = alias.asname or orig_name
                if orig_name == "*" or orig_name.startswith("_") or bind_name.startswith("_"):
                    raise SandboxSecurityError(
                        f"Line {node.lineno}: Wildcard or private import '{orig_name}' from '{mod}' is forbidden."
                    )
                _check_attr_name_allowed(bind_name, node.lineno)
                if orig_name in sub_extractor.classes:
                    self.classes[bind_name] = sub_extractor.classes[orig_name]
                elif orig_name in sub_extractor.constants:
                    self.constants[bind_name] = sub_extractor.constants[orig_name]
                else:
                    raise SandboxValidationError(
                        f"Line {node.lineno}: Symbol '{orig_name}' not found in preset module '{mod}'."
                    )
            return

        raise SandboxSecurityError(
            f"Line {node.lineno}: Import from '{mod}' is forbidden in sandbox."
        )

    def _handle_module_assign(self, node: ast.Assign) -> None:
        if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
            raise SandboxSecurityError(
                f"Line {node.lineno}: Only simple single-name constant assignments are allowed."
            )
        name = node.targets[0].id
        _check_attr_name_allowed(name, node.lineno)
        self.constants[name] = self._eval_expr(node.value)

    def _handle_module_ann_assign(self, node: ast.AnnAssign) -> None:
        if not isinstance(node.target, ast.Name) or node.value is None:
            raise SandboxSecurityError(
                f"Line {node.lineno}: Only simple initialized annotated assignments are allowed."
            )
        name = node.target.id
        _check_attr_name_allowed(name, node.lineno)
        self.constants[name] = self._eval_expr(node.value)

    def _resolve_base_kind(self, base_node: ast.expr, lineno: int) -> Tuple[str, Dict[str, Any]]:
        if isinstance(base_node, ast.Name):
            base_name = base_node.id
        elif isinstance(base_node, ast.Attribute):
            base_name = base_node.attr
        else:
            raise SandboxSecurityError(
                f"Line {lineno}: Unsupported base class expression."
            )

        if base_name in ALLOWED_SCHEMA_BASES:
            return base_name, {}
        if base_name in self.classes:
            parent = self.classes[base_name]
            return parent.base, dict(parent.attrs)
        raise SandboxSecurityError(
            f"Line {lineno}: Class must inherit from a ProteinLab schema base "
            f"({', '.join(sorted(ALLOWED_SCHEMA_BASES))}) or another declared design class, not '{base_name}'."
        )

    def _handle_class_def(self, node: ast.ClassDef) -> None:
        if node.decorator_list:
            raise SandboxSecurityError(
                f"Line {node.lineno}: Class decorators are forbidden in sandbox."
            )
        if len(node.bases) != 1:
            raise SandboxSecurityError(
                f"Line {node.lineno}: Class '{node.name}' must inherit from exactly one ProteinLab base class."
            )
        _check_attr_name_allowed(node.name, node.lineno)
        base_kind, inherited_attrs = self._resolve_base_kind(node.bases[0], node.lineno)
        attrs = dict(inherited_attrs)

        allowed_fields = self._allowed_fields_for_kind(base_kind)

        for stmt in node.body:
            if isinstance(stmt, ast.Pass):
                continue
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                # Class docstring is allowed
                continue
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                raise SandboxSecurityError(
                    f"Line {stmt.lineno}: Methods/functions ('def {stmt.name}') are strictly forbidden in sandbox. "
                    "Use pure declarative class attributes."
                )
            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                    raise SandboxSecurityError(
                        f"Line {stmt.lineno}: Only simple attribute assignments are permitted in class body."
                    )
                key = stmt.targets[0].id
                _check_attr_name_allowed(key, stmt.lineno)
                if key not in allowed_fields:
                    raise SandboxSecurityError(
                        f"Line {stmt.lineno}: Unknown or disallowed field '{key}' on {base_kind} "
                        f"'{node.name}'. Allowed fields: {sorted(allowed_fields)}."
                    )
                attrs[key] = self._eval_expr(stmt.value)
            elif isinstance(stmt, ast.AnnAssign):
                if not isinstance(stmt.target, ast.Name) or stmt.value is None:
                    raise SandboxSecurityError(
                        f"Line {stmt.lineno}: Only simple initialized attributes are permitted in class body."
                    )
                key = stmt.target.id
                _check_attr_name_allowed(key, stmt.lineno)
                if key not in allowed_fields:
                    raise SandboxSecurityError(
                        f"Line {stmt.lineno}: Unknown or disallowed field '{key}' on {base_kind} "
                        f"'{node.name}'. Allowed fields: {sorted(allowed_fields)}."
                    )
                attrs[key] = self._eval_expr(stmt.value)
            else:
                raise SandboxSecurityError(
                    f"Line {getattr(stmt, 'lineno', '?')}: Disallowed statement '{type(stmt).__name__}' "
                    f"inside class '{node.name}'."
                )

        if "name" not in attrs and base_kind in ("PeptideDomain", "MetalCluster", "SupramolecularAssembly"):
            attrs["name"] = node.name

        self.classes[node.name] = _DeclaredClass(name=node.name, base=base_kind, attrs=attrs)

    @staticmethod
    def _allowed_fields_for_kind(base_kind: str) -> Set[str]:
        return {
            "PeptideDomain": ALLOWED_DOMAIN_FIELDS,
            "MetalCluster": ALLOWED_CLUSTER_FIELDS,
            "PulseProtocol": ALLOWED_PULSE_FIELDS,
            "BufferConditions": ALLOWED_BUFFER_FIELDS,
            "OxygenExhaustChannel": ALLOWED_EXHAUST_FIELDS,
            "SupramolecularAssembly": ALLOWED_ASSEMBLY_FIELDS,
        }[base_kind]

    def _eval_expr(self, node: ast.expr) -> Any:
        """Evaluate pure literal / declarative schema expressions without executing code."""
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float, str, bool, type(None))):
                return node.value
            raise SandboxSecurityError(
                f"Line {node.lineno}: Disallowed constant type '{type(node.value).__name__}'."
            )

        if isinstance(node, ast.UnaryOp):
            operand = self._eval_expr(node.operand)
            if isinstance(operand, bool) or not isinstance(operand, (int, float)):
                raise SandboxSecurityError(f"Line {node.lineno}: Unary operator only allowed on numbers.")
            if isinstance(node.op, ast.UAdd):
                return +operand
            if isinstance(node.op, ast.USub):
                return -operand
            raise SandboxSecurityError(f"Line {node.lineno}: Disallowed unary operator.")

        if isinstance(node, ast.BinOp):
            left = self._eval_expr(node.left)
            right = self._eval_expr(node.right)
            if isinstance(node.op, ast.Add):
                if isinstance(left, str) and isinstance(right, str):
                    return left + right
                if isinstance(left, (int, float)) and isinstance(right, (int, float)) and not isinstance(left, bool) and not isinstance(right, bool):
                    return left + right
            elif isinstance(node.op, ast.Mult):
                if isinstance(left, str) and isinstance(right, int) and not isinstance(right, bool) and 0 <= right <= 30:
                    return left * right
                if isinstance(left, (int, float)) and isinstance(right, (int, float)) and not isinstance(left, bool) and not isinstance(right, bool):
                    return left * right
            elif isinstance(node.op, ast.Sub):
                if isinstance(left, (int, float)) and isinstance(right, (int, float)) and not isinstance(left, bool) and not isinstance(right, bool):
                    return left - right
            elif isinstance(node.op, ast.Div):
                if isinstance(left, (int, float)) and isinstance(right, (int, float)) and not isinstance(left, bool) and not isinstance(right, bool):
                    if right == 0:
                        raise SandboxValidationError(f"Line {node.lineno}: Division by zero.")
                    return left / right
            raise SandboxSecurityError(
                f"Line {node.lineno}: Disallowed binary operation '{type(node.op).__name__}'."
            )

        if isinstance(node, ast.Tuple):
            return tuple(self._eval_expr(e) for e in node.elts)

        if isinstance(node, ast.List):
            return [self._eval_expr(e) for e in node.elts]

        if isinstance(node, ast.Dict):
            out: Dict[str, Any] = {}
            for k_node, v_node in zip(node.keys, node.values):
                if k_node is None:
                    raise SandboxSecurityError(f"Line {node.lineno}: Dict unpacking is forbidden.")
                key = self._eval_expr(k_node)
                if not isinstance(key, str):
                    raise SandboxSecurityError(f"Line {node.lineno}: Dict keys must be strings.")
                _check_attr_name_allowed(key, node.lineno)
                out[key] = self._eval_expr(v_node)
            return out

        if isinstance(node, ast.Name):
            if node.id in self.classes:
                cls = self.classes[node.id]
                return {"__kind__": cls.base, **cls.attrs}
            if node.id in self.constants:
                return self.constants[node.id]
            raise SandboxSecurityError(
                f"Line {node.lineno}: Undefined or forbidden identifier '{node.id}'."
            )

        if isinstance(node, ast.Call):
            return self._eval_schema_call(node)

        raise SandboxSecurityError(
            f"Line {getattr(node, 'lineno', '?')}: Disallowed expression '{type(node).__name__}'."
        )

    def _eval_schema_call(self, node: ast.Call) -> Dict[str, Any]:
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        else:
            raise SandboxSecurityError(
                f"Line {node.lineno}: Arbitrary method/attribute calls are forbidden in sandbox."
            )

        if node.args:
            raise SandboxSecurityError(
                f"Line {node.lineno}: Please use explicit keyword arguments when constructing '{func_name}(...)'."
            )

        if func_name in ALLOWED_SCHEMA_BASES:
            kind = func_name
            attrs: Dict[str, Any] = {}
        elif func_name in self.classes:
            cls = self.classes[func_name]
            kind = cls.base
            attrs = dict(cls.attrs)
        else:
            raise SandboxSecurityError(
                f"Line {node.lineno}: Calling '{func_name}' is forbidden in sandbox. "
                "Only ProteinLab declarative schema constructors are allowed."
            )

        allowed_fields = self._allowed_fields_for_kind(kind)
        for kw in node.keywords:
            if kw.arg is None:
                raise SandboxSecurityError(f"Line {node.lineno}: '**kwargs' unpacking is forbidden.")
            _check_attr_name_allowed(kw.arg, node.lineno)
            if kw.arg not in allowed_fields:
                raise SandboxSecurityError(
                    f"Line {node.lineno}: Disallowed keyword argument '{kw.arg}' for '{func_name}'."
                )
            attrs[kw.arg] = self._eval_expr(kw.value)

        attrs["__kind__"] = kind
        return attrs

    def _build_exhaust_spec(self, raw: Any) -> ExhaustChannelSpec:
        if not raw:
            return ExhaustChannelSpec()
        if not isinstance(raw, dict):
            raise SandboxValidationError("oxygen_exhaust_channel must be a dict or OxygenExhaustChannel(...).")
        for k in raw:
            if k == "__kind__":
                continue
            if k not in ALLOWED_EXHAUST_FIELDS:
                raise SandboxSecurityError(f"Disallowed key '{k}' in oxygen_exhaust_channel.")
        enabled = bool(raw.get("enabled", False))
        pore_radius = _to_float(raw.get("pore_radius_angstrom", 1.8), "pore_radius_angstrom", 0.5, 10.0)
        conductance = _to_float(raw.get("conductance", 0.0), "conductance", 0.0, 2.0)
        hydrophobic_lining = bool(raw.get("hydrophobic_lining", True))
        direction = _to_vec3(raw.get("direction", (0.0, 0.0, 1.0)), "direction")
        norm = math.sqrt(sum(c * c for c in direction))
        if norm < 1e-6:
            direction = (0.0, 0.0, 1.0)
        else:
            direction = (direction[0] / norm, direction[1] / norm, direction[2] / norm)
        return ExhaustChannelSpec(
            enabled=enabled,
            pore_radius_angstrom=pore_radius,
            conductance=conductance,
            hydrophobic_lining=hydrophobic_lining,
            direction=direction,
        )

    def _build_domain_spec(self, raw: Any, idx: int) -> PeptideDomainSpec:
        if not isinstance(raw, dict) or raw.get("__kind__") != "PeptideDomain":
            raise SandboxValidationError(
                f"domains[{idx}] must be a PeptideDomain subclass or PeptideDomain(...) declaration."
            )
        name = str(raw.get("name", f"Domain_{idx + 1}"))
        seq_raw = str(raw.get("sequence", "")).strip().upper().replace(" ", "").replace("\n", "")
        if len(seq_raw) < 8:
            raise SandboxValidationError(
                f"PeptideDomain '{name}' sequence is too short ({len(seq_raw)} aa); minimum is 8 aa."
            )
        if len(seq_raw) > 300:
            raise SandboxValidationError(
                f"PeptideDomain '{name}' sequence exceeds 300 aa limit ({len(seq_raw)} aa)."
            )
        invalid_aa = set(seq_raw) - VALID_AMINO_ACIDS
        if invalid_aa:
            raise SandboxValidationError(
                f"PeptideDomain '{name}' contains invalid amino acid letters: {sorted(invalid_aa)}."
            )

        pos = _to_vec3(raw.get("position", (0.0, 0.0, 0.0)), f"{name}.position")
        euler = _to_vec3(raw.get("euler_angles", (0.0, 0.0, 0.0)), f"{name}.euler_angles")
        thio = _to_int_tuple(raw.get("thio_sites", []), f"{name}.thio_sites", len(seq_raw))
        calc = _to_int_tuple(raw.get("calcification_sites", []), f"{name}.calcification_sites", len(seq_raw))
        exhaust = self._build_exhaust_spec(raw.get("oxygen_exhaust_channel", {}))
        ss_hint = str(raw.get("secondary_structure_hint", "auto")).lower()
        if ss_hint not in {"auto", "helix", "sheet", "loop"}:
            raise SandboxValidationError(
                f"PeptideDomain '{name}' secondary_structure_hint must be auto|helix|sheet|loop."
            )
        role = str(raw.get("role", "scaffold")).lower()
        return PeptideDomainSpec(
            name=name,
            sequence=seq_raw,
            position=pos,
            euler_angles=euler,
            thio_sites=thio,
            calcification_sites=calc,
            oxygen_exhaust_channel=exhaust,
            secondary_structure_hint=ss_hint,
            role=role,
        )

    def _build_cluster_spec(self, raw: Any, idx: int) -> MetalClusterSpec:
        if not isinstance(raw, dict) or raw.get("__kind__") != "MetalCluster":
            raise SandboxValidationError(
                f"clusters[{idx}] must be a MetalCluster subclass or MetalCluster(...) declaration."
            )
        name = str(raw.get("name", f"Cluster_{idx + 1}"))
        formula = str(raw.get("formula", "")).strip()
        elements_raw = raw.get("elements", [])

        elements: List[str] = []
        if elements_raw:
            if not isinstance(elements_raw, (list, tuple)):
                raise SandboxValidationError(f"MetalCluster '{name}' elements must be a list of element symbols.")
            for sym in elements_raw:
                if not isinstance(sym, str) or sym not in atomic_numbers or atomic_numbers[sym] == 0:
                    raise SandboxValidationError(
                        f"MetalCluster '{name}' contains invalid periodic table element: {sym!r}."
                    )
                elements.append(sym)
        elif formula:
            elements = _parse_chemical_formula(formula)
        else:
            raise SandboxValidationError(
                f"MetalCluster '{name}' must specify either 'elements' or 'formula'."
            )

        if len(elements) > 32:
            raise SandboxValidationError(
                f"MetalCluster '{name}' has {len(elements)} atoms (max 32 per cluster)."
            )

        coord_radius = _to_float(raw.get("coordination_radius", 2.4), f"{name}.coordination_radius", 0.8, 12.0)
        pos = _to_vec3(raw.get("position", (0.0, 0.0, 0.0)), f"{name}.position")
        euler = _to_vec3(raw.get("euler_angles", (0.0, 0.0, 0.0)), f"{name}.euler_angles")
        geometry = str(raw.get("geometry", "planar_clamp")).lower()
        stage_raw = raw.get("stage", 1)
        if isinstance(stage_raw, bool) or not isinstance(stage_raw, int) or stage_raw not in (0, 1, 2):
            raise SandboxValidationError(f"MetalCluster '{name}'.stage must be 0, 1, or 2.")
        ox_state = _to_float(raw.get("oxidation_state", 2.0), f"{name}.oxidation_state", -4.0, 10.0)

        return MetalClusterSpec(
            name=name,
            elements=tuple(elements),
            coordination_radius=coord_radius,
            position=pos,
            euler_angles=euler,
            geometry=geometry,
            stage=stage_raw,
            oxidation_state=ox_state,
        )

    def _build_pulse_spec(self, raw: Any) -> PulseProtocolSpec:
        if raw is None:
            return PulseProtocolSpec()
        if not isinstance(raw, dict) or raw.get("__kind__") != "PulseProtocol":
            raise SandboxValidationError(
                "pulse_protocol must be a PulseProtocol subclass or PulseProtocol(...) declaration."
            )
        waveform = str(raw.get("waveform", "square")).lower()
        if waveform not in {"square", "biphasic_square", "chirped_square"}:
            raise SandboxValidationError(
                f"Unsupported waveform '{waveform}'. Use square, biphasic_square, or chirped_square."
            )
        freq_thz = raw.get("frequency_thz", None)
        if freq_thz is not None:
            freq_ghz = _to_float(freq_thz, "frequency_thz", 0.0, 100.0) * 1000.0
        else:
            freq_ghz = _to_float(raw.get("frequency_ghz", 10.0), "frequency_ghz", 0.0, 100000.0)
        efield = _to_float(
            raw.get("electric_field_v_per_angstrom", 0.45),
            "electric_field_v_per_angstrom",
            0.0,
            10.0,
        )
        duty = _to_float(raw.get("duty_cycle", 0.5), "duty_cycle", 0.05, 0.95)
        delay_fs = _to_float(raw.get("stage_phase_delay_fs", 0.0), "stage_phase_delay_fs", 0.0, 5000.0)
        spin_bias = _to_float(raw.get("spin_frustration_bias_t", 0.0), "spin_frustration_bias_t", 0.0, 50.0)
        repair = _to_float(raw.get("self_repair_rate", 0.0), "self_repair_rate", 0.0, 2.0)

        return PulseProtocolSpec(
            waveform=waveform,
            frequency_ghz=freq_ghz,
            electric_field_v_per_angstrom=efield,
            duty_cycle=duty,
            stage_phase_delay_fs=delay_fs,
            spin_frustration_bias_t=spin_bias,
            self_repair_rate=repair,
        )

    def _build_buffer_spec(self, raw: Any) -> BufferSpec:
        if raw is None:
            return BufferSpec()
        if not isinstance(raw, dict) or raw.get("__kind__") != "BufferConditions":
            raise SandboxValidationError(
                "buffer must be a BufferConditions subclass or BufferConditions(...) declaration."
            )
        temp_c = _to_float(raw.get("temperature_c", 25.0), "temperature_c", -20.0, 150.0)
        ph = _to_float(raw.get("ph", 7.4), "ph", 0.0, 14.0)
        pressure = _to_float(raw.get("pressure_atm", 1.0), "pressure_atm", 0.01, 1000.0)
        ionic = _to_float(raw.get("ionic_strength_m", 0.15), "ionic_strength_m", 0.0, 5.0)
        substrate = str(raw.get("substrate_type", "H2O")).upper()
        if substrate not in {"H2O", "D2O"}:
            raise SandboxValidationError("buffer.substrate_type must be 'H2O' or 'D2O'.")
        return BufferSpec(
            temperature_c=temp_c,
            ph=ph,
            pressure_atm=pressure,
            ionic_strength_m=ionic,
            substrate_type=substrate,
        )

    def _build_assembly_config(self, cls: _DeclaredClass, source_label: str) -> AssemblyConfig:
        attrs = cls.attrs
        name = str(attrs.get("name", cls.name))
        scenario_id = str(attrs.get("scenario_id", "hydrolysis")).lower()
        if scenario_id not in {"hydrolysis", "pp_fusion"}:
            raise SandboxValidationError(
                f"Assembly '{name}' scenario_id must be 'hydrolysis' or 'pp_fusion', got '{scenario_id}'."
            )

        raw_domains = attrs.get("domains", [])
        if not isinstance(raw_domains, (list, tuple)) or len(raw_domains) == 0:
            raise SandboxValidationError(
                f"Assembly '{name}' must define at least one PeptideDomain in 'domains'."
            )
        domains = tuple(self._build_domain_spec(d, i) for i, d in enumerate(raw_domains))

        raw_clusters = attrs.get("clusters", [])
        if not isinstance(raw_clusters, (list, tuple)) or len(raw_clusters) == 0:
            raise SandboxValidationError(
                f"Assembly '{name}' must define at least one MetalCluster in 'clusters'."
            )
        clusters = tuple(self._build_cluster_spec(c, i) for i, c in enumerate(raw_clusters))

        pulse = self._build_pulse_spec(attrs.get("pulse_protocol", None))
        buf = self._build_buffer_spec(attrs.get("buffer", None))

        return AssemblyConfig(
            name=name,
            scenario_id=scenario_id,
            domains=domains,
            clusters=clusters,
            pulse_protocol=pulse,
            buffer=buf,
            source_label=source_label,
        )


def parse_assembly_code(source_code: str, source_label: str = "editor") -> AssemblyConfig:
    """Safely parse declarative Python design code into a validated AssemblyConfig.

    Raises:
        SandboxSecurityError: If forbidden constructs or protected attributes appear.
        SandboxValidationError: If parameters fail biophysical schema validation.
    """
    extractor = _SandboxASTExtractor()
    return extractor.parse(source_code, source_label=source_label)
