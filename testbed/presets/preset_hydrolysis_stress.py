"""Preset Testbed 1: Electro-oxidative hydrolysis activity & T/pH/H2O2 durability."""

TESTBED_META = {
    "name": "Hydrolysis Activity & Compound Stress Testbed",
    "description": (
        "Places H2O substrate and applies simultaneous warming, mild acidity, and trace H2O2 "
        "oxidative perturbation; verifies structural integrity and O2/H2 evolution."
    ),
}


def run_testbed(actuator, judge):
    # 1. Place H2O substrate near the active pocket
    actuator.place_molecule("H2O", dose=25.0, position=(0.0, 0.0, 0.5))

    # 2. Apply simultaneous thermal, pH, and mild oxidizer stress
    with actuator.parallel():
        actuator.set_temperature(34.0)
        actuator.set_ph(7.0)
        actuator.place_molecule("H2O2", dose=2.0, position=(2.5, 0.0, 0.0))
        actuator.delay(duration_ns=12.0)

    # 3. Clear residual oxidizer and continue catalytic turnover
    actuator.remove_molecule("H2O2", dose=2.0, position=(2.5, 0.0, 0.0), radius=5.0)
    actuator.delay(duration_ns=10.0)

    # 4. Judge evaluation (returns True/False signal to engine)
    alive = not judge.is_disintegrated()
    intact = not judge.is_deformed(rmsd_threshold=2.6)
    o2_ok = judge.has_molecule_concentration("O2", op=">=", target=0.5, match_mode="exact")
    h2_ok = judge.has_molecule_concentration("H2", op=">", target=0.5, match_mode="exact")
    return alive and intact and o2_ok and h2_ok
