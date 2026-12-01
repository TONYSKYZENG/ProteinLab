"""End-to-end verification tests for Headless startup, Interactive WebUI, & God-View Monitor."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from monitor.server import GodMonitorServer
from scenarios.scenario_hydrolysis import HYDROLYSIS_TEMPLATE_CODE
from webui.headless_runner import HeadlessProteinRunner
from webui.server import WebUIServer


def _http_get_json(url: str):
    with urllib.request.urlopen(url, timeout=5.0) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))


def _http_get_text(url: str) -> str:
    with urllib.request.urlopen(url, timeout=5.0) as resp:
        assert resp.status == 200
        return resp.read().decode("utf-8")


def _http_post_json(url: str, payload: dict):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10.0) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))


def test_headless_webui_and_god_monitor() -> None:
    print("[1/3] Testing HeadlessProteinRunner + Interactive WebUI + God-View Monitor...")
    runner = HeadlessProteinRunner(host="127.0.0.1", ws_port=0, tcp_port=0, udp_port=0, mode="user")
    assert runner.start() is True
    webui = WebUIServer(runner, host="127.0.0.1", port=0)
    assert webui.start() is True
    monitor = GodMonitorServer(runner, host="127.0.0.1", port=0)
    assert monitor.start() is True

    web_base = f"http://127.0.0.1:{webui.port}"
    mon_base = f"http://127.0.0.1:{monitor.port}"

    try:
        # 1) HTML pages load cleanly
        web_html = _http_get_text(f"{web_base}/")
        assert "ProteinLab" in web_html and "oneClickTest" in web_html
        mon_html = _http_get_text(f"{mon_base}/")
        assert "Omniscient God-View Monitor" in mon_html

        # 2) Interactive WebUI catalog & full workflow
        cat = _http_get_json(f"{web_base}/api/catalog")
        assert len(cat["scenarios"]) == 2 and len(cat["tasks"]) >= 2 and len(cat["testbeds"]) >= 3

        r_task = _http_post_json(f"{web_base}/api/call", {"action": "load_task", "params": {"task_ref": "preset::preset_task_oec_campaign.py"}})
        assert r_task["ok"] is True

        r_syn = _http_post_json(f"{web_base}/api/call", {"action": "synthesize", "params": {"code": HYDROLYSIS_TEMPLATE_CODE}})
        assert r_syn["ok"] is True
        aid = r_syn["data"]["aliquot_ids"][0]

        r_dls = _http_post_json(f"{web_base}/api/call", {"action": "run_dls", "params": {"aliquot_id": aid}})
        assert r_dls["ok"] is True and r_dls["data"]["instrument"] == "DLS"

        # User mode WebUI call to get_debug_ground_truth MUST still be blocked by user blacklist!
        r_leak = _http_post_json(f"{web_base}/api/call", {"action": "get_debug_ground_truth", "params": {"aliquot_id": aid}})
        assert r_leak["ok"] is False

        # Interactive WebUI state contains 3D snapshot & aliquots WITHOUT ground-truth leakage
        ui_state = _http_get_json(f"{web_base}/api/state")
        assert len(ui_state["aliquots"]) == 5
        assert ui_state["snapshot_3d"] is not None and len(ui_state["snapshot_3d"]["clusters"]) == 1
        assert "element_meta" in ui_state["snapshot_3d"]["clusters"][0]
        assert len(ui_state["snapshot_3d"]["domains"][0]["sequence"]) > 0
        assert "pickAtomOrBond" in web_html
        assert "godView3d" in mon_html

        # 3) God-View Monitor sees ALL hidden ground-truth variables even in user mode!
        god_state = _http_get_json(f"{mon_base}/api/god_state")
        assert len(god_state["aliquots"]) == 5
        gt0 = god_state["aliquots"][0]["ground_truth"]
        assert "gt_success" in gt0 and "delta_g_kcal" in gt0 and "oh_bond_order" in gt0

        # God-View Monitor pause/resume controls
        g_pause = _http_post_json(f"{mon_base}/api/god_control", {"action": "pause_engine"})
        assert g_pause["ok"] is True and g_pause["data"]["paused"] is True
        assert runner.engine.is_paused is True

        g_res = _http_post_json(f"{mon_base}/api/god_control", {"action": "resume_engine"})
        assert g_res["ok"] is True and g_res["data"]["paused"] is False

        # Run One-Click Test from Interactive WebUI and verify Monitor records history
        r_oct = _http_post_json(f"{web_base}/api/call", {"action": "one_click_test", "params": {"aliquot_id": aid}})
        assert r_oct["ok"] is True and r_oct["data"]["passed"] is True

        god_state2 = _http_get_json(f"{mon_base}/api/god_state")
        assert god_state2["engine"]["last_testbed_signal"] is True
        assert len(god_state2["testbed_history"]) == 1
    finally:
        monitor.stop()
        webui.stop()
        runner.stop()
    print("    OK: Headless WebUI + God-View Monitor full interaction & telemetry verified.")


def test_main_headless_cli_launch() -> None:
    print("[2/3] Testing `python main.py --headless` CLI subprocess launch...")
    proc = subprocess.Popen(
        [
            sys.executable,
            str(PROJECT_ROOT / "main.py"),
            "--headless",
            "--http-port", "18080",
            "--monitor-port", "18081",
            "--ws-port", "18190",
            "--tcp-port", "18191",
            "--udp-port", "18192",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        # Poll until HTTP ports respond
        ready = False
        for _ in range(30):
            try:
                st = _http_get_json("http://127.0.0.1:18080/api/state")
                mon = _http_get_json("http://127.0.0.1:18081/api/god_state")
                if "status" in st and "engine" in mon:
                    ready = True
                    break
            except Exception:
                time.sleep(0.2)
        assert ready, "Headless main.py subprocess did not become ready in time!"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
    print("    OK: `python main.py --headless` launched WebUI, God Monitor, & NetAPI cleanly.")


def test_monitor_mode_switch_control() -> None:
    print("[3/3] Testing God-View Monitor privileged/user mode switching...")
    runner = HeadlessProteinRunner(host="127.0.0.1", ws_port=0, tcp_port=0, udp_port=0, mode="user")
    runner.start()
    monitor = GodMonitorServer(runner, host="127.0.0.1", port=0)
    monitor.start()
    try:
        res = _http_post_json(
            f"http://127.0.0.1:{monitor.port}/api/god_control",
            {"action": "set_mode", "mode": "privileged"},
        )
        assert res["ok"] is True and runner.controller.security.mode == "privileged"
    finally:
        monitor.stop()
        runner.stop()
    print("    OK: God-View Monitor mode control verified.")


if __name__ == "__main__":
    test_headless_webui_and_god_monitor()
    test_main_headless_cli_launch()
    test_monitor_mode_switch_control()
    print("\nALL 3 WEBUI, MONITOR & HEADLESS VERIFICATION SUITES PASSED!")
