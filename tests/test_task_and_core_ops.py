"""End-to-end verification tests for unified `core.lab_ops` & the `task/` subsystem."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.instruments import InstrumentSuite
from core.lab_ops import LabOperations, ReactionChamber
from core.physics_engine import ProteinPhysicsEngine
from core.sandbox_parser import parse_assembly_code
from scenarios.scenario_hydrolysis import HYDROLYSIS_TEMPLATE_CODE
from scenarios.scenario_pp_fusion import PP_FUSION_TEMPLATE_CODE
from task.loader import save_usr_task, scan_tasks
from task.runtime import MaterialConstraintViolationError, TaskLifecycleError
from testbed.runtime import TestbedRunner


def test_unified_core_lab_ops() -> None:
    print("[1/5] Testing Requirement #7 (unified core.lab_ops: stimuli, parallel, custom molecules, & instruments)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)
    cfg = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    tubes = suite.synthesize_batch(cfg, num_aliquots=2)

    chamber = ReactionChamber(engine=engine, aliquot=engine._get_aliquot(tubes[0]))
    ops = LabOperations(chamber=chamber, instruments=suite)

    # All core stimuli + parallel block + custom molecule via core.lab_ops
    from ase.build import molecule as ase_molecule
    benzene = ase_molecule("C6H6")
    ops.place_molecule("H2O", dose=15.0, position=(0.0, 0.0, 0.5))
    ops.place_molecule("C2H5OH", dose=3.0, position=(1.0, 0.0, 0.0))
    ops.place_molecule("Ca(OH)2", dose=2.0, position=(1.5, 0.0, 0.0))
    ops.place_molecule(benzene, dose=1.5, position=(2.0, 0.0, 0.0))

    # Verify placed deposits hold real multi-atom 3D molecular structures (not single atoms!)
    by_name = {d.spec.name: d for d in chamber.deposits}
    assert by_name["H2O"].spec.atom_count == 3 and len(by_name["H2O"].spec.bonds) == 2
    assert by_name["C2H5OH"].spec.atom_count == 9 and len(by_name["C2H5OH"].spec.bonds) == 8
    assert by_name["Ca(OH)2"].spec.atom_count == 5
    assert by_name["C6H6"].spec.atom_count == 12 and len(by_name["C6H6"].spec.bonds) == 12
    assert len(by_name["C6H6"].get_world_atoms()) == 12

    with ops.parallel():
        ops.set_temperature(30.0)
        ops.set_ph(7.3)
        ops.particle_source(particle="proton", dose=5.0, duration_ns=4.0, energy_kev=100.0)
        ops.ray_source(ray_type="gamma", dose=5.0, duration_ns=4.0, energy_kev=511.0)
        ops.delay(duration_ns=6.0)
    ops.remove_molecule("C2H5OH", dose=1.0, position=(1.0, 0.0, 0.0), radius=5.0)

    concs = chamber.total_concentrations()
    assert abs(concs.get("C2H5OH", 0.0) - 2.0) < 0.05
    assert concs.get("O2", 0.0) > 0.1

    # Unified instrument invocation through core.lab_ops
    dls = ops.use_instrument("dls", tubes[0])
    cd = ops.use_instrument("cd", tubes[0])
    gcms = ops.use_instrument("gcms", tubes[0])
    gamma = ops.use_instrument("gamma", tubes[0])
    act = ops.use_instrument("activity", tubes[0], substrate_conc=15.0)
    dsf = ops.use_instrument("dsf", tubes[1])
    assert dls.instrument_name == "DLS"
    assert cd.instrument_name == "CD"
    assert gcms.instrument_name == "GC-MS"
    assert gamma.instrument_name == "Gamma-HPGe"
    assert act.instrument_name == "Activity"
    assert dsf.aliquot_status_after == "RUINED"
    print("    OK: core.lab_ops unifies all environment stimuli, parallel(), custom molecules, & all 6 instruments.")


def test_task_constraints_cycles_carryover_and_revert() -> None:
    print("[2/5] Testing Requirements #1-#6 (Task constraints, init env, multi-cycle, state carry-over, revert, & result collection)...")
    entries = scan_tasks(include_usr=True, create_usr_dir=True)
    by_key = {e.key: e for e in entries if e.is_valid}
    assert "preset::preset_task_oec_campaign.py" in by_key
    assert "preset::preset_task_fusion_gauntlet.py" in by_key

    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)
    runner = TestbedRunner(engine)

    # Start Preset Task 1 (OEC campaign: forbids Th/U, 2 cycles with different Testbeds!)
    session = by_key["preset::preset_task_oec_campaign.py"].create_session(engine, suite, runner)
    assert session.total_cycles == 2
    init_env = session.get_environment_summary()
    assert init_env["temp_c"] == 28.0 and init_env["ph"] == 7.4
    assert init_env["molecules"].get("H2O", 0.0) >= 19.9

    # Material Constraint check: PP Fusion design contains Th -> MUST be rejected!
    cfg_fusion = parse_assembly_code(PP_FUSION_TEMPLATE_CODE)
    try:
        session.synthesize_assembly(cfg_fusion)
        raise AssertionError("Task material constraint failed to block forbidden element Th!")
    except MaterialConstraintViolationError:
        pass

    # Material Constraint check: excessive particle dose (>80) -> MUST be rejected!
    try:
        session.get_free_ops().particle_source("proton", dose=150.0, duration_ns=5.0)
        raise AssertionError("Task material constraint failed to block excessive particle dose!")
    except MaterialConstraintViolationError:
        pass

    # Valid Hydrolysis design synthesizes cleanly under constraints
    cfg_hydro = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    tubes = session.synthesize_assembly(cfg_hydro)
    assert len(tubes) == 5

    # Free interaction in Cycle 1: user modifies T -> 33.5C, pH -> 7.1, places custom molecule C2H5OH
    ops = session.get_free_ops(aliquot_id=tubes[0])
    ops.set_temperature(33.5)
    ops.set_ph(7.1)
    ops.place_molecule("C2H5OH", dose=4.5, position=(2.0, 0.0, 0.0))

    # Submit Cycle 1 (preset_hydrolysis_stress.py)
    rec1 = session.submit_current_cycle(tubes[0])
    assert rec1.cycle_index == 1 and rec1.passed is True
    assert rec1.pre_testbed_env["temp_c"] == 33.5
    assert rec1.pre_testbed_env["ph"] == 7.1
    assert abs(rec1.pre_testbed_env["molecules"].get("C2H5OH", 0.0) - 4.5) < 0.05

    # Requirement #5: In Cycle 2, WITHOUT editing or reverting, state MUST persist from before Cycle 1 Testbed!
    carry_env = session.get_environment_summary()
    assert carry_env["temp_c"] == 33.5 and carry_env["ph"] == 7.1
    assert abs(carry_env["molecules"].get("C2H5OH", 0.0) - 4.5) < 0.05

    # Now test explicit Revert to Initial Conditions!
    session.revert_to_initial_conditions()
    rev_env = session.get_environment_summary()
    assert rev_env["temp_c"] == 28.0 and rev_env["ph"] == 7.4
    assert "C2H5OH" not in rev_env["molecules"]

    # Submit Cycle 2 (preset_radiation_endurance.py — different Testbed!)
    rec2 = session.submit_current_cycle(tubes[1])
    assert rec2.cycle_index == 2 and rec2.passed is True
    assert rec2.testbed_ref != rec1.testbed_ref
    assert session.is_completed is True

    # Cannot submit a 3rd cycle after Task completes
    try:
        session.submit_current_cycle(tubes[2])
        raise AssertionError("Session allowed submitting beyond final cycle!")
    except TaskLifecycleError:
        pass

    summary = session.get_summary()
    assert summary["completed_cycles"] == 2 and summary["passed_cycles"] == 2 and summary["all_passed"] is True
    assert len(session.get_collected_results()) == 2
    print("    OK: Material constraints, multi-cycle Testbeds, state carry-over, revert-to-initial, & summary verified.")


def test_usr_task_scanning() -> None:
    print("[3/5] Testing usr/task/ custom plain-Python task scanning & saving...")
    code = '''
TASK_META = {"name": "USR自定义测试任务", "description": "验证 usr/task 读取", "scenario_id": "hydrolysis"}
MATERIAL_CONSTRAINTS = {"max_batches": 3, "forbidden_elements": ["Pu"]}
def setup_initial_conditions(ops):
    ops.set_temperature(26.0)
    ops.set_ph(7.2)
    ops.place_molecule("H2O", dose=15.0, position=(0.0, 0.0, 0.0))
CYCLES = [{"name": "单周期验收", "testbed": "preset::preset_hydrolysis_stress.py"}]
'''
    saved = save_usr_task("usr_verify_task.py", code)
    try:
        entries = scan_tasks(include_usr=True)
        assert any(e.source_kind == "usr" and e.is_valid and e.file_path.name == "usr_verify_task.py" for e in entries)
    finally:
        saved.unlink(missing_ok=True)
    print("    OK: usr/task/ plain-Python task files save and load cleanly.")


def test_visual_task_editor_gui() -> None:
    print("[4/5] Testing PyQt5 Visual Drag-and-Drop Task Editor GUI & generated Python execution...")
    from PyQt5.QtCore import QPointF
    from PyQt5.QtWidgets import QApplication
    from task.visual_editor import TaskVisualEditorDialog

    app = QApplication.instance() or QApplication(sys.argv)
    dlg = TaskVisualEditorDialog()
    dlg.show()
    app.processEvents()

    # Add a ray_source block inside the default parallel container (y=224..439)
    dlg.add_block(
        "ray_source",
        {"ray_type": "thz", "dose": 6.0, "duration_ns": 3.0, "energy_kev": 0.02},
        QPointF(105, 385),
    )
    app.processEvents()

    code = dlg.get_generated_code()
    assert "MATERIAL_CONSTRAINTS = {" in code
    assert "def setup_initial_conditions(ops):" in code
    assert "with ops.parallel():" in code
    assert "CYCLES = [" in code

    saved = save_usr_task("visual_generated_task_verify.py", code)
    try:
        entries = scan_tasks(include_usr=True)
        entry = next(e for e in entries if e.file_path.name == "visual_generated_task_verify.py")
        assert entry.is_valid and len(entry.cycles) == 2

        engine = ProteinPhysicsEngine(max_batches=5)
        suite = InstrumentSuite(engine)
        runner = TestbedRunner(engine)
        sess = entry.create_session(engine, suite, runner)
        tubes = sess.synthesize_assembly(parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE))
        r1 = sess.submit_current_cycle(tubes[0])
        r2 = sess.submit_current_cycle(tubes[1])
        assert r1.passed is True and r2.passed is True
    finally:
        saved.unlink(missing_ok=True)
        dlg.close()
    print("    OK: Visual Task Editor generates valid multi-cycle Python task & passes live execution.")


def test_main_window_task_loading_and_free_ops() -> None:
    print("[5/5] Testing Main Window Task loading, free env ops, revert, multi-cycle One-Click Test, & Task Editor...")
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import ProteinLabMainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    win = ProteinLabMainWindow()
    win.show()
    app.processEvents()

    # Load Preset Task 1 (OEC 2-cycle campaign)
    idx = win.task_combo.findData("preset::preset_task_oec_campaign.py")
    assert idx >= 0
    win.task_combo.setCurrentIndex(idx)
    win.btn_load_task.click()
    app.processEvents()

    assert win.active_task_session is not None
    assert win.active_task_session.total_cycles == 2
    assert win.testbed_combo.isEnabled() is False  # Locked to cycle 1's designated Testbed

    # Synthesize via main button
    win.code_panel.btn_synthesize.click()
    app.processEvents()
    assert win.engine.available_aliquot_count == 5

    # Modify free-interaction environment via right-panel Free Env Ops tab
    win.instrument_panel.env_spin_temp.setValue(31.0)
    win.instrument_panel.env_spin_ph.setValue(7.1)
    win.instrument_panel.btn_apply_tp.click()
    app.processEvents()
    assert win.active_task_session.get_environment_summary()["temp_c"] == 31.0

    # Submit Cycle 1 via One-Click Test
    win.btn_one_click_test.click()
    app.processEvents()
    assert win.engine.get_last_testbed_signal() is True
    assert win.active_task_session.current_cycle_index == 1
    # State persisted into Cycle 2
    assert win.active_task_session.get_environment_summary()["temp_c"] == 31.0

    # Revert to initial conditions via button
    win.instrument_panel.btn_revert_env.click()
    app.processEvents()
    assert win.active_task_session.get_environment_summary()["temp_c"] == 28.0

    # Select unlocked tube B01-T02 and submit Cycle 2 via One-Click Test
    idx_t2 = win.instrument_panel.aliquot_combo.findData("B01-T02")
    assert idx_t2 >= 0
    win.instrument_panel.aliquot_combo.setCurrentIndex(idx_t2)
    win.btn_one_click_test.click()
    app.processEvents()
    assert win.active_task_session.is_completed is True
    assert win.active_task_session.get_summary()["all_passed"] is True

    # Launch Task Visual Editor from main window button
    win.btn_open_task_editor.click()
    app.processEvents()
    assert win._task_editor_dlg is not None and win._task_editor_dlg.isVisible()
    win._task_editor_dlg.close()
    win.close()
    print("    OK: Main window Task loading, free env ops, revert, 2-cycle One-Click Test, & Task Editor all passed.")


if __name__ == "__main__":
    test_unified_core_lab_ops()
    test_task_constraints_cycles_carryover_and_revert()
    test_usr_task_scanning()
    test_visual_task_editor_gui()
    test_main_window_task_loading_and_free_ops()
    print("\nALL 5 TASK & CORE_LAB_OPS VERIFICATION SUITES PASSED!")
