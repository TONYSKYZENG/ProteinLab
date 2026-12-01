"""Comprehensive end-to-end verification tests for the ProteinLab Testbed subsystem."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.instruments import InstrumentOperationError, InstrumentSuite
from core.physics_engine import ProteinLockedInTestbedError, ProteinPhysicsEngine
from core.sandbox_parser import parse_assembly_code
from scenarios.scenario_hydrolysis import HYDROLYSIS_TEMPLATE_CODE
from scenarios.scenario_pp_fusion import PP_FUSION_TEMPLATE_CODE
from testbed.loader import save_usr_testbed, scan_testbeds
from testbed.molecules import make_molecule, molecule_similarity, register_molecule, resolve_molecule
from testbed.runtime import TestbedExecutionError, TestbedRunner


def test_lockout_and_engine_signal() -> None:
    print("[1/6] Testing Requirement #1 (protein locked after entering Testbed) & #4 (PASS/FAIL signal API)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)
    runner = TestbedRunner(engine)

    received_signals = []
    engine.register_testbed_signal_callback(lambda res: received_signals.append(res.passed))

    cfg = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    tubes = suite.synthesize_batch(cfg, num_aliquots=2)
    t0, t1 = tubes[0], tubes[1]

    assert engine.get_last_testbed_signal() is None

    def simple_tb(actuator, judge):
        actuator.place_molecule("H2O", dose=20.0, position=(0.0, 0.0, 0.5))
        actuator.delay(duration_ns=10.0)
        return (not judge.is_disintegrated()) and judge.has_molecule_concentration("O2", op=">=", target=0.2)

    res = runner.run(t0, simple_tb, testbed_name="SimplePassTB")
    assert res.passed is True
    assert engine.get_last_testbed_signal() is True
    assert engine.get_last_testbed_result() is res
    assert received_signals == [True]

    # Protein t0 is now permanently LOCKED — no external operations allowed!
    try:
        engine.advance_time(1.0e6, aliquot_ids=[t0])
        raise AssertionError("Engine allowed advance_time on Testbed-locked protein!")
    except ProteinLockedInTestbedError:
        pass

    try:
        suite.run_dls(t0)
        raise AssertionError("Instrument allowed DLS on Testbed-locked protein!")
    except InstrumentOperationError:
        pass

    try:
        runner.run(t0, simple_tb, testbed_name="ReRunBlocked")
        raise AssertionError("Runner allowed re-submitting already locked protein!")
    except TestbedExecutionError:
        pass

    # Unlocked tube t1 remains completely operable
    dls1 = suite.run_dls(t1)
    assert dls1.aliquot_status_after == "ACTIVE"
    print("    OK: Locked aliquot strictly blocks advance_time/instruments/re-run; engine PASS signal exported.")


def test_actuator_apis_parallel_and_custom_molecules() -> None:
    print("[2/6] Testing Requirement #3 (all Actuator APIs, parallel block, unified preset & custom molecules)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)
    runner = TestbedRunner(engine)

    # Register a custom user-defined molecule & also test inline formula string
    custom_ethanol = register_molecule(make_molecule("Ethanol", "C2H5OH", category="custom", reactivity=0.2))
    assert molecule_similarity(resolve_molecule("Ethanol"), resolve_molecule("C2H5OH"), exact=True) == 1.0

    cfg = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    tubes = suite.synthesize_batch(cfg, num_aliquots=2)

    def full_actuator_tb(actuator, judge):
        actuator.place_molecule("H2O", dose=15.0, position=(0.0, 0.0, 0.0))
        actuator.place_molecule(custom_ethanol, dose=4.0, position=(2.0, 0.0, 0.0))
        actuator.place_molecule("C2H6O", dose=2.0, position=(2.5, 0.0, 0.0))  # isomer of ethanol!

        with actuator.parallel():
            actuator.set_temperature(30.0)
            actuator.set_ph(7.2)
            actuator.particle_source(particle="proton", dose=8.0, duration_ns=5.0, energy_kev=100.0)
            actuator.ray_source(ray_type="gamma", dose=8.0, duration_ns=5.0, energy_kev=511.0)
            actuator.delay(duration_ns=8.0)

        actuator.remove_molecule("OH_radical", dose=None, position=(0.0, 0.0, 0.0), radius=15.0)

        # Verify all 5 comparison operators + exact & fuzzy matching on preset & custom molecules
        c_eq = judge.has_molecule_concentration("Ethanol", op="==", target=6.0, match_mode="exact", tol=0.05)
        c_gt = judge.has_molecule_concentration("O2", op=">", target=0.1, match_mode="exact")
        c_lt = judge.has_molecule_concentration("OH_radical", op="<", target=0.05, match_mode="exact")
        c_ge = judge.has_molecule_concentration("C2H5OH", op=">=", target=6.0, match_mode="exact")
        c_le = judge.has_molecule_concentration("Ethanol", op="<=", target=6.1, match_mode="exact")
        c_fuzzy = judge.has_molecule_concentration("CH3OH", op=">=", target=5.5, match_mode="fuzzy", similarity_threshold=0.70)
        return c_eq and c_gt and c_lt and c_ge and c_le and c_fuzzy and (not judge.is_disintegrated())

    res = runner.run(tubes[0], full_actuator_tb, testbed_name="FullActuatorParallelTest")
    assert res.passed is True, f"Full actuator test failed: {res}"
    assert any(line.startswith("[PARALLEL]") for line in res.actuator_log)
    # Parallel block max(5, 5, 8) = 8 ns (not 5+5+8=18 ns!)
    assert 7.5 <= res.elapsed_testbed_ns <= 9.5, f"Expected parallel elapsed ~8ns, got {res.elapsed_testbed_ns}"

    # Also test lethal extreme temperature/pH + radiation triggers FAIL signal cleanly
    def lethal_tb(actuator, judge):
        with actuator.parallel():
            actuator.set_temperature(135.0)
            actuator.set_ph(1.5)
            actuator.ray_source("gamma", dose=150.0, duration_ns=15.0, energy_kev=511.0)
        return (not judge.is_disintegrated()) and (not judge.is_deformed(rmsd_threshold=2.5))

    res_fail = runner.run(tubes[1], lethal_tb, testbed_name="LethalStressTest")
    assert res_fail.passed is False
    assert res_fail.disintegrated is True
    assert engine.get_last_testbed_signal() is False
    print("    OK: Parallel execution, all 5 comparison ops, exact/fuzzy matching, and FAIL signal verified.")


def test_presets_and_usr_testbed_loader() -> None:
    print("[3/6] Testing Requirement #2 (testbed/presets/ & usr/testbed/ plain-Python scanning & execution)...")
    entries = scan_testbeds(include_usr=True, create_usr_dir=True)
    preset_keys = {e.key for e in entries if e.source_kind == "preset" and e.is_valid}
    assert "preset::preset_hydrolysis_stress.py" in preset_keys
    assert "preset::preset_radiation_endurance.py" in preset_keys
    assert "preset::preset_pp_fusion_verify.py" in preset_keys

    # Run all 3 built-in presets against matching designs
    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)
    runner = TestbedRunner(engine)

    hydro_tubes = suite.synthesize_batch(parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE), num_aliquots=3)
    fusion_tubes = suite.synthesize_batch(parse_assembly_code(PP_FUSION_TEMPLATE_CODE), num_aliquots=2)

    by_key = {e.key: e for e in entries}
    r1 = runner.run(hydro_tubes[0], by_key["preset::preset_hydrolysis_stress.py"].run_fn, testbed_name="preset1")
    assert r1.passed is True, f"Preset 1 should PASS for Scenario 1 catalyst: {r1}"

    r2 = runner.run(hydro_tubes[1], by_key["preset::preset_radiation_endurance.py"].run_fn, testbed_name="preset2")
    assert r2.passed is True, f"Preset 2 should PASS for shielded Scenario 1 catalyst: {r2}"

    r3 = runner.run(fusion_tubes[0], by_key["preset::preset_pp_fusion_verify.py"].run_fn, testbed_name="preset3")
    assert r3.passed is True, f"Preset 3 should PASS for Scenario 2 fusion tweezer: {r3}"

    # Verify Scenario 1 catalyst FAILS Scenario 2 fusion verification testbed (no HD/D2 produced!)
    r3_neg = runner.run(hydro_tubes[2], by_key["preset::preset_pp_fusion_verify.py"].run_fn, testbed_name="preset3_neg")
    assert r3_neg.passed is False, f"Hydrolysis catalyst should FAIL fusion testbed: {r3_neg}"

    # Test usr/testbed/ save & discovery
    usr_code = '''
TESTBED_META = {"name": "USR临时测试床", "description": "验证 usr/testbed 扫描"}
def run_testbed(actuator, judge):
    actuator.delay(duration_ns=2.0)
    return not judge.is_disintegrated()
'''
    saved = save_usr_testbed("_tmp_usr_tb_test.py", usr_code)
    saved.unlink(missing_ok=True)
    saved2 = save_usr_testbed("usr_verify_tb.py", usr_code)
    try:
        entries2 = scan_testbeds(include_usr=True)
        assert any(e.source_kind == "usr" and e.is_valid and e.file_path.name == "usr_verify_tb.py" for e in entries2)
    finally:
        saved2.unlink(missing_ok=True)
    print("    OK: All 3 preset Testbeds + usr/testbed/ loading & execution passed.")


def test_visual_testbed_editor_gui() -> None:
    print("[4/6] Testing Requirement #5 (PyQt5 Visual Drag-and-Drop Testbed Editor GUI & Python generation)...")
    from PyQt5.QtCore import QPointF
    from PyQt5.QtWidgets import QApplication
    from testbed.visual_editor import TestbedVisualEditorDialog

    app = QApplication.instance() or QApplication(sys.argv)
    dlg = TestbedVisualEditorDialog()
    dlg.show()
    app.processEvents()

    # Drag/add an additional particle_source INSIDE the existing parallel box (y=128..363)
    p_blk = dlg.add_block(
        "particle_source",
        {"particle": "proton", "dose": 6.0, "duration_ns": 5.0, "energy_kev": 100.0},
        QPointF(110, 290),
    )
    assert p_blk is not None
    # Also add a fuzzy judge block
    dlg.add_block(
        "judge_concentration",
        {"molecule": "H2", "op": ">=", "target": 0.2, "match_mode": "fuzzy", "similarity_threshold": 0.75},
        QPointF(100, 670),
    )
    app.processEvents()

    code = dlg.get_generated_code()
    assert "with actuator.parallel():" in code
    assert "actuator.particle_source(" in code
    assert "actuator.ray_source(" in code
    assert "match_mode='fuzzy'" in code

    # Save generated code to usr/testbed/, load it, and actually RUN it on a real protein!
    saved_path = save_usr_testbed("visual_generated_verify.py", code)
    try:
        entries = scan_testbeds(include_usr=True)
        entry = next(e for e in entries if e.file_path.name == "visual_generated_verify.py")
        assert entry.is_valid
        engine = ProteinPhysicsEngine(max_batches=3)
        suite = InstrumentSuite(engine)
        tubes = suite.synthesize_batch(parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE), num_aliquots=1)
        res = TestbedRunner(engine).run(tubes[0], entry.run_fn, testbed_name=entry.name)
        assert res.passed is True, f"Visually generated Testbed failed execution: {res}"
        assert engine.get_last_testbed_signal() is True
    finally:
        saved_path.unlink(missing_ok=True)
        dlg.close()
    print("    OK: Visual drag-and-drop editor generates valid parallel Testbed Python & passes live run.")


def test_main_window_one_click_test() -> None:
    print("[5/6] Testing Requirement #6 (Main Window '一键测试' button, lockout UI, & Visual Editor launch)...")
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import ProteinLabMainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    win = ProteinLabMainWindow()
    win.show()
    app.processEvents()

    assert win.testbed_combo.count() >= 3
    # Synthesize Scenario 1 protein
    win.code_panel.btn_synthesize.click()
    app.processEvents()
    assert win.engine.available_aliquot_count == 5

    # Select preset_hydrolysis_stress and click One-Click Test
    idx = win.testbed_combo.findData("preset::preset_hydrolysis_stress.py")
    assert idx >= 0
    win.testbed_combo.setCurrentIndex(idx)
    win.btn_one_click_test.click()
    app.processEvents()

    # Engine signal must be True (PASS), badge updated, available aliquots dropped 5->4, and instrument buttons disabled for locked tube!
    assert win.engine.get_last_testbed_signal() is True
    assert "PASS" in win.testbed_signal_badge.text()
    assert win.engine.available_aliquot_count == 4
    assert win.instrument_panel.btn_dls.isEnabled() is False

    # Open visual editor from main window button
    win.btn_open_tb_editor.click()
    app.processEvents()
    assert win._testbed_editor_dlg is not None and win._testbed_editor_dlg.isVisible()
    win._testbed_editor_dlg.close()
    win.close()
    print("    OK: Main Window '一键测试' locks protein, updates signal badge, disables locked controls, & opens editor.")


def test_fuzzy_vs_exact_molecule_similarity() -> None:
    print("[6/6] Testing unified molecule exact vs fuzzy similarity semantics...")
    o2 = resolve_molecule("O2")
    h2o2 = resolve_molecule("H2O2")
    d2 = resolve_molecule("D2")
    hd = resolve_molecule("HD")
    ch4 = resolve_molecule("CH4")

    assert molecule_similarity(d2, hd, exact=True) == 0.0
    assert molecule_similarity(d2, hd, exact=False) >= 0.85
    assert molecule_similarity(o2, ch4, exact=False) < 0.35
    assert molecule_similarity(o2, h2o2, exact=False) > 0.45
    print("    OK: Exact & fuzzy similarity metrics behave consistently across preset and custom molecules.")


if __name__ == "__main__":
    test_lockout_and_engine_signal()
    test_actuator_apis_parallel_and_custom_molecules()
    test_presets_and_usr_testbed_loader()
    test_visual_testbed_editor_gui()
    test_main_window_one_click_test()
    test_fuzzy_vs_exact_molecule_similarity()
    print("\nALL 6 TESTBED VERIFICATION SUITES PASSED!")
