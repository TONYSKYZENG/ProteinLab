"""End-to-end tests for bilingual `localization/` (`zh_CN` / `en_US`) & cross-UI sync."""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PROTEINLAB_DISABLE_NET_API", "1")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from localization import i18n
from localization.en_US import STRINGS as EN_STRINGS
from localization.zh_CN import STRINGS as ZH_STRINGS
from monitor.server import GodMonitorServer
from webui.headless_runner import HeadlessProteinRunner
from webui.server import WebUIServer


def _http_get_json(url: str):
    with urllib.request.urlopen(url, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_post_json(url: str, payload: dict):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_bilingual_dictionary_parity() -> None:
    print("[1/3] Testing zh_CN & en_US localization dictionary key parity...")
    zh_keys = set(ZH_STRINGS.keys())
    en_keys = set(EN_STRINGS.keys())
    assert zh_keys == en_keys, f"Key mismatch: missing_en={zh_keys - en_keys}, missing_zh={en_keys - zh_keys}"
    i18n.set_language("zh_CN")
    assert "合成" in i18n.t("synth_btn")
    i18n.set_language("en_US")
    assert "Synthesize" in i18n.t("synth_btn")
    i18n.set_language("zh_CN")
    print(f"    OK: {len(zh_keys)} bilingual keys matched 100% between zh_CN and en_US.")


def test_pyqt5_main_and_visual_editors_sync() -> None:
    print("[2/3] Testing PyQt5 MainWindow + Testbed/Task Visual Editors live language sync...")
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import ProteinLabMainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    i18n.set_language("zh_CN")
    win = ProteinLabMainWindow()
    win.show()
    app.processEvents()

    # Open both visual editors
    win.btn_open_tb_editor.click()
    win.btn_open_task_editor.click()
    app.processEvents()

    # Switch to English via MainWindow language combo
    idx_en = win.lang_combo.findData("en_US")
    assert idx_en >= 0
    win.lang_combo.setCurrentIndex(idx_en)
    app.processEvents()

    assert "Workbench" in win.windowTitle()
    assert "Parse & Synthesize" in win.code_panel.btn_synthesize.text()
    assert "Toggle Atom Labels" in win.viewport_panel.btn_toggle_labels.text()
    assert "Run DLS" in win.instrument_panel.btn_dls.text()
    assert "Visual Drag-and-Drop Testbed Editor" in win._testbed_editor_dlg.windowTitle()
    assert "Visual Drag-and-Drop Task Editor" in win._task_editor_dlg.windowTitle()

    # Switch back to Chinese via global i18n (simulating NetAPI/WebUI trigger)
    i18n.set_language("zh_CN")
    app.processEvents()
    assert "工作台" in win.windowTitle()
    assert "解析并投料合成" in win.code_panel.btn_synthesize.text()
    assert "Testbed 可视化拖框编辑器" in win._testbed_editor_dlg.windowTitle()
    assert "Task 任务可视化拖框编辑器" in win._task_editor_dlg.windowTitle()

    win._testbed_editor_dlg.close()
    win._task_editor_dlg.close()
    win.close()
    print("    OK: PyQt5 MainWindow, 3 panels, & both Visual Editors synchronized cleanly.")


def test_webui_monitor_and_netapi_i18n_sync() -> None:
    print("[3/3] Testing WebUI + GodMonitor + NetAPI cross-UI language synchronization...")
    i18n.set_language("zh_CN")
    runner = HeadlessProteinRunner(host="127.0.0.1", ws_port=0, tcp_port=0, udp_port=0, mode="privileged")
    runner.start()
    webui = WebUIServer(runner, host="127.0.0.1", port=0)
    webui.start()
    monitor = GodMonitorServer(runner, host="127.0.0.1", port=0)
    monitor.start()

    try:
        # 1) Switch language via WebUI POST /api/language -> Monitor & NetAPI immediately reflect en_US
        r1 = _http_post_json(f"http://127.0.0.1:{webui.port}/api/language", {"lang": "en_US"})
        assert r1["ok"] is True and r1["lang"] == "en_US"

        mon_i18n = _http_get_json(f"http://127.0.0.1:{monitor.port}/api/i18n")
        mon_state = _http_get_json(f"http://127.0.0.1:{monitor.port}/api/god_state")
        assert mon_i18n["lang"] == "en_US" and mon_state["lang"] == "en_US"
        assert "Omniscient God-View Monitor" in mon_i18n["strings"]["monitor_title"]

        # 2) Switch back via Monitor POST /api/language -> WebUI & NetAPI reflect zh_CN
        r2 = _http_post_json(f"http://127.0.0.1:{monitor.port}/api/language", {"lang": "zh_CN"})
        assert r2["ok"] is True and r2["lang"] == "zh_CN"

        web_state = _http_get_json(f"http://127.0.0.1:{webui.port}/api/state")
        assert web_state["lang"] == "zh_CN"
        assert runner.controller.get_language()["lang"] == "zh_CN"

        # 3) Switch via NetAPI controller -> WebUI & Monitor reflect en_US
        runner.controller.set_language("en_US")
        assert _http_get_json(f"http://127.0.0.1:{webui.port}/api/state")["lang"] == "en_US"
        assert _http_get_json(f"http://127.0.0.1:{monitor.port}/api/god_state")["lang"] == "en_US"
    finally:
        i18n.set_language("zh_CN")
        monitor.stop()
        webui.stop()
        runner.stop()
    print("    OK: WebUI, GodMonitor, & NetAPI stay 100% synchronized on language changes.")


if __name__ == "__main__":
    test_bilingual_dictionary_parity()
    test_pyqt5_main_and_visual_editors_sync()
    test_webui_monitor_and_netapi_i18n_sync()
    print("\nALL 3 LOCALIZATION VERIFICATION SUITES PASSED!")
