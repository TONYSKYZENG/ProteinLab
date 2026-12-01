"""HTTP Interactive WebUI server matching the PyQt5 MainWindow."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from core.molecules import list_known_molecules
from lib import list_lib_presets
from localization import LANGUAGE_DISPLAY_NAMES, SUPPORTED_LANGUAGES, i18n
from scenarios import SCENARIOS


class WebUIServer:
    """Serves the Interactive 3-Column Web UI and `/api/*` JSON endpoints."""

    def __init__(self, runner, host: str = "127.0.0.1", port: int = 8112) -> None:
        self.runner = runner
        self.host = host
        self.port = int(port)
        self.static_dir = Path(__file__).resolve().parent / "static"
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._last_chart: Optional[Dict[str, Any]] = None

    def start(self) -> bool:
        if self._httpd is not None:
            return True
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args) -> None:
                pass

            def _send_json(self, code: int, obj: Any) -> None:
                body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = self.path.split("?", 1)[0]
                if path == "/api/i18n":
                    self._send_json(
                        200,
                        {
                            "lang": i18n.get_language(),
                            "supported": list(SUPPORTED_LANGUAGES),
                            "names": LANGUAGE_DISPLAY_NAMES,
                            "strings": i18n.get_all_strings(),
                        },
                    )
                    return
                if path == "/api/state":
                    state = server_ref.runner.get_interactive_state()
                    state["last_chart"] = server_ref._last_chart
                    self._send_json(200, state)
                    return
                if path == "/api/catalog":
                    ctrl = server_ref.runner.controller
                    self._send_json(
                        200,
                        {
                            "scenarios": [{"id": v["id"], "title": v["title"], "description": v["description"], "code": v["template_code"]} for v in SCENARIOS.values()],
                            "lib_presets": [{"key": p.key, "title": p.title, "description": p.description, "code": p.source_code} for p in list_lib_presets()],
                            "tasks": ctrl.list_tasks(),
                            "testbeds": ctrl.list_testbeds(),
                            "molecules": list_known_molecules(),
                            "editor_code": ctrl.get_editor_code(),
                        },
                    )
                    return

                # Serve static files
                rel = "index.html" if path in ("/", "") else path.lstrip("/")
                target = (server_ref.static_dir / rel).resolve()
                if not target.is_file() or server_ref.static_dir.resolve() not in target.parents:
                    self.send_error(404, "Not Found")
                    return
                ctype = "text/html; charset=utf-8" if target.suffix == ".html" else "application/javascript; charset=utf-8"
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self) -> None:
                path = self.path.split("?", 1)[0]
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length).decode("utf-8", errors="ignore") if length > 0 else "{}"
                if path == "/api/language":
                    try:
                        req = json.loads(raw)
                        new_lang = i18n.set_language(str(req.get("lang", "zh_CN")))
                        self._send_json(200, {"ok": True, "lang": new_lang, "strings": i18n.get_all_strings(new_lang)})
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                if path == "/api/call":
                    try:
                        req = json.loads(raw)
                        action = str(req.get("action", ""))
                        params = req.get("params") or {}
                        resp = server_ref.runner.call_action_dict(action, params)
                        self._send_json(200, resp)
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                self.send_error(404, "Not Found")

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, name="ProteinLab-WebUI-HTTP", daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
