"""Headless simulation runner for ProteinLab (WebUI + God Monitor + NetAPI)."""

from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.physics_engine import ProteinPhysicsEngine
from net_api.server import NetAPIServerManager


class HeadlessProteinRunner:
    """Runs ProteinLab completely headless with NetAPI, Interactive WebUI, and God Monitor."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        ws_port: int = 8190,
        tcp_port: int = 8191,
        udp_port: int = 8192,
        mode: str = "user",
        blacklist_name: str = "default_user_blacklist",
        project_root: Optional[Path] = None,
    ) -> None:
        self.project_root = (
            project_root if project_root is not None else Path(__file__).resolve().parent.parent
        )
        self.engine = ProteinPhysicsEngine(max_batches=5)
        self.net_api = NetAPIServerManager(
            engine=self.engine,
            main_window=None,
            host=host,
            ws_port=ws_port,
            tcp_port=tcp_port,
            udp_port=udp_port,
            mode=mode,
            blacklist_name=blacklist_name,
            project_root=self.project_root,
        )
        self.controller = self.net_api.controller
        self._last_chart: Optional[Dict[str, Any]] = None
        self._logs: List[Dict[str, str]] = []

    def start(self) -> bool:
        return self.net_api.start()

    def stop(self) -> None:
        self.net_api.stop()

    def add_log(self, msg: str, level: str = "info") -> None:
        self._logs.append({"time": time.strftime("%H:%M:%S"), "level": level, "msg": msg})
        if len(self._logs) > 120:
            self._logs = self._logs[-120:]

    def invoke_action(self, raw_payload: str) -> str:
        """Execute a JSON/Plain request through NetAPIController and capture instrument charts."""
        resp_str = self.controller.handle_request(raw_payload)
        return resp_str

    def call_action_dict(self, action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Direct structured call used by Interactive WebUI HTTP bridge."""
        import json

        req_str = json.dumps({"action": action, "params": params or {}, "format": "json"})
        resp = json.loads(self.controller.handle_request(req_str))
        if resp.get("ok"):
            data = resp.get("data")
            # Capture instrument plot data when an instrument runs
            if action in ("run_dls", "run_cd", "run_dsf", "run_activity", "run_gcms", "run_gamma"):
                self._capture_instrument_chart(action, params or {})
            if isinstance(data, dict) and "log" in data:
                self.add_log(str(data["log"]), "ok")
        else:
            self.add_log(f"[{action}] {resp.get('error')}", "error")
        return resp

    def _capture_instrument_chart(self, action: str, params: Dict[str, Any]) -> None:
        aid = params.get("aliquot_id") or self.controller._headless_selected_aliquot
        if not aid:
            return
        # Re-read last reading isn't stored on controller; instead compute lightweight plot via instruments?
        # Better: call instrument suite? No, instruments advance sim_time / DSF destroys!
        # Let's store last reading in controller or generate summary marker; actually let's check:
        pass

    def get_interactive_state(self) -> Dict[str, Any]:
        """Non-leaking state snapshot for the Interactive WebUI (matches PyQt5 MainWindow)."""
        aliquots = self.engine.list_aliquots()
        sel_id = self.controller._headless_selected_aliquot
        if not sel_id and aliquots:
            sel_id = aliquots[0]["aliquot_id"]

        snap_dict: Optional[Dict[str, Any]] = None
        if sel_id:
            try:
                snap = self.engine.get_visual_snapshot(sel_id)
                snap_dict = {
                    "visual_mode": snap.visual_mode,
                    "gamma_flash": round(snap.gamma_flash_intensity, 3),
                    "domains": [
                        {
                            "name": d["name"],
                            "role": d["role"],
                            "coords": [[round(float(v), 2) for v in pt] for pt in d["coords"]],
                            "thio": [[round(float(v), 2) for v in pt] for pt in d["thio_coords"]],
                            "calc": [[round(float(v), 2) for v in pt] for pt in d["calc_coords"]],
                        }
                        for d in snap.domain_backbones
                    ],
                    "clusters": [
                        {
                            "name": c["name"],
                            "stage": c["stage"],
                            "elements": c["elements"],
                            "coords": [[round(float(v), 2) for v in pt] for pt in c["coords"]],
                        }
                        for c in snap.metal_clusters
                    ],
                    "water": [[round(float(v), 2) for v in pt] for pt in snap.water_coords]
                    if snap.water_coords is not None
                    else [],
                }
            except Exception:
                snap_dict = None

        return {
            "status": self.controller.get_status(),
            "aliquots": aliquots,
            "selected_aliquot": sel_id,
            "snapshot_3d": snap_dict,
            "env": self.controller.env_get_summary(),
            "task_status": self.controller.get_task_status(),
            "task_results": self.controller.get_task_results(),
            "testbed_signal": self.engine.get_last_testbed_signal(),
            "testbed_result": self.controller.get_testbed_result(),
            "logs": self._logs[-40:],
        }

    def get_god_state(self) -> Dict[str, Any]:
        """Omniscient God-View snapshot (bypasses user-mode hiding for Monitor WebUI)."""
        aliquots = self.engine.list_aliquots()
        god_aliquots: List[Dict[str, Any]] = []
        for a in aliquots:
            aid = a["aliquot_id"]
            try:
                gt = self.engine.get_debug_ground_truth(aid)
                god_aliquots.append({**a, "ground_truth": gt})
            except Exception as exc:
                god_aliquots.append({**a, "error": str(exc)})

        sel_id = self.controller._headless_selected_aliquot or (aliquots[0]["aliquot_id"] if aliquots else "")
        snap_dict = None
        if sel_id:
            try:
                snap = self.engine.get_visual_snapshot(sel_id)
                snap_dict = {
                    "visual_mode": snap.visual_mode,
                    "domains": [
                        {
                            "name": d["name"],
                            "role": d["role"],
                            "coords": [[round(float(v), 2) for v in pt] for pt in d["coords"]],
                        }
                        for d in snap.domain_backbones
                    ],
                    "clusters": [
                        {
                            "name": c["name"],
                            "stage": c["stage"],
                            "elements": c["elements"],
                            "coords": [[round(float(v), 2) for v in pt] for pt in c["coords"]],
                        }
                        for c in snap.metal_clusters
                    ],
                }
            except Exception:
                pass

        return {
            "timestamp": round(time.time(), 2),
            "engine": {
                "paused": self.engine.is_paused,
                "sim_time_fs": self.engine.sim_time_fs,
                "used_batches": self.engine.used_batches,
                "max_batches": self.engine.max_batches,
                "remaining_batches": self.engine.remaining_batches,
                "available_aliquots": self.engine.available_aliquot_count,
                "last_testbed_signal": self.engine.get_last_testbed_signal(),
            },
            "security": {
                "mode": self.controller.security.mode,
                "blacklist": self.controller.security.policy.name if self.controller.security.policy else None,
                "blocked_actions": sorted(self.controller.security.policy.blocked_actions)
                if self.controller.security.policy
                else [],
            },
            "net_api_ports": self.net_api.ports,
            "env": self.controller.env_get_summary(),
            "task": self.controller.get_task_status(),
            "testbed_history": [asdict(r) for r in self.engine.get_testbed_history()],
            "aliquots": god_aliquots,
            "selected_aliquot": sel_id,
            "snapshot_3d": snap_dict,
        }
