"""End-to-end verification tests for ProteinLab `net_api/` (UDP/TCP/WS, JSON/Plain, Locks, FileTools, Pause/Resume, Modes)."""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PROTEINLAB_NET_API_EPHEMERAL", "1")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.physics_engine import EnginePausedError, ProteinPhysicsEngine
from net_api.server import NetAPIServerManager
from net_api.ws_server import decode_ws_frame
from scenarios.scenario_hydrolysis import HYDROLYSIS_TEMPLATE_CODE
from task.loader import save_usr_task


def _tcp_call(port: int, payload: str) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=5.0) as s:
        s.sendall((payload + "\n").encode("utf-8"))
        buf = bytearray()
        while b"\n" not in buf:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf.extend(chunk)
        return buf.decode("utf-8").strip()


def _udp_call(port: int, payload: str) -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(5.0)
        s.sendto(payload.encode("utf-8"), ("127.0.0.1", port))
        data, _ = s.recvfrom(65535)
        return data.decode("utf-8").strip()


def _ws_send_masked_text(sock: socket.socket, text: str) -> None:
    payload = text.encode("utf-8")
    mask = os.urandom(4)
    header = bytearray([0x81])
    n = len(payload)
    if n <= 125:
        header.append(0x80 | n)
    elif n <= 65535:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    header.extend(mask)
    masked_payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked_payload)


def _ws_call(port: int, payload: str) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=5.0) as s:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            "GET / HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        s.sendall(req.encode("ascii"))
        resp_hdr = s.recv(4096).decode("ascii")
        assert "101 Switching Protocols" in resp_hdr
        _ws_send_masked_text(s, payload)
        frame = decode_ws_frame(s)
        assert frame is not None
        return frame[1].decode("utf-8")


def test_udp_beacon_tcp_ws_json_and_plain() -> None:
    print("[1/6] Testing Requirement #1 (UDP '我在这里', TCP/UDP/WS transports, JSON & Plain formats)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    mgr = NetAPIServerManager(engine=engine, ws_port=0, tcp_port=0, udp_port=0, mode="privileged")
    assert mgr.start() is True
    ports = mgr.ports
    try:
        # 1) UDP "我在这里" beacon listener
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            listener.settimeout(3.0)
            listener.bind(("127.0.0.1", ports["udp_port"]))
            mgr.udp_beacon.broadcast_beacon()
            # Read until we see the beacon (in case another packet arrives)
            seen_beacon = False
            for _ in range(3):
                raw, _ = listener.recvfrom(8192)
                msg = json.loads(raw.decode("utf-8"))
                if msg.get("message") == "我在这里" and msg.get("status") == "online":
                    assert msg["tcp_port"] == ports["tcp_port"]
                    assert msg["ws_port"] == ports["ws_port"]
                    seen_beacon = True
                    break
            assert seen_beacon, "Did not receive UDP '我在这里' beacon!"

        # 2) UDP JSON & Plain calls
        r_udp_json = json.loads(_udp_call(ports["udp_port"], json.dumps({"action": "ping"})))
        assert r_udp_json["ok"] is True and r_udp_json["data"]["service"] == "proteinlab_net_api"

        r_udp_plain = _udp_call(ports["udp_port"], "ping()")
        assert r_udp_plain.startswith("OK [ping]")

        # 3) TCP JSON & Plain calls
        r_tcp_json = json.loads(_tcp_call(ports["tcp_port"], json.dumps({"action": "list_scenarios"})))
        assert r_tcp_json["ok"] is True and len(r_tcp_json["data"]) == 2

        r_tcp_plain = _tcp_call(ports["tcp_port"], "get_status()")
        assert r_tcp_plain.startswith("OK [get_status]")

        # 4) WebSocket JSON & Plain calls
        r_ws_json = json.loads(_ws_call(ports["ws_port"], json.dumps({"action": "ping"})))
        assert r_ws_json["ok"] is True

        r_ws_plain = _ws_call(ports["ws_port"], "list_scenarios()")
        assert r_ws_plain.startswith("OK [list_scenarios]")
    finally:
        mgr.stop()
    print("    OK: UDP '我在这里' beacon + UDP/TCP/WS + JSON/Plain all verified.")


def test_multithreaded_locking_and_mutex() -> None:
    print("[2/6] Testing Requirement #2 (multi-threaded concurrent TCP/UDP calls under RLock mutex)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    mgr = NetAPIServerManager(engine=engine, ws_port=0, tcp_port=0, udp_port=0, mode="privileged")
    mgr.start()
    ports = mgr.ports
    errors = []

    def worker(idx: int) -> None:
        try:
            for j in range(5):
                fname = f"thread_{idx}.txt"
                res = json.loads(
                    _tcp_call(
                        ports["tcp_port"],
                        json.dumps({"action": "tmp_write_file", "params": {"path": fname, "content": f"line {j}\n"}}),
                    )
                )
                assert res["ok"] is True
                st = json.loads(_udp_call(ports["udp_port"], json.dumps({"action": "get_status"})))
                assert st["ok"] is True
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15.0)
        assert not errors, f"Concurrent worker errors: {errors}"
        # Clean up tmp test files
        for i in range(6):
            mgr.controller.tmp_delete_file(f"thread_{i}.txt")
    finally:
        mgr.stop()
    print("    OK: 6 concurrent TCP+UDP worker threads ran cleanly with zero race conditions.")


def test_coding_agent_rw_tmp_and_ro_docs() -> None:
    print("[3/6] Testing Requirements #3 & #4 (usr/tmp RW CRUD/replace/line-edit/insert & lib/doc/task/testbed RO)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    mgr = NetAPIServerManager(engine=engine, ws_port=0, tcp_port=0, udp_port=0, mode="privileged")
    mgr.start()
    tcp_port = mgr.ports["tcp_port"]
    try:
        def call(action: str, **params):
            raw = _tcp_call(tcp_port, json.dumps({"action": action, "params": params}))
            return json.loads(raw)

        # RW on usr/tmp/
        w = call("tmp_write_file", path="agent_scratch.py", content="alpha = 1\nbeta = 2\ngamma = 3\n")
        assert w["ok"] is True and w["data"]["total_lines"] == 3

        ins = call("tmp_insert_lines", path="agent_scratch.py", line=2, content="inserted = 99")
        assert ins["ok"] is True and ins["data"]["total_lines"] == 4

        ed = call("tmp_edit_lines", path="agent_scratch.py", start_line=3, end_line=3, new_content="beta = 200")
        assert ed["ok"] is True

        rep = call("tmp_replace_text", path="agent_scratch.py", target="gamma = 3", replacement="delta = 4")
        assert rep["ok"] is True and rep["data"]["replaced_count"] == 1

        rd = call("tmp_read_file", path="agent_scratch.py", start_line=2, end_line=4)
        assert rd["ok"] is True and "inserted = 99" in rd["data"]["raw_content"] and "delta = 4" in rd["data"]["raw_content"]

        srch = call("tmp_search", pattern="beta = 200")
        assert srch["ok"] is True and len(srch["data"]) == 1

        d = call("tmp_delete_file", path="agent_scratch.py")
        assert d["ok"] is True

        # RO on lib/, doc/, task, testbed
        ro_list = call("readonly_list", scope="all")
        assert ro_list["ok"] is True
        assert any("hemoglobin.py" in p for p in ro_list["data"]["lib"])
        assert any("01_biochemistry_fundamentals.md" in p for p in ro_list["data"]["doc"])
        assert not any("zh_cn" in p.lower() for p in ro_list["data"]["doc"])

        ro_read = call("readonly_read", scope="doc", path="01_biochemistry_fundamentals.md", start_line=1, end_line=12)
        assert ro_read["ok"] is True and ro_read["data"]["read_only"] is True
        assert ro_read["data"]["start_line"] == 1 and ro_read["data"]["end_line"] == 12
        assert "Biochemistry & Metalloprotein Fundamentals" in ro_read["data"]["raw_content"]

        # Chinese docs in doc/zh_cn/ must be completely invisible to network APIs
        ro_zh_read = call("readonly_read", scope="doc", path="zh_cn/01_biochemistry_fundamentals.md")
        assert ro_zh_read["ok"] is False

        ro_zh_srch = call("readonly_search", pattern="生物化学", scope="doc")
        assert ro_zh_srch["ok"] is True and len(ro_zh_srch["data"]) == 0

        ro_en_srch = call("readonly_search", pattern="Metalloprotein", scope="doc")
        assert ro_en_srch["ok"] is True and len(ro_en_srch["data"]) >= 1

        ro_srch = call("readonly_search", pattern="Mn4CaO5", scope="lib")
        assert ro_srch["ok"] is True and len(ro_srch["data"]) >= 1
    finally:
        mgr.stop()
    print("    OK: usr/tmp/ full coding-agent CRUD/line-ops & lib/doc/task/testbed read-only tools verified.")


def test_engine_pause_resume_and_gui_parity() -> None:
    print("[4/6] Testing Requirements #5 & #6 (GUI full-feature parity & engine pause/resume)...")
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import ProteinLabMainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    win = ProteinLabMainWindow()
    win.show()
    app.processEvents()

    # Wait briefly for embedded NetAPI server inside MainWindow
    mgr = win.net_api_server
    assert mgr is not None and mgr.is_running
    tcp_port = mgr.ports["tcp_port"]

    def call(action: str, **params):
        box = {}
        done = threading.Event()

        def _worker():
            try:
                raw = _tcp_call(tcp_port, json.dumps({"action": action, "params": params}))
                box["res"] = json.loads(raw)
            except Exception as exc:
                box["err"] = exc
            finally:
                done.set()

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        while not done.is_set():
            app.processEvents()
            time.sleep(0.01)
        if "err" in box:
            raise box["err"]
        return box["res"]

    # Switch to privileged temporarily via controller to test pause/resume, then test full GUI workflow
    mgr.controller.set_mode("privileged")

    p_res = call("pause_engine")
    assert p_res["ok"] is True and p_res["data"]["paused"] is True

    # While paused, synthesize MUST fail with EnginePausedError
    syn_paused = call("synthesize", code=HYDROLYSIS_TEMPLATE_CODE)
    assert syn_paused["ok"] is False and "EnginePausedError" in syn_paused["error"]

    # Resume engine
    r_res = call("resume_engine")
    assert r_res["ok"] is True and r_res["data"]["paused"] is False

    # Now drive full GUI workflow over TCP: load task -> synthesize -> env ops -> instruments -> one_click_test
    lt = call("load_task", task_ref="preset::preset_task_oec_campaign.py")
    assert lt["ok"] is True and lt["data"]["active"] is True

    syn = call("synthesize", code=HYDROLYSIS_TEMPLATE_CODE)
    assert syn["ok"] is True and len(syn["data"]["aliquot_ids"]) == 5
    aid = syn["data"]["aliquot_ids"][0]

    dls = call("run_dls", aliquot_id=aid)
    assert dls["ok"] is True and dls["data"]["instrument"] == "DLS"

    env = call("env_set_temperature", temp_c=32.0)
    assert env["ok"] is True and env["data"]["temp_c"] == 32.0

    oct_res = call("one_click_test", aliquot_id=aid)
    assert oct_res["ok"] is True and oct_res["data"]["passed"] is True

    sig = call("get_testbed_signal")
    assert sig["ok"] is True and sig["data"]["signal"] is True

    win.close()
    print("    OK: Pause/resume blocks & unblocks engine; TCP API drives full GUI MainWindow end-to-end.")


def test_privileged_vs_user_mode_and_task_blacklist() -> None:
    print("[5/6] Testing Requirement #7 (Privileged vs User mode, usr/net_api/black_list, & Task-specified blacklist)...")
    engine = ProteinPhysicsEngine(max_batches=5)
    mgr = NetAPIServerManager(engine=engine, ws_port=0, tcp_port=0, udp_port=0, mode="user")
    mgr.start()
    tcp_port = mgr.ports["tcp_port"]

    # Create a custom blacklist in usr/net_api/black_list/
    usr_bl_dir = PROJECT_ROOT / "usr" / "net_api" / "black_list"
    usr_bl_dir.mkdir(parents=True, exist_ok=True)
    usr_bl_file = usr_bl_dir / "custom_task_bl.py"
    usr_bl_file.write_text(
        'BLACKLIST_META = {"name": "custom_task_bl", "description": "Task custom blacklist"}\n'
        'BLOCKED_ACTIONS = {"get_debug_ground_truth", "set_mode", "run_dsf"}\n'
        'BLOCKED_PATHS = ["core/"]\n'
        'BLOCKED_PATTERNS = ["gt_success"]\n',
        encoding="utf-8",
    )

    task_code = '''
TASK_META = {
    "name": "自定义黑名单任务",
    "description": "指定 usr/net_api/black_list/custom_task_bl",
    "net_api_mode": "user",
    "net_api_blacklist": "custom_task_bl",
}
MATERIAL_CONSTRAINTS = {"max_batches": 4}
CYCLES = [{"name": "周期1", "testbed": "preset::preset_hydrolysis_stress.py"}]
'''
    task_file = save_usr_task("usr_bl_task_verify.py", task_code)

    try:
        def call(action: str, **params):
            return json.loads(_tcp_call(tcp_port, json.dumps({"action": action, "params": params})))

        # 1) Default user mode blocks get_debug_ground_truth & set_mode
        assert call("get_debug_ground_truth")["ok"] is False
        assert call("set_mode", mode="privileged")["ok"] is False

        # 2) Load task specifying custom usr/net_api/black_list/custom_task_bl
        lt = call("load_task", task_ref="usr_bl_task_verify.py")
        assert lt["ok"] is True
        assert call("get_mode")["data"]["blacklist"] == "custom_task_bl"

        syn = call("synthesize", code=HYDROLYSIS_TEMPLATE_CODE)
        assert syn["ok"] is True
        aid = syn["data"]["aliquot_ids"][0]

        # Custom blacklist blocks run_dsf in user mode!
        dsf_blocked = call("run_dsf", aliquot_id=aid)
        assert dsf_blocked["ok"] is False and "NetAPIPermissionError" in dsf_blocked["error"]

        # 3) Switch to privileged mode -> NO checks at all! run_dsf & get_debug_ground_truth succeed!
        mgr.controller.set_mode("privileged")
        gt = call("get_debug_ground_truth", aliquot_id=aid)
        assert gt["ok"] is True and "gt_success" in gt["data"]
        dsf_ok = call("run_dsf", aliquot_id=aid)
        assert dsf_ok["ok"] is True
    finally:
        mgr.stop()
        usr_bl_file.unlink(missing_ok=True)
        task_file.unlink(missing_ok=True)
    print("    OK: User mode enforces Task-selected usr/net_api/black_list; Privileged mode skips all checks.")


def test_engine_direct_pause_condition() -> None:
    print("[6/6] Testing direct engine pause/resume condition synchronization...")
    eng = ProteinPhysicsEngine(max_batches=3)
    eng.pause()
    assert eng.is_paused is True
    try:
        eng.advance_time(100.0)
        raise AssertionError("Paused engine should reject advance_time!")
    except EnginePausedError:
        pass
    assert eng.wait_if_paused(timeout=0.05) is False
    eng.resume()
    assert eng.is_paused is False
    assert eng.wait_if_paused(timeout=0.1) is True
    print("    OK: Engine pause/resume condition & EnginePausedError verified.")


if __name__ == "__main__":
    test_udp_beacon_tcp_ws_json_and_plain()
    test_multithreaded_locking_and_mutex()
    test_coding_agent_rw_tmp_and_ro_docs()
    test_engine_pause_resume_and_gui_parity()
    test_privileged_vs_user_mode_and_task_blacklist()
    test_engine_direct_pause_condition()
    print("\nALL 6 NET_API VERIFICATION SUITES PASSED!")
