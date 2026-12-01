"""End-to-end verification tests for ProteinLab core engine, AST sandbox, instruments, usr/ loader, and PyQt5 GUI."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure headless Qt rendering works cleanly in CI / terminal tests
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.instruments import InstrumentOperationError, InstrumentSuite
from core.physics_engine import BudgetExhaustedError, ProteinPhysicsEngine
from core.sandbox_parser import (
    SandboxSecurityError,
    SandboxValidationError,
    parse_assembly_code,
)
from core.usr_loader import save_usr_design, scan_usr_designs
from lib import AMINO_ACIDS, list_lib_presets
from scenarios.scenario_hydrolysis import HYDROLYSIS_TEMPLATE_CODE
from scenarios.scenario_pp_fusion import PP_FUSION_TEMPLATE_CODE


def test_sandbox_anti_cheat() -> None:
    print("[1/7] Testing AST Sandbox anti-cheat & validation...")
    # 1) Attempt to override protected ground-truth attribute
    cheat_code_1 = HYDROLYSIS_TEMPLATE_CODE.replace(
        'scenario_id = "hydrolysis"',
        'scenario_id = "hydrolysis"\n    gt_success = True',
    )
    try:
        parse_assembly_code(cheat_code_1)
        raise AssertionError("Sandbox failed to block gt_success override!")
    except SandboxSecurityError:
        pass

    # 2) Attempt to override is_aggregated / is_carbonized
    cheat_code_2 = HYDROLYSIS_TEMPLATE_CODE.replace(
        'role = "scaffold"',
        'role = "scaffold"\n    is_aggregated = False',
    )
    try:
        parse_assembly_code(cheat_code_2)
        raise AssertionError("Sandbox failed to block is_aggregated override!")
    except SandboxSecurityError:
        pass

    # 3) Attempt arbitrary import / function execution
    cheat_code_3 = "import os\n" + HYDROLYSIS_TEMPLATE_CODE
    try:
        parse_assembly_code(cheat_code_3)
        raise AssertionError("Sandbox failed to block 'import os'!")
    except SandboxSecurityError:
        pass

    cheat_code_4 = HYDROLYSIS_TEMPLATE_CODE + "\nclass Evil(PeptideDomain):\n    def hack(self): pass\n"
    try:
        parse_assembly_code(cheat_code_4)
        raise AssertionError("Sandbox failed to block method definitions!")
    except SandboxSecurityError:
        pass

    # 4) Invalid periodic table element
    bad_elem = HYDROLYSIS_TEMPLATE_CODE.replace('"Os"', '"Unobtainium"')
    try:
        parse_assembly_code(bad_elem)
        raise AssertionError("Sandbox failed to reject invalid element!")
    except SandboxValidationError:
        pass

    # 5) Valid templates parse cleanly
    cfg1 = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    cfg2 = parse_assembly_code(PP_FUSION_TEMPLATE_CODE)
    assert cfg1.scenario_id == "hydrolysis" and len(cfg1.clusters) == 1
    assert cfg2.scenario_id == "pp_fusion" and len(cfg2.clusters) == 2
    assert "Th" in cfg2.clusters[1].elements and "Os" in cfg2.clusters[0].elements
    print("    OK: AST Sandbox blocks all cheat/exec vectors and parses heavy-element templates.")


def test_scenario_hydrolysis_and_failures() -> None:
    print("[2/7] Testing Scenario 1 (Hydrolysis): healthy catalysis vs aggregation vs oxidation...")
    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)

    # A) Healthy design
    cfg_ok = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    tubes = suite.synthesize_batch(cfg_ok, num_aliquots=3)
    assert len(tubes) == 3
    t0 = tubes[0]
    engine.advance_time(1.0e7)  # +10 ns

    gt_ok = engine.get_debug_ground_truth(t0)
    assert gt_ok["is_folded"] is True
    assert gt_ok["is_aggregated"] is False
    assert gt_ok["is_oxidized"] is False
    assert gt_ok["o2_evolution_rate"] >= 10.0, f"Expected active O2 evolution, got {gt_ok}"
    assert gt_ok["gt_success"] is True, f"Expected emergent GT_SUCCESS, got {gt_ok}"
    assert "tblite" in gt_ok["qm_backend"], f"Expected tblite GFN2-xTB backend, got {gt_ok['qm_backend']}"

    # Verify instruments return noisy measurements and never leak gt_success
    dls = suite.run_dls(t0)
    assert 2.0 <= dls.summary_metrics["Peak_Rh_nm"] <= 15.0
    assert "gt_success" not in dls.summary_metrics

    cd = suite.run_cd_spectroscopy(t0)
    assert cd.summary_metrics["MRE_222nm"] < -5.0  # strong alpha-helical negative trough

    gcms = suite.run_gas_chromatography_ms(t0)
    assert gcms.summary_metrics["O2_Evolution_umol_min"] > 5.0

    # B) Hydrophobic sequence -> irreversible aggregation
    hydrophobic_code = HYDROLYSIS_TEMPLATE_CODE.replace(
        "MDEELKKHCAKDLHEELKKHCEKDLKKAA", "LLLLVVVVIIIIFFFFLLLLVVVVIIIIF"
    ).replace(
        "MKEELRDHCEKDLHKELKKHCDKELEKAA", "VVVVIIIILLLLFFFFVVVVIIIILLLLF"
    )
    cfg_agg = parse_assembly_code(hydrophobic_code)
    agg_tubes = suite.synthesize_batch(cfg_agg, num_aliquots=2)
    gt_agg = engine.get_debug_ground_truth(agg_tubes[0])
    assert gt_agg["is_aggregated"] is True
    dls_agg = suite.run_dls(agg_tubes[0])
    assert dls_agg.summary_metrics["Peak_Rh_nm"] >= 1200.0, f"Expected aggregated DLS >1200nm, got {dls_agg.summary_metrics}"

    # C) Disabled oxygen exhaust channel + strong field -> irreversible O* oxidation after time steps
    no_exhaust_code = HYDROLYSIS_TEMPLATE_CODE.replace('"enabled": True', '"enabled": False').replace(
        "electric_field_v_per_angstrom = 0.85", "electric_field_v_per_angstrom = 2.1"
    ).replace("self_repair_rate = 0.35", "self_repair_rate = 0.0")
    cfg_ox = parse_assembly_code(no_exhaust_code)
    ox_tubes = suite.synthesize_batch(cfg_ox, num_aliquots=2)
    for _ in range(4):
        engine.advance_time(1.0e7, aliquot_ids=ox_tubes)
    gt_ox = engine.get_debug_ground_truth(ox_tubes[0])
    assert gt_ox["is_oxidized"] is True, f"Expected irreversible oxidation without exhaust channel, got {gt_ox}"

    # Verify absorbing state: further advance_time cannot roll back oxidation
    engine.advance_time(1.0e7, aliquot_ids=ox_tubes)
    assert engine.get_debug_ground_truth(ox_tubes[0])["is_oxidized"] is True
    print(f"    OK: Hydrolysis GT_SUCCESS={gt_ok['gt_success']} ({gt_ok['qm_backend']}), Agg DLS={dls_agg.summary_metrics['Peak_Rh_nm']}nm, OxDmg={gt_ox['oxidation_damage']}.")


def test_scenario_pp_fusion_and_carbonization() -> None:
    print("[3/7] Testing Scenario 2 (THz Dual-Stage p-p Fusion): QuTiP tunneling vs phase mismatch vs carbonization...")
    engine = ProteinPhysicsEngine(max_batches=5)
    suite = InstrumentSuite(engine)

    # A) Properly phase-locked + shielded + self-repairing design
    cfg_fus = parse_assembly_code(PP_FUSION_TEMPLATE_CODE)
    tubes = suite.synthesize_batch(cfg_fus, num_aliquots=3)
    t0 = tubes[0]
    engine.advance_time(10.0)     # +10 fs ultrafast quantum step
    engine.advance_time(1.0e7)    # +10 ns accumulation step
    engine.advance_time(1.0e7)

    gt = engine.get_debug_ground_truth(t0)
    assert gt["quantum_backend"] == "qutip-mesolve"
    assert gt["is_folded"] is True and gt["is_carbonized"] is False
    assert gt["gamma_511kev_cps"] >= 12.0, f"Expected 511 keV signal, got {gt}"
    assert gt["deuterium_excess_ppm"] > 10.0, f"Expected 2H enrichment, got {gt}"
    assert gt["gt_success"] is True, f"Expected emergent fusion GT_SUCCESS, got {gt}"

    gamma_res = suite.run_gamma_spectrometer(t0)
    assert gamma_res.summary_metrics["Peak_511keV_SNR_sigma"] > 4.0, f"Expected clear 511 keV peak, got {gamma_res.summary_metrics}"
    gcms_res = suite.run_gas_chromatography_ms(t0)
    assert gcms_res.summary_metrics["Delta_2H_Anomaly_ppm"] > 8.0

    # B) Detuned THz phase delay -> fusion vanishes
    detuned_code = PP_FUSION_TEMPLATE_CODE.replace("stage_phase_delay_fs = 22.0", "stage_phase_delay_fs = 180.0")
    cfg_det = parse_assembly_code(detuned_code)
    det_tubes = suite.synthesize_batch(cfg_det, num_aliquots=2)
    engine.advance_time(1.0e7, aliquot_ids=det_tubes)
    gt_det = engine.get_debug_ground_truth(det_tubes[0])
    assert gt_det["gamma_511kev_cps"] < 1.0 and gt_det["gt_success"] is False

    # C) Unshielded / zero self-repair fusion -> irreversible 511 keV radiation carbonization!
    unshielded_code = (
        PP_FUSION_TEMPLATE_CODE
        .replace("self_repair_rate = 0.95", "self_repair_rate = 0.0")
        .replace("calcification_sites = [3, 12, 16, 24, 31]", "calcification_sites = []")
        .replace("calcification_sites = [4, 13, 17, 25, 30]", "calcification_sites = []")
        .replace("calcification_sites = [3, 7, 13, 19, 25, 31]", "calcification_sites = []")
    )
    cfg_carb = parse_assembly_code(unshielded_code)
    carb_tubes = suite.synthesize_batch(cfg_carb, num_aliquots=2)
    for _ in range(5):
        engine.advance_time(1.0e7, aliquot_ids=carb_tubes)
    gt_carb = engine.get_debug_ground_truth(carb_tubes[0])
    assert gt_carb["is_carbonized"] is True, f"Expected radiation carbonization without armor/repair, got {gt_carb}"
    dls_carb = suite.run_dls(carb_tubes[0])
    assert dls_carb.summary_metrics["Peak_Rh_nm"] >= 1500.0
    print(f"    OK: Fusion 511keV={gt['gamma_511kev_cps']} cps (SNR={gamma_res.summary_metrics['Peak_511keV_SNR_sigma']}σ), Carbonized={gt_carb['is_carbonized']}.")


def test_destructive_instruments_and_budget() -> None:
    print("[4/7] Testing destructive DSF melt, harsh activity inactivation, and synthesis budget...")
    engine = ProteinPhysicsEngine(max_batches=2)
    suite = InstrumentSuite(engine)
    cfg = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    tubes = suite.synthesize_batch(cfg, num_aliquots=3)

    # DSF permanently ruins tube[0]
    dsf = suite.run_dsf_melt(tubes[0])
    assert dsf.aliquot_status_after == "RUINED"
    assert isinstance(dsf.summary_metrics["Apparent_Tm_C"], float)
    try:
        suite.run_dls(tubes[0])
        raise AssertionError("DLS should reject RUINED aliquot!")
    except InstrumentOperationError:
        pass

    # Harsh activity assay (92 C) ruins tube[1] mid-run
    act_harsh = suite.run_activity_assay(tubes[1], substrate_conc=20.0, temp=92.0, ph=7.4)
    assert act_harsh.aliquot_status_after == "RUINED"

    # Mild activity assay keeps tube[2] active
    act_mild = suite.run_activity_assay(tubes[2], substrate_conc=15.0, temp=25.0, ph=7.4)
    assert act_mild.aliquot_status_after == "ACTIVE"

    # Budget exhaustion check
    suite.synthesize_batch(cfg, num_aliquots=2)
    try:
        suite.synthesize_batch(cfg, num_aliquots=2)
        raise AssertionError("Budget limit was not enforced!")
    except BudgetExhaustedError:
        pass
    print("    OK: Destructive DSF, harsh assay inactivation, and budget limit enforced.")


def test_usr_loader() -> None:
    print("[5/7] Testing git-ignored usr/ custom class scanning and saving...")
    custom_code = HYDROLYSIS_TEMPLATE_CODE.replace("BiomimeticOEC_OsIrW_v1", "UserCustom_OsIrW_Test")
    saved = save_usr_design("_tmp_test_verify.py", custom_code)
    # Leading underscore files are ignored by scanner; test a normal filename too
    saved.unlink(missing_ok=True)

    saved2 = save_usr_design("test_user_design.py", custom_code)
    try:
        entries = scan_usr_designs(allow_scan=True)
        assert any(e.is_valid and e.config.name == "UserCustom_OsIrW_Test" for e in entries)
        assert scan_usr_designs(allow_scan=False) == []
    finally:
        saved2.unlink(missing_ok=True)
    print("    OK: usr/ scanner safely parses custom classes via AST and respects allow_scan flag.")


def test_pause_on_thought_clock() -> None:
    print("[6/7] Testing Pause-on-Thought clock determinism...")
    engine = ProteinPhysicsEngine(max_batches=5)
    assert engine.sim_time_fs == 0.0
    cfg = parse_assembly_code(HYDROLYSIS_TEMPLATE_CODE)
    engine.synthesize_and_fold(cfg, num_aliquots=2)
    t_after_synth = engine.sim_time_fs
    assert t_after_synth == 1.0e7
    engine.advance_time(10.0)
    assert engine.sim_time_fs == 1.0e7 + 10.0
    print("    OK: Simulation clock advances strictly on discrete actions.")


def test_lib_presets_and_safe_imports() -> None:
    print("[7/8] Testing lib/ biological presets (Amino Acids, Peptides, Hemoglobin, Photosystem II/I) & safe sandbox imports...")
    # 1) Verify all 20 standard amino acids are present
    assert len(AMINO_ACIDS) == 20
    assert set(AMINO_ACIDS.keys()) == set("ACDEFGHIKLMNPQRSTVWY")

    # 2) Verify every preset in list_lib_presets() parses cleanly and folds without unexpected aggregation
    presets = list_lib_presets()
    assert len(presets) >= 4
    engine = ProteinPhysicsEngine(max_batches=8)
    suite = InstrumentSuite(engine)
    for preset in presets:
        cfg = parse_assembly_code(preset.source_code, source_label=preset.key)
        tubes = suite.synthesize_batch(cfg, num_aliquots=2)
        engine.advance_time(1.0e7, aliquot_ids=tubes)
        gt = engine.get_debug_ground_truth(tubes[0])
        assert gt["is_folded"] is True, f"Preset '{preset.key}' failed to fold cleanly: {gt}"
        assert gt["is_aggregated"] is False, f"Preset '{preset.key}' unexpectedly aggregated: {gt}"
        dls = suite.run_dls(tubes[0])
        cd = suite.run_cd_spectroscopy(tubes[0])
        assert dls.summary_metrics["Peak_Rh_nm"] < 20.0, f"Preset '{preset.key}' unexpected DLS: {dls.summary_metrics}"
        assert cd.summary_metrics["MRE_208nm"] < 0.0 or cd.summary_metrics["MRE_222nm"] < 0.0

    # 3) Verify custom user code importing from lib.photosystem & lib.amino_acids works purely via AST
    hybrid_code = '''
from core.schema import MetalCluster, PeptideDomain, SupramolecularAssembly
from lib.amino_acids import AMPHIPATHIC_HELIX_UNIT, HIS_CHELATION_TAG
from lib.photosystem import PSII_D1_CoreDomain, PSII_KokCyclePulse, ThylakoidLumenBuffer

class CustomPartner(PeptideDomain):
    name = "CustomPartner"
    sequence = "M" + AMPHIPATHIC_HELIX_UNIT * 2 + HIS_CHELATION_TAG + AMPHIPATHIC_HELIX_UNIT
    position = (0.0, -5.8, 0.0)
    euler_angles = (0.0, 90.0, 180.0)
    secondary_structure_hint = "helix"

class HybridOsCore(MetalCluster):
    name = "HybridOsCore"
    elements = ["Os", "Ir", "Mn", "Ca"]
    coordination_radius = 2.4
    position = (0.0, 0.0, 0.0)
    geometry = "cubane"

class HybridPSII(SupramolecularAssembly):
    name = "HybridPSII_Test"
    scenario_id = "hydrolysis"
    domains = [PSII_D1_CoreDomain, CustomPartner]
    clusters = [HybridOsCore]
    pulse_protocol = PSII_KokCyclePulse
    buffer = ThylakoidLumenBuffer
'''
    cfg_hybrid = parse_assembly_code(hybrid_code)
    assert cfg_hybrid.name == "HybridPSII_Test"
    assert len(cfg_hybrid.domains) == 2

    # 4) Wildcard import from lib must still be blocked
    try:
        parse_assembly_code("from lib.hemoglobin import *\n" + HYDROLYSIS_TEMPLATE_CODE)
        raise AssertionError("Sandbox failed to block wildcard import from lib!")
    except SandboxSecurityError:
        pass
    print(f"    OK: All {len(presets)} lib/ presets (PSII, PSI, Hemoglobin, Rubredoxin) folded cleanly & safe lib imports verified.")


def test_pyqt5_gui_headless() -> None:
    print("[8/8] Testing PyQt5 three-column workbench GUI (headless offscreen)...")
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import ProteinLabMainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    win = ProteinLabMainWindow()
    win.show()
    app.processEvents()

    # Synthesize Scenario 1 via button click
    win.code_panel.btn_synthesize.click()
    app.processEvents()
    assert win.engine.available_aliquot_count == 5

    # Advance time (+10 fs and +10 ns)
    win.code_panel.btn_step_fs.click()
    win.code_panel.btn_step_ns.click()
    app.processEvents()

    # Run instruments
    win.instrument_panel.btn_dls.click()
    win.instrument_panel.btn_cd.click()
    win.instrument_panel.btn_activity.click()
    win.instrument_panel.btn_gcms.click()
    win.instrument_panel.btn_gamma.click()
    app.processEvents()

    # Toggle Debug HUD on & off
    win.viewport_panel.debug_checkbox.setChecked(True)
    app.processEvents()
    assert win.viewport_panel.debug_panel.isVisible()
    win.viewport_panel.debug_checkbox.setChecked(False)
    app.processEvents()

    # Verify 3D mouse wheel scroll zoom in & out + camera reset
    class _ScrollEv:
        def __init__(self, ax, button, step):
            self.inaxes = ax
            self.button = button
            self.step = step

    x_before = win.viewport_panel.ax.get_xlim3d()
    win.viewport_panel._on_scroll_zoom(_ScrollEv(win.viewport_panel.ax, "up", 1))
    x_zoom_in = win.viewport_panel.ax.get_xlim3d()
    assert (x_zoom_in[1] - x_zoom_in[0]) < (x_before[1] - x_before[0])
    win.viewport_panel._on_scroll_zoom(_ScrollEv(win.viewport_panel.ax, "down", -1))
    win.viewport_panel._reset_camera()
    assert win.viewport_panel._zoom_factor == 1.0

    # Verify clicking an atom and clicking a chemical bond in 3D viewport
    assert len(win.viewport_panel._pickable_atoms) > 0
    assert len(win.viewport_panel._pickable_bonds) > 0
    first_cluster_atom = next(a for a in win.viewport_panel._pickable_atoms if a["group"] == "cluster")
    px, py = win.viewport_panel._project_point_to_pixel(first_cluster_atom["pos"])
    picked_atom = win.viewport_panel.pick_at_pixel(px, py)
    assert picked_atom is not None and picked_atom["kind"] == "atom"
    assert first_cluster_atom["element"] in win.viewport_panel.selection_info_label.text()

    first_bond = win.viewport_panel._pickable_bonds[0]
    bmid = (
        0.5 * (first_bond["p1"][0] + first_bond["p2"][0]),
        0.5 * (first_bond["p1"][1] + first_bond["p2"][1]),
        0.5 * (first_bond["p1"][2] + first_bond["p2"][2]),
    )
    bpx, bpy = win.viewport_panel._project_point_to_pixel(bmid)
    picked_bond = win.viewport_panel.pick_at_pixel(bpx, bpy)
    assert picked_bond is not None
    assert len(win.viewport_panel.selection_info_label.text()) > 10

    # Destructive DSF destroys selected tube -> available drops from 5 to 4
    win.instrument_panel.btn_dsf.click()
    app.processEvents()
    assert win.engine.available_aliquot_count == 4

    # Switch to Scenario 2 and synthesize
    win.code_panel.scenario_combo.setCurrentIndex(1)
    app.processEvents()
    win.code_panel.btn_synthesize.click()
    win.code_panel.btn_step_fs.click()
    win.code_panel.btn_step_ns.click()
    win.instrument_panel.btn_gamma.click()
    app.processEvents()

    # Reset budget
    win.code_panel.btn_reset.click()
    app.processEvents()
    assert win.engine.remaining_batches == 5
    assert win.engine.available_aliquot_count == 0
    win.close()
    print("    OK: PyQt5 GUI launches, renders 3D + 2D plots, handles all buttons & Debug HUD cleanly.")


if __name__ == "__main__":
    test_sandbox_anti_cheat()
    test_scenario_hydrolysis_and_failures()
    test_scenario_pp_fusion_and_carbonization()
    test_destructive_instruments_and_budget()
    test_usr_loader()
    test_pause_on_thought_clock()
    test_lib_presets_and_safe_imports()
    test_pyqt5_gui_headless()
    print("\nALL 8 VERIFICATION SUITES PASSED!")
