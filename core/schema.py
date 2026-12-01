"""Declarative schema definitions for ProteinLab supramolecular designs.

Users subclass or instantiate `PeptideDomain`, `MetalCluster`, `PulseProtocol`,
`BufferConditions`, and `SupramolecularAssembly` in declarative Python code.
The AST sandbox parser statically extracts these declarations into validated,
immutable `*Spec` dataclasses without executing arbitrary user code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Declarative Base Classes (for IDE completion, type checking, and templates)
# ---------------------------------------------------------------------------


class OxygenExhaustChannel:
    """Declarative specification for an O-radical evacuation channel."""

    enabled: bool = False
    pore_radius_angstrom: float = 1.8
    conductance: float = 0.0
    hydrophobic_lining: bool = True
    direction: Tuple[float, float, float] = (0.0, 0.0, 1.0)

    def __init__(
        self,
        enabled: bool = False,
        pore_radius_angstrom: float = 1.8,
        conductance: float = 0.0,
        hydrophobic_lining: bool = True,
        direction: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    ) -> None:
        self.enabled = enabled
        self.pore_radius_angstrom = pore_radius_angstrom
        self.conductance = conductance
        self.hydrophobic_lining = hydrophobic_lining
        self.direction = direction


class PeptideDomain:
    """Declarative base class for a polypeptide structural/catalytic domain."""

    name: str = "Domain"
    sequence: str = "MAAEELKKLLKEAAK"
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    euler_angles: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    thio_sites: List[int] = []
    calcification_sites: List[int] = []
    oxygen_exhaust_channel: Dict[str, object] = {}
    secondary_structure_hint: str = "auto"  # "auto" | "helix" | "sheet" | "loop"
    role: str = "scaffold"  # "scaffold" | "stage1_planar_clamp" | "stage2_c3_chuck" | "catalytic_pocket" | "shield_shell"

    def __init__(
        self,
        name: str = "Domain",
        sequence: str = "MAAEELKKLLKEAAK",
        position: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        euler_angles: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        thio_sites: Optional[List[int]] = None,
        calcification_sites: Optional[List[int]] = None,
        oxygen_exhaust_channel: Optional[Dict[str, object]] = None,
        secondary_structure_hint: str = "auto",
        role: str = "scaffold",
    ) -> None:
        self.name = name
        self.sequence = sequence
        self.position = position
        self.euler_angles = euler_angles
        self.thio_sites = list(thio_sites or [])
        self.calcification_sites = list(calcification_sites or [])
        self.oxygen_exhaust_channel = dict(oxygen_exhaust_channel or {})
        self.secondary_structure_hint = secondary_structure_hint
        self.role = role


class MetalCluster:
    """Declarative base class for arbitrary periodic-table metal / actinide clusters."""

    name: str = "Cluster"
    elements: List[str] = ["Mn", "Mn", "Ca"]
    formula: str = ""
    coordination_radius: float = 2.4
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    euler_angles: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    geometry: str = "planar_clamp"  # "planar_clamp" | "c3_tripod" | "cubane" | "octahedral" | "tetrahedral" | "linear"
    stage: int = 1  # 1 = primary / planar clamp, 2 = vertical C3 three-jaw chuck, 0 = auxiliary
    oxidation_state: float = 2.0

    def __init__(
        self,
        name: str = "Cluster",
        elements: Optional[List[str]] = None,
        formula: str = "",
        coordination_radius: float = 2.4,
        position: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        euler_angles: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        geometry: str = "planar_clamp",
        stage: int = 1,
        oxidation_state: float = 2.0,
    ) -> None:
        self.name = name
        self.elements = list(elements or [])
        self.formula = formula
        self.coordination_radius = coordination_radius
        self.position = position
        self.euler_angles = euler_angles
        self.geometry = geometry
        self.stage = stage
        self.oxidation_state = oxidation_state


class PulseProtocol:
    """Declarative base class for GHz/THz square-wave excitation & self-repair."""

    waveform: str = "square"  # "square" | "biphasic_square" | "chirped_square"
    frequency_ghz: float = 10.0
    frequency_thz: Optional[float] = None
    electric_field_v_per_angstrom: float = 0.45
    duty_cycle: float = 0.5
    stage_phase_delay_fs: float = 0.0
    spin_frustration_bias_t: float = 0.0
    self_repair_rate: float = 0.0

    def __init__(
        self,
        waveform: str = "square",
        frequency_ghz: float = 10.0,
        frequency_thz: Optional[float] = None,
        electric_field_v_per_angstrom: float = 0.45,
        duty_cycle: float = 0.5,
        stage_phase_delay_fs: float = 0.0,
        spin_frustration_bias_t: float = 0.0,
        self_repair_rate: float = 0.0,
    ) -> None:
        self.waveform = waveform
        self.frequency_ghz = frequency_ghz
        self.frequency_thz = frequency_thz
        self.electric_field_v_per_angstrom = electric_field_v_per_angstrom
        self.duty_cycle = duty_cycle
        self.stage_phase_delay_fs = stage_phase_delay_fs
        self.spin_frustration_bias_t = spin_frustration_bias_t
        self.self_repair_rate = self_repair_rate


class BufferConditions:
    """Declarative base class for experimental buffer thermodynamics."""

    temperature_c: float = 25.0
    ph: float = 7.4
    pressure_atm: float = 1.0
    ionic_strength_m: float = 0.15
    substrate_type: str = "H2O"  # "H2O" | "D2O"

    def __init__(
        self,
        temperature_c: float = 25.0,
        ph: float = 7.4,
        pressure_atm: float = 1.0,
        ionic_strength_m: float = 0.15,
        substrate_type: str = "H2O",
    ) -> None:
        self.temperature_c = temperature_c
        self.ph = ph
        self.pressure_atm = pressure_atm
        self.ionic_strength_m = ionic_strength_m
        self.substrate_type = substrate_type


class SupramolecularAssembly:
    """Top-level declarative assembly combining domains, clusters, pulse, and buffer."""

    name: str = "UntitledAssembly"
    scenario_id: str = "hydrolysis"
    domains: List[PeptideDomain] = []
    clusters: List[MetalCluster] = []
    pulse_protocol: Optional[PulseProtocol] = None
    buffer: Optional[BufferConditions] = None


# ---------------------------------------------------------------------------
# Validated Immutable Engine Specs (produced exclusively by sandbox_parser)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExhaustChannelSpec:
    enabled: bool = False
    pore_radius_angstrom: float = 1.8
    conductance: float = 0.0
    hydrophobic_lining: bool = True
    direction: Tuple[float, float, float] = (0.0, 0.0, 1.0)


@dataclass(frozen=True)
class PeptideDomainSpec:
    name: str
    sequence: str
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    euler_angles: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    thio_sites: Tuple[int, ...] = ()
    calcification_sites: Tuple[int, ...] = ()
    oxygen_exhaust_channel: ExhaustChannelSpec = field(default_factory=ExhaustChannelSpec)
    secondary_structure_hint: str = "auto"
    role: str = "scaffold"


@dataclass(frozen=True)
class MetalClusterSpec:
    name: str
    elements: Tuple[str, ...]
    coordination_radius: float = 2.4
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    euler_angles: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    geometry: str = "planar_clamp"
    stage: int = 1
    oxidation_state: float = 2.0


@dataclass(frozen=True)
class PulseProtocolSpec:
    waveform: str = "square"
    frequency_ghz: float = 10.0
    electric_field_v_per_angstrom: float = 0.45
    duty_cycle: float = 0.5
    stage_phase_delay_fs: float = 0.0
    spin_frustration_bias_t: float = 0.0
    self_repair_rate: float = 0.0

    @property
    def frequency_thz(self) -> float:
        return self.frequency_ghz / 1000.0


@dataclass(frozen=True)
class BufferSpec:
    temperature_c: float = 25.0
    ph: float = 7.4
    pressure_atm: float = 1.0
    ionic_strength_m: float = 0.15
    substrate_type: str = "H2O"


@dataclass(frozen=True)
class AssemblyConfig:
    name: str
    scenario_id: str
    domains: Tuple[PeptideDomainSpec, ...]
    clusters: Tuple[MetalClusterSpec, ...]
    pulse_protocol: PulseProtocolSpec
    buffer: BufferSpec = field(default_factory=BufferSpec)
    source_label: str = "editor"
