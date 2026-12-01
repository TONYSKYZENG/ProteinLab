"""Preset Testbed 2: Simultaneous proton particle beam + 511 keV gamma irradiation."""

TESTBED_META = {
    "name": "Dual-Field Radiation Anti-Carbonization Testbed",
    "description": (
        "Fires proton particle source and 511 keV gamma ray source simultaneously inside a "
        "parallel() block, clears radiolysis radicals, and checks integrity."
    ),
}


def run_testbed(actuator, judge):
    actuator.set_temperature(24.0)
    actuator.set_ph(7.3)
    actuator.place_molecule("H2O", dose=15.0, position=(0.0, 0.0, 0.0))

    # Simultaneous dual-field irradiation: proton beam + 511 keV gamma rays
    with actuator.parallel():
        actuator.particle_source(
            particle="proton", dose=18.0, duration_ns=8.0, energy_kev=200.0, position=(0.0, 0.0, 0.0)
        )
        actuator.ray_source(
            ray_type="gamma", dose=20.0, duration_ns=8.0, energy_kev=511.0, position=(0.0, 0.0, 0.0)
        )

    # Scavenge radiolytic OH radicals and allow relaxation
    actuator.remove_molecule("OH_radical", dose=None, position=(0.0, 0.0, 0.0), radius=12.0)
    actuator.delay(duration_ns=6.0)

    # Verify non-disintegration, non-deformation, and low residual OH_radical
    alive = not judge.is_disintegrated()
    intact = not judge.is_deformed(rmsd_threshold=2.8)
    clean = judge.has_molecule_concentration("OH_radical", op="<=", target=0.2, match_mode="exact")
    return alive and intact and clean
