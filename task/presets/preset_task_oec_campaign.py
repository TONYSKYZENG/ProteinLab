"""Preset Task 1: Biomimetic OEC water-splitting catalyst multi-cycle campaign (no actinides)."""

TASK_META = {
    "name": "Task 1: Green Electro-Oxidative Hydrolysis Catalyst Campaign",
    "description": (
        "Forbids radioactive Th/U/Pu elements and limits synthesis to 5 batches; "
        "includes two Free-Interaction -> Testbed cycles: Cycle 1 verifies hydrolysis "
        "activity and environmental durability, and Cycle 2 verifies dual-field radiation endurance."
    ),
    "scenario_id": "hydrolysis",
    "starter_template": "hydrolysis",
}

# 1. Material and resource constraints for this Task
MATERIAL_CONSTRAINTS = {
    "max_batches": 5,
    "aliquots_per_batch": 5,
    "allowed_elements": ["Mn", "Ca", "O", "Fe", "S", "N", "Os", "Ir", "W", "Ru", "Zn"],
    "forbidden_elements": ["Th", "U", "Pu"],
    "max_domains": 4,
    "max_clusters": 2,
    "max_sequence_length": 220,
    "max_particle_dose": 80.0,
    "max_ray_dose": 80.0,
}


# 2. Initial chamber environment (via unified core.lab_ops)
def setup_initial_conditions(ops):
    ops.set_temperature(28.0)
    ops.set_ph(7.4)
    ops.place_molecule("H2O", dose=20.0, position=(0.0, 0.0, 0.5))
    ops.delay(duration_ns=5.0)


# 3. Multi-cycle Free-Interaction -> Testbed sequence
CYCLES = [
    {
        "name": "Cycle 1: Hydrolysis Activity & Compound Stress Screening",
        "testbed": "preset::preset_hydrolysis_stress.py",
    },
    {
        "name": "Cycle 2: Dual-Field Radiation Anti-Carbonization Audit",
        "testbed": "preset::preset_radiation_endurance.py",
    },
]
