"""Thread-safe Network API Controller for ProteinLab (JSON + Plain, GUI + Headless).

Covers:
1. Full GUI main-window parity (code editing, synthesis, time step, reset,
   instruments, free-interaction core lab ops, Task loading, Testbed one-click test).
2. Background physics engine pause & resume (`pause_engine`, `resume_engine`).
3. Coding-agent read/write tools on `usr/tmp/` and read-only tools on `lib/`,
   `doc/`, current `task`, and `testbed`.
4. Privileged mode (unrestricted) vs User mode (Python blacklist from
   `net_api/black_list/` or `usr/net_api/black_list/`, selectable by Task).
"""

from __future__ import annotations

import inspect
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.instruments import InstrumentSuite
from core.lab_ops import LabOperations, ReactionChamber
from core.physics_engine import ProteinPhysicsEngine
from core.sandbox_parser import parse_assembly_code
from core.usr_loader import save_usr_design, scan_usr_designs
from lib import list_lib_presets
from localization import SUPPORTED_LANGUAGES, i18n
from net_api.file_tools import FileToolsManager
from net_api.protocol import format_response, is_valid_plain_call, parse_request
from net_api.security import SecurityManager
from scenarios import SCENARIOS
from task.loader import TaskEntry, load_task_file, scan_tasks
from task.runtime import TaskSession
from testbed.loader import TestbedEntry, scan_testbeds
from testbed.runtime import TestbedRunner


class ProteinLabAPIController:
    """Thread-safe unified RPC controller for TCP, UDP, and WebSocket servers."""

    def __init__(
        self,
        engine: Optional[ProteinPhysicsEngine] = None,
        main_window: Optional[Any] = None,
        mode: str = "user",
        blacklist_name: str = "default_user_blacklist",
        project_root: Optional[Path] = None,
    ) -> None:
        self.project_root = (
            project_root if project_root is not None else Path(__file__).resolve().parent.parent
        )
        self.lock = threading.RLock()
        self.main_window = main_window

        if main_window is not None:
            self.engine: ProteinPhysicsEngine = main_window.engine
            self.instruments: InstrumentSuite = main_window.instruments
            self.testbed_runner: TestbedRunner = main_window.testbed_runner
            from PyQt5.QtCore import QObject, Qt, pyqtSignal

            class _QtGuiDispatcher(QObject):
                invoke_signal = pyqtSignal(object)

                def __init__(self, parent=None) -> None:
                    super().__init__(parent)
                    self.invoke_signal.connect(self._on_invoke, Qt.QueuedConnection)

                def _on_invoke(self, fn: Callable[[], None]) -> None:
                    fn()

            self._qt_dispatcher = _QtGuiDispatcher(main_window)
        else:
            self.engine = engine if engine is not None else ProteinPhysicsEngine(max_batches=5)
            self.instruments = InstrumentSuite(self.engine)
            self.testbed_runner = TestbedRunner(self.engine)
            self._qt_dispatcher = None

        # Headless state mirrors when running without GUI
        self._headless_code: str = SCENARIOS["hydrolysis"]["template_code"]
        self._headless_selected_aliquot: str = ""
        self._headless_selected_testbed: str = "preset::preset_hydrolysis_stress.py"
        self._headless_chamber = ReactionChamber(engine=None, aliquot=None, temp_c=25.0, ph=7.4)
        self._headless_ops = LabOperations(self._headless_chamber, instruments=self.instruments)
        self._headless_init_snap = self._headless_chamber.snapshot()
        self._headless_task_session: Optional[TaskSession] = None
        self._headless_task_entry: Optional[TaskEntry] = None
        self._headless_usr_scan: bool = True
        self._headless_debug: bool = False

        self.security = SecurityManager(
            project_root=self.project_root, mode=mode, blacklist_name=blacklist_name
        )
        self.file_tools = FileToolsManager(project_root=self.project_root)

        self._handlers: Dict[str, Callable[..., Any]] = {
            # Discovery / Health
            "ping": self.ping,
            "hello": self.ping,
            "help": self.list_actions,
            "list_actions": self.list_actions,
            "get_status": self.get_status,
            # Localization
            "get_language": self.get_language,
            "set_language": self.set_language,
            # Privilege & Blacklist
            "get_mode": self.get_mode,
            "set_mode": self.set_mode,
            "list_blacklists": self.list_blacklists,
            "set_blacklist": self.set_blacklist,
            # Engine Pause / Resume
            "pause_engine": self.pause_engine,
            "resume_engine": self.resume_engine,
            "is_engine_paused": self.is_engine_paused,
            # Editor & Templates (GUI Left Panel)
            "list_scenarios": self.list_scenarios,
            "list_lib_presets": self.list_lib_presets,
            "list_usr_designs": self.list_usr_designs,
            "get_editor_code": self.get_editor_code,
            "set_editor_code": self.set_editor_code,
            "save_usr_design": self.save_usr_design,
            "toggle_usr_scan": self.toggle_usr_scan,
            "synthesize": self.synthesize,
            "advance_time": self.advance_time,
            "advance_fs": self.advance_fs,
            "advance_ns": self.advance_ns,
            "reset_budget": self.reset_budget,
            # Viewport & Aliquots (GUI Middle Panel)
            "list_aliquots": self.list_aliquots,
            "select_aliquot": self.select_aliquot,
            "get_visual_snapshot": self.get_visual_snapshot,
            "set_debug_mode": self.set_debug_mode,
            "get_debug_ground_truth": self.get_debug_ground_truth,
            # Instruments (GUI Right Panel - Tab 1)
            "run_dls": self.run_dls,
            "run_cd": self.run_cd,
            "run_dsf": self.run_dsf,
            "run_activity": self.run_activity,
            "run_gcms": self.run_gcms,
            "run_gamma": self.run_gamma,
            # Free-Interaction Environment Ops (GUI Right Panel - Tab 2)
            "env_get_summary": self.env_get_summary,
            "env_set_temperature": self.env_set_temperature,
            "env_set_ph": self.env_set_ph,
            "env_place_molecule": self.env_place_molecule,
            "env_remove_molecule": self.env_remove_molecule,
            "env_particle_source": self.env_particle_source,
            "env_ray_source": self.env_ray_source,
            "env_delay": self.env_delay,
            "env_revert_initial": self.env_revert_initial,
            # Task Subsystem (GUI Top Row 1)
            "list_tasks": self.list_tasks,
            "load_task": self.load_task,
            "get_task_status": self.get_task_status,
            "get_task_results": self.get_task_results,
            # Testbed Subsystem (GUI Top Row 2)
            "list_testbeds": self.list_testbeds,
            "select_testbed": self.select_testbed,
            "one_click_test": self.one_click_test,
            "get_testbed_signal": self.get_testbed_signal,
            "get_testbed_result": self.get_testbed_result,
            # Coding-Agent RW Tools on usr/tmp/
            "tmp_list_files": self.tmp_list_files,
            "tmp_read_file": self.tmp_read_file,
            "tmp_write_file": self.tmp_write_file,
            "tmp_delete_file": self.tmp_delete_file,
            "tmp_replace_text": self.tmp_replace_text,
            "tmp_edit_lines": self.tmp_edit_lines,
            "tmp_insert_lines": self.tmp_insert_lines,
            "tmp_search": self.tmp_search,
            # Coding-Agent RO Tools on lib/, doc/, task, testbed
            "readonly_list": self.readonly_list,
            "readonly_read": self.readonly_read,
            "readonly_search": self.readonly_search,
        }

    # ------------------------------------------------------------------
    # Thread-Safe Request Entrypoint & Qt Main-Thread Synchronization
    # ------------------------------------------------------------------

    @staticmethod
    def is_valid_plain_call(raw_text: str) -> bool:
        return is_valid_plain_call(raw_text)

    def _call_with_gui_sync(self, fn: Callable[[], Any]) -> Any:
        """If attached to a live PyQt5 MainWindow from a worker thread, marshal cleanly."""
        if self.main_window is None or self._qt_dispatcher is None:
            return fn()
        from PyQt5.QtCore import QCoreApplication, QThread

        app = QCoreApplication.instance()
        if app is None or QThread.currentThread() == self.main_window.thread():
            return fn()

        box: Dict[str, Any] = {}
        done = threading.Event()

        def _exec_on_qt() -> None:
            try:
                box["result"] = fn()
            except Exception as exc:
                box["error"] = exc
            finally:
                done.set()

        self._qt_dispatcher.invoke_signal.emit(_exec_on_qt)
        if not done.wait(timeout=15.0):
            raise TimeoutError("Timed out waiting for Qt GUI thread synchronization.")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def handle_request(self, raw_text: str) -> str:
        """Parse JSON or Plain request, enforce security, execute under RLock, and format response."""
        resp_fmt = "json"
        action = "unknown"
        req_id = None
        try:
            req = parse_request(raw_text)
            resp_fmt = req.response_format
            action = req.action
            req_id = req.request_id

            handler = self._handlers.get(action) or self._handlers.get(action.lower())
            if handler is None:
                raise KeyError(f"Unknown API action '{action}'. Call list_actions() for supported commands.")

            # Bind positional args into keyword params using function signature
            sig = inspect.signature(handler)
            param_names = [
                p.name
                for p in sig.parameters.values()
                if p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.POSITIONAL_ONLY)
            ]
            merged_params = dict(req.params)
            for idx, val in enumerate(req.positional_args):
                if idx < len(param_names) and param_names[idx] not in merged_params:
                    merged_params[param_names[idx]] = val

            with self.lock:
                ctx = {
                    "mode": self.security.mode,
                    "task": self._current_task_name(),
                }
                self.security.check(action, merged_params, ctx)
                result = handler(**merged_params)

            return format_response(
                True, action, data=result, response_format=resp_fmt, request_id=req_id
            )
        except Exception as exc:
            return format_response(
                False,
                action,
                error=f"{type(exc).__name__}: {exc}",
                response_format=resp_fmt,
                request_id=req_id,
            )

    # ------------------------------------------------------------------
    # Internal Helpers (GUI vs Headless Abstraction)
    # ------------------------------------------------------------------

    def _current_task_name(self) -> Optional[str]:
        sess = self._get_task_session()
        return sess.task_name if sess is not None else None

    def _get_task_session(self) -> Optional[TaskSession]:
        if self.main_window is not None:
            return self.main_window.active_task_session
        return self._headless_task_session

    def _current_task_file(self) -> Optional[Path]:
        if self.main_window is not None and self.main_window.active_task_session is not None:
            key = self.main_window.task_combo.currentData()
            entry = self.main_window._task_entries.get(key)
            return entry.file_path if entry else None
        return self._headless_task_entry.file_path if self._headless_task_entry else None

    def _current_testbed_file(self) -> Optional[Path]:
        sess = self._get_task_session()
        if sess is not None and sess.current_cycle is not None:
            try:
                return sess.resolve_testbed_entry(sess.current_cycle.testbed).file_path
            except Exception:
                return None
        tb_key = (
            self.main_window.testbed_combo.currentData()
            if self.main_window is not None
            else self._headless_selected_testbed
        )
        for e in scan_testbeds(include_usr=True):
            if e.key == tb_key:
                return e.file_path
        return None

    def _resolve_aliquot_id(self, aliquot_id: Optional[str]) -> str:
        if aliquot_id:
            return aliquot_id
        if self.main_window is not None:
            aid = self.main_window.instrument_panel.current_aliquot_id()
            if aid:
                return aid
        if self._headless_selected_aliquot:
            return self._headless_selected_aliquot
        aliquots = self.engine.list_aliquots()
        if not aliquots:
            raise ValueError("No aliquot available. Call synthesize() first.")
        return aliquots[0]["aliquot_id"]

    # ------------------------------------------------------------------
    # 1. Discovery, Status, Privilege & Engine Pause/Resume
    # ------------------------------------------------------------------

    def ping(self) -> Dict[str, Any]:
        return {
            "service": "proteinlab_net_api",
            "status": "online",
            "mode": self.security.mode,
            "engine_paused": self.engine.is_paused,
            "timestamp": round(time.time(), 3),
        }

    def list_actions(self) -> List[str]:
        return sorted(self._handlers.keys())

    def get_status(self) -> Dict[str, Any]:
        sess = self._get_task_session()
        return {
            "mode": self.security.mode,
            "blacklist": self.security.policy.name if self.security.policy else None,
            "engine_paused": self.engine.is_paused,
            "sim_time_fs": self.engine.sim_time_fs,
            "remaining_batches": self.engine.remaining_batches,
            "max_batches": self.engine.max_batches,
            "available_aliquots": self.engine.available_aliquot_count,
            "last_testbed_signal": self.engine.get_last_testbed_signal(),
            "active_task": sess.task_name if sess else None,
        }

    def get_mode(self) -> Dict[str, Any]:
        return {
            "mode": self.security.mode,
            "blacklist": self.security.policy.name if self.security.policy else None,
            "blacklist_description": self.security.policy.description if self.security.policy else "",
        }

    def get_language(self) -> Dict[str, Any]:
        return {"lang": i18n.get_language(), "supported": list(SUPPORTED_LANGUAGES)}

    def set_language(self, lang: str) -> Dict[str, Any]:
        new_lang = i18n.set_language(lang)
        return {"lang": new_lang, "strings": i18n.get_all_strings(new_lang)}

    def set_mode(self, mode: str) -> Dict[str, Any]:
        new_mode = self.security.set_mode(mode)
        return self.get_mode() | {"mode": new_mode}

    def list_blacklists(self) -> List[Dict[str, str]]:
        return self.security.list_blacklists()

    def set_blacklist(self, name_or_path: str) -> Dict[str, Any]:
        pol = self.security.set_blacklist(name_or_path)
        return {"blacklist": pol.name, "path": str(pol.file_path), "description": pol.description}

    def pause_engine(self) -> Dict[str, Any]:
        return self.engine.pause()

    def resume_engine(self) -> Dict[str, Any]:
        return self.engine.resume()

    def is_engine_paused(self) -> Dict[str, bool]:
        return {"paused": self.engine.is_paused}

    # ------------------------------------------------------------------
    # 2. Editor, Synthesis, Time Stepping & Budget (GUI Left Panel)
    # ------------------------------------------------------------------

    def list_scenarios(self) -> List[Dict[str, str]]:
        return [{"id": v["id"], "title": v["title"]} for v in SCENARIOS.values()]

    def list_lib_presets(self) -> List[Dict[str, str]]:
        return [{"key": p.key, "title": p.title} for p in list_lib_presets()]

    def list_usr_designs(self) -> List[Dict[str, Any]]:
        entries = scan_usr_designs(allow_scan=True)
        return [
            {"file": e.file_path.name, "display_name": e.display_name, "valid": e.is_valid, "error": e.error}
            for e in entries
        ]

    def get_editor_code(self) -> str:
        if self.main_window is not None:
            return self._call_with_gui_sync(lambda: self.main_window.code_panel.editor.toPlainText())
        return self._headless_code

    def set_editor_code(self, code: str) -> Dict[str, Any]:
        if self.main_window is not None:
            self._call_with_gui_sync(lambda: self.main_window.code_panel.editor.setPlainText(code))
        else:
            self._headless_code = code
        return {"chars": len(code), "lines": len(code.splitlines())}

    def save_usr_design(self, filename: str, code: Optional[str] = None) -> Dict[str, Any]:
        src = code if code is not None else self.get_editor_code()
        path = save_usr_design(filename, src)
        if self.main_window is not None:
            self._call_with_gui_sync(lambda: self.main_window._reload_templates(preserve_code=True))
        return {"saved_path": str(path)}

    def toggle_usr_scan(self, enabled: bool) -> Dict[str, Any]:
        if self.main_window is not None:
            self._call_with_gui_sync(
                lambda: self.main_window.code_panel.usr_scan_checkbox.setChecked(bool(enabled))
            )
        else:
            self._headless_usr_scan = bool(enabled)
        return {"usr_scan_enabled": bool(enabled)}

    def synthesize(self, code: Optional[str] = None, num_aliquots: int = 5) -> Dict[str, Any]:
        src = code if code is not None else self.get_editor_code()
        if self.main_window is not None:
            if code is not None:
                self._call_with_gui_sync(lambda: self.main_window.code_panel.editor.setPlainText(src))
            before = {a["aliquot_id"] for a in self.engine.list_aliquots()}
            self._call_with_gui_sync(lambda: self.main_window._handle_synthesize(src))
            after = [a["aliquot_id"] for a in self.engine.list_aliquots() if a["aliquot_id"] not in before]
            if not after:
                raise RuntimeError("Synthesis did not create aliquots (check log/constraints/budget).")
            return {"aliquot_ids": after, "sim_time_fs": self.engine.sim_time_fs}

        cfg = parse_assembly_code(src, source_label="net_api")
        if self._headless_task_session is not None:
            tubes = self._headless_task_session.synthesize_assembly(cfg)
        else:
            tubes = self.instruments.synthesize_batch(cfg, num_aliquots=int(num_aliquots))
        self._headless_selected_aliquot = tubes[0]
        return {"aliquot_ids": tubes, "sim_time_fs": self.engine.sim_time_fs}

    def advance_time(self, dt_fs: float) -> Dict[str, Any]:
        if self.main_window is not None:
            self._call_with_gui_sync(lambda: self.main_window._handle_advance_time(float(dt_fs)))
            return {"sim_time_fs": self.engine.sim_time_fs}
        return self.engine.advance_time(float(dt_fs))

    def advance_fs(self, fs: float = 10.0) -> Dict[str, Any]:
        return self.advance_time(float(fs))

    def advance_ns(self, ns: float = 10.0) -> Dict[str, Any]:
        return self.advance_time(float(ns) * 1.0e6)

    def reset_budget(self) -> Dict[str, Any]:
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._handle_reset_budget)
        else:
            self.engine.reset_experiment_budget()
            self._headless_selected_aliquot = ""
        return {"remaining_batches": self.engine.remaining_batches, "sim_time_fs": self.engine.sim_time_fs}

    # ------------------------------------------------------------------
    # 3. Aliquots, 3D Viewport & Debug (GUI Middle Panel)
    # ------------------------------------------------------------------

    def list_aliquots(self) -> List[Dict[str, Any]]:
        return self.engine.list_aliquots()

    def select_aliquot(self, aliquot_id: str) -> Dict[str, Any]:
        self.engine._get_aliquot(aliquot_id)
        if self.main_window is not None:
            def _sel():
                idx = self.main_window.instrument_panel.aliquot_combo.findData(aliquot_id)
                if idx >= 0:
                    self.main_window.instrument_panel.aliquot_combo.setCurrentIndex(idx)
            self._call_with_gui_sync(_sel)
        else:
            self._headless_selected_aliquot = aliquot_id
        return {"selected_aliquot": aliquot_id}

    def get_visual_snapshot(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        aid = self._resolve_aliquot_id(aliquot_id)
        snap = self.engine.get_visual_snapshot(aid)
        return {
            "aliquot_id": aid,
            "visual_mode": snap.visual_mode,
            "jaw_closure": round(snap.jaw_closure, 4),
            "gamma_flash_intensity": round(snap.gamma_flash_intensity, 4),
            "radical_cloud_intensity": round(snap.radical_cloud_intensity, 4),
            "num_domains": len(snap.domain_backbones),
            "num_clusters": len(snap.metal_clusters),
        }

    def set_debug_mode(self, enabled: bool) -> Dict[str, Any]:
        if self.main_window is not None:
            self._call_with_gui_sync(
                lambda: self.main_window.viewport_panel.debug_checkbox.setChecked(bool(enabled))
            )
        else:
            self._headless_debug = bool(enabled)
        return {"debug_enabled": bool(enabled)}

    def get_debug_ground_truth(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        aid = self._resolve_aliquot_id(aliquot_id)
        return self.engine.get_debug_ground_truth(aid)

    # ------------------------------------------------------------------
    # 4. Instruments (GUI Right Panel - Tab 1)
    # ------------------------------------------------------------------

    def _run_inst(self, key: str, aliquot_id: Optional[str], **kwargs: Any) -> Dict[str, Any]:
        aid = self._resolve_aliquot_id(aliquot_id)
        if self.main_window is not None:
            ops = self.main_window._active_lab_ops(bind_selected_aliquot=False)
            reading = ops.use_instrument(key, aid, **kwargs)
            self._call_with_gui_sync(lambda: (
                self.main_window.instrument_panel.display_reading(reading),
                self.main_window.instrument_panel.update_aliquot_list(self.engine.list_aliquots(), select_id=aid),
                self.main_window._sync_status_and_views(),
            ))
        else:
            reading = self._headless_ops.use_instrument(key, aid, **kwargs)
        return {
            "instrument": reading.instrument_name,
            "aliquot_id": reading.aliquot_id,
            "status_after": reading.aliquot_status_after,
            "metrics": reading.summary_metrics,
            "log": reading.log_message,
        }

    def run_dls(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        return self._run_inst("dls", aliquot_id)

    def run_cd(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        return self._run_inst("cd", aliquot_id)

    def run_dsf(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        return self._run_inst("dsf", aliquot_id)

    def run_activity(
        self,
        aliquot_id: Optional[str] = None,
        substrate_conc: float = 15.0,
        temp: float = 25.0,
        ph: float = 7.4,
    ) -> Dict[str, Any]:
        return self._run_inst(
            "activity", aliquot_id, substrate_conc=substrate_conc, temp=temp, ph=ph
        )

    def run_gcms(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        return self._run_inst("gcms", aliquot_id)

    def run_gamma(self, aliquot_id: Optional[str] = None) -> Dict[str, Any]:
        return self._run_inst("gamma", aliquot_id)

    # ------------------------------------------------------------------
    # 5. Free-Interaction Core Lab Ops (GUI Right Panel - Tab 2)
    # ------------------------------------------------------------------

    def _get_free_ops(self) -> LabOperations:
        if self.main_window is not None:
            return self.main_window._active_lab_ops(bind_selected_aliquot=True)
        sess = self._headless_task_session
        aid = self._headless_selected_aliquot or None
        if aid:
            alq = self.engine._get_aliquot(aid)
            if alq.locked_in_testbed or alq.status != "ACTIVE":
                aid = None
        if sess is not None:
            return sess.get_free_ops(aliquot_id=aid)
        if aid is not None:
            self._headless_chamber.engine = self.engine
            self._headless_chamber.bind_aliquot(self.engine._get_aliquot(aid))
        else:
            self._headless_chamber.engine = None
            self._headless_chamber.bind_aliquot(None)
        return self._headless_ops

    def env_get_summary(self) -> Dict[str, Any]:
        sess = self._get_task_session()
        if sess is not None:
            return sess.get_environment_summary()
        ch = self.main_window._free_chamber if self.main_window is not None else self._headless_chamber
        return {"temp_c": round(ch.temp_c, 2), "ph": round(ch.ph, 2), "molecules": ch.total_concentrations()}

    def env_set_temperature(self, temp_c: float) -> Dict[str, Any]:
        self._get_free_ops().set_temperature(float(temp_c))
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_set_ph(self, ph: float) -> Dict[str, Any]:
        self._get_free_ops().set_ph(float(ph))
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_place_molecule(
        self, molecule: Any, dose: float = 10.0, x: float = 0.0, y: float = 0.0, z: float = 0.5
    ) -> Dict[str, Any]:
        self._get_free_ops().place_molecule(molecule, dose=float(dose), position=(float(x), float(y), float(z)))
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_remove_molecule(
        self,
        molecule: Any,
        dose: Optional[float] = None,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
        radius: float = 10.0,
    ) -> Dict[str, Any]:
        self._get_free_ops().remove_molecule(
            molecule, dose=dose, position=(float(x), float(y), float(z)), radius=float(radius)
        )
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_particle_source(
        self,
        particle: str = "proton",
        dose: float = 10.0,
        duration_ns: float = 5.0,
        energy_kev: float = 150.0,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
    ) -> Dict[str, Any]:
        self._get_free_ops().particle_source(
            particle=particle,
            dose=float(dose),
            duration_ns=float(duration_ns),
            energy_kev=float(energy_kev),
            position=(float(x), float(y), float(z)),
        )
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_ray_source(
        self,
        ray_type: str = "gamma",
        dose: float = 10.0,
        duration_ns: float = 5.0,
        energy_kev: float = 511.0,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
    ) -> Dict[str, Any]:
        self._get_free_ops().ray_source(
            ray_type=ray_type,
            dose=float(dose),
            duration_ns=float(duration_ns),
            energy_kev=float(energy_kev),
            position=(float(x), float(y), float(z)),
        )
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_delay(self, duration_ns: float = 5.0, duration_fs: float = 0.0) -> Dict[str, Any]:
        self._get_free_ops().delay(duration_ns=float(duration_ns), duration_fs=float(duration_fs))
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._sync_status_and_views)
        return self.env_get_summary()

    def env_revert_initial(self) -> Dict[str, Any]:
        if self.main_window is not None:
            self._call_with_gui_sync(self.main_window._handle_env_revert)
        elif self._headless_task_session is not None:
            self._headless_task_session.revert_to_initial_conditions()
        else:
            self._headless_chamber.restore(self._headless_init_snap)
        return self.env_get_summary()

    # ------------------------------------------------------------------
    # 6. Task & Testbed Subsystem (GUI Top Bar)
    # ------------------------------------------------------------------

    def list_tasks(self) -> List[Dict[str, Any]]:
        entries = scan_tasks(include_usr=True)
        return [
            {"key": e.key, "name": e.name, "cycles": len(e.cycles), "valid": e.is_valid}
            for e in entries
        ]

    def load_task(self, task_ref: str) -> Dict[str, Any]:
        entries = [e for e in scan_tasks(include_usr=True) if e.is_valid]
        target = next(
            (e for e in entries if e.key == task_ref or e.file_path.name == task_ref or e.file_path.stem == task_ref),
            None,
        )
        if target is None:
            cand_path = Path(task_ref).expanduser()
            if not cand_path.is_file():
                cand_path = (self.project_root / task_ref).resolve()
            if cand_path.is_file():
                loaded = load_task_file(cand_path, source_kind="usr")
                if not loaded.is_valid:
                    raise ValueError(f"Task file '{cand_path}' is invalid: {loaded.error}")
                target = loaded
        if target is None:
            raise FileNotFoundError(f"Task '{task_ref}' not found.")

        # Apply task-specified net_api blacklist / mode if declared
        if getattr(target, "net_api_blacklist", None):
            self.security.set_blacklist(target.net_api_blacklist)
        if getattr(target, "net_api_mode", None):
            self.security.set_mode(target.net_api_mode)

        if self.main_window is not None:
            def _load():
                self.main_window._reload_tasks()
                if self.main_window.task_combo.findData(target.key) < 0:
                    self.main_window._task_entries[target.key] = target
                    self.main_window.task_combo.addItem(target.name, target.key)
                idx = self.main_window.task_combo.findData(target.key)
                if idx >= 0:
                    self.main_window.task_combo.setCurrentIndex(idx)
                self.main_window._handle_load_selected_task()
            self._call_with_gui_sync(_load)
        else:
            self._headless_task_entry = target
            self._headless_task_session = target.create_session(
                self.engine, self.instruments, self.testbed_runner
            )
            self._headless_selected_aliquot = ""

        return self.get_task_status()

    def get_task_status(self) -> Dict[str, Any]:
        sess = self._get_task_session()
        if sess is None:
            return {"active": False, "mode": "free_exploration"}
        return {"active": True, **sess.get_summary()}

    def get_task_results(self) -> List[Dict[str, Any]]:
        sess = self._get_task_session()
        if sess is None:
            return []
        return [
            {
                "cycle": r.cycle_index,
                "name": r.cycle_name,
                "testbed": r.testbed_name,
                "aliquot_id": r.aliquot_id,
                "passed": r.passed,
                "rmsd": r.final_rmsd_angstrom,
                "disintegrated": r.disintegrated,
                "deformed": r.deformed,
                "pre_testbed_env": r.pre_testbed_env,
                "molecule_concentrations": r.molecule_concentrations,
            }
            for r in sess.get_collected_results()
        ]

    def list_testbeds(self) -> List[Dict[str, Any]]:
        entries = scan_testbeds(include_usr=True)
        return [{"key": e.key, "name": e.name, "valid": e.is_valid} for e in entries]

    def select_testbed(self, testbed_ref: str) -> Dict[str, Any]:
        entries = [e for e in scan_testbeds(include_usr=True) if e.is_valid]
        target = next(
            (e for e in entries if e.key == testbed_ref or e.file_path.name == testbed_ref or e.file_path.stem == testbed_ref),
            None,
        )
        if target is None:
            raise FileNotFoundError(f"Testbed '{testbed_ref}' not found.")
        if self.main_window is not None:
            def _sel():
                idx = self.main_window.testbed_combo.findData(target.key)
                if idx >= 0:
                    self.main_window.testbed_combo.setCurrentIndex(idx)
            self._call_with_gui_sync(_sel)
        else:
            self._headless_selected_testbed = target.key
        return {"selected_testbed": target.key, "name": target.name}

    def one_click_test(
        self, aliquot_id: Optional[str] = None, testbed_ref: Optional[str] = None
    ) -> Dict[str, Any]:
        aid = self._resolve_aliquot_id(aliquot_id)
        if self.main_window is not None:
            if testbed_ref and self.main_window.active_task_session is None:
                self.select_testbed(testbed_ref)
            self.select_aliquot(aid)
            self._call_with_gui_sync(self.main_window._handle_one_click_test)
            res = self.engine.get_last_testbed_result()
            return asdict(res) if res is not None else {"passed": False}

        sess = self._headless_task_session
        if sess is not None:
            rec = sess.submit_current_cycle(aid)
            return asdict(rec.raw_result) if rec.raw_result is not None else {"passed": rec.passed}

        ref = testbed_ref or self._headless_selected_testbed
        entries = [e for e in scan_testbeds(include_usr=True) if e.is_valid]
        entry = next(
            (e for e in entries if e.key == ref or e.file_path.name == ref or e.file_path.stem == ref),
            None,
        )
        if entry is None:
            raise FileNotFoundError(f"Testbed '{ref}' not found.")
        pre_snap = self._headless_chamber.snapshot()
        res = self.testbed_runner.run(
            aliquot_id=aid,
            testbed_fn=entry.run_fn,
            testbed_name=entry.name,
            testbed_path=str(entry.file_path),
            initial_chamber_snapshot=pre_snap,
        )
        self._headless_chamber.restore(pre_snap)
        return asdict(res)

    def get_testbed_signal(self) -> Dict[str, Any]:
        return {"signal": self.engine.get_last_testbed_signal()}

    def get_testbed_result(self) -> Optional[Dict[str, Any]]:
        res = self.engine.get_last_testbed_result()
        return asdict(res) if res is not None else None

    # ------------------------------------------------------------------
    # 7. Coding-Agent File Tools (`usr/tmp/` RW & `lib/doc/task/testbed` RO)
    # ------------------------------------------------------------------

    def tmp_list_files(self, subdir: str = "") -> List[str]:
        return self.file_tools.tmp_list_files(subdir)

    def tmp_read_file(
        self, path: str, start_line: Optional[int] = None, end_line: Optional[int] = None
    ) -> Dict[str, Any]:
        return self.file_tools.tmp_read_file(path, start_line, end_line)

    def tmp_write_file(
        self, path: str, content: str, overwrite: bool = True, append: bool = False
    ) -> Dict[str, Any]:
        return self.file_tools.tmp_write_file(path, content, overwrite=overwrite, append=append)

    def tmp_delete_file(self, path: str) -> Dict[str, Any]:
        return self.file_tools.tmp_delete_file(path)

    def tmp_replace_text(
        self, path: str, target: str, replacement: str, count: int = -1
    ) -> Dict[str, Any]:
        return self.file_tools.tmp_replace_text(path, target, replacement, count=count)

    def tmp_edit_lines(
        self, path: str, start_line: int, end_line: int, new_content: str = ""
    ) -> Dict[str, Any]:
        return self.file_tools.tmp_edit_lines(path, start_line, end_line, new_content=new_content)

    def tmp_insert_lines(self, path: str, line: int, content: str) -> Dict[str, Any]:
        return self.file_tools.tmp_insert_lines(path, line, content)

    def tmp_search(
        self, pattern: str, path: Optional[str] = None, regex: bool = False
    ) -> List[Dict[str, Any]]:
        return self.file_tools.tmp_search(pattern, path=path, regex=regex)

    def readonly_list(self, scope: str = "all") -> Dict[str, List[str]]:
        return self.file_tools.readonly_list(
            scope=scope,
            current_task_path=self._current_task_file(),
            current_testbed_path=self._current_testbed_file(),
        )

    def readonly_read(
        self,
        scope: str,
        path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> Dict[str, Any]:
        return self.file_tools.readonly_read(
            scope=scope,
            path=path,
            start_line=start_line,
            end_line=end_line,
            current_task_path=self._current_task_file(),
            current_testbed_path=self._current_testbed_file(),
        )

    def readonly_search(
        self,
        pattern: str,
        scope: str = "all",
        path: Optional[str] = None,
        regex: bool = False,
    ) -> List[Dict[str, Any]]:
        return self.file_tools.readonly_search(
            pattern=pattern,
            scope=scope,
            path=path,
            regex=regex,
            current_task_path=self._current_task_file(),
            current_testbed_path=self._current_testbed_file(),
        )
