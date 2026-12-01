"""Preset Testbed 3: Femtometer p-p fusion deuterium product & structural verification."""

TESTBED_META = {
    "name": "Femtometer p-p Fusion Comprehensive Verification",
    "description": (
        "Injects H2O with parallel THz excitation, cryo-thermal stabilization, and gamma "
        "background; verifies HD (exact) and D2-family (fuzzy) products plus integrity."
    ),
}


def run_testbed(actuator, judge):
    actuator.place_molecule("H2O", dose=20.0, position=(0.0, 0.0, 0.4))

    # Parallel cryo stabilization + THz drive + 511 keV gamma stress
    with actuator.parallel():
        actuator.set_temperature(18.0)
        actuator.set_ph(7.2)
        actuator.ray_source(ray_type="thz", dose=12.0, duration_ns=15.0, energy_kev=0.02, position=(0.0, 0.0, 0.0))
        actuator.ray_source(ray_type="gamma", dose=10.0, duration_ns=15.0, energy_kev=511.0, position=(0.0, 0.0, 1.0))

    actuator.delay(duration_ns=15.0)

    # Combined exact & fuzzy verification
    alive = not judge.is_disintegrated()
    intact = not judge.is_deformed(rmsd_threshold=2.5)
    hd_exact = judge.has_molecule_concentration("HD", op=">=", target=0.25, match_mode="exact")
    deuterium_fuzzy = judge.has_molecule_concentration(
        "D2", op=">", target=0.30, match_mode="fuzzy", similarity_threshold=0.75
    )
    return alive and intact and hd_exact and deuterium_fuzzy
