"""Preset Task 2: THz phase-locked dual-stage tweezer femtometer p-p fusion gauntlet."""

TASK_META = {
    "name": "Task 2: THz Dual-Stage Tweezer p-p Fusion Gauntlet",
    "description": (
        "Unlocks Os/Ir/W and Th/Lu/Gd heavy/actinide elements in a cryo-stabilized 18 C "
        "parallel THz pre-excitation chamber; includes two cycles: Cycle 1 passes dual-field "
        "radiation armor testing, and Cycle 2 verifies femtometer p-p fusion deuterium products."
    ),
    "scenario_id": "pp_fusion",
    "starter_template": "pp_fusion",
}

# 1. Material and resource constraints for this Task
MATERIAL_CONSTRAINTS = {
    "max_batches": 6,
    "aliquots_per_batch": 5,
    "allowed_elements": ["Os", "Ir", "W", "Th", "Lu", "Gd", "U", "Mn", "Ca", "O", "S"],
    "forbidden_elements": [],
    "max_domains": 5,
    "max_clusters": 3,
    "max_sequence_length": 250,
    "max_particle_dose": 120.0,
    "max_ray_dose": 120.0,
}


# 2. Initial chamber environment (via unified core.lab_ops with parallel pre-excitation)
def setup_initial_conditions(ops):
    ops.place_molecule("H2O", dose=25.0, position=(0.0, 0.0, 0.4))
    with ops.parallel():
        ops.set_temperature(18.0)
        ops.set_ph(7.2)
        ops.ray_source(ray_type="thz", dose=8.0, duration_ns=4.0, energy_kev=0.02, position=(0.0, 0.0, 0.0))


# 3. Multi-cycle Free-Interaction -> Testbed sequence
CYCLES = [
    {
        "name": "Cycle 1: Dual-Field Radiation Armor Endurance",
        "testbed": "preset::preset_radiation_endurance.py",
    },
    {
        "name": "Cycle 2: Femtometer p-p Fusion Product Verification",
        "testbed": "preset::preset_pp_fusion_verify.py",
    },
]
