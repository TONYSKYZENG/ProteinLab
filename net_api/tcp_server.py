"""Multi-threaded Raw TCP/IP API server supporting JSON & Plain protocols."""

from __future__ import annotations

import json
import logging
import socket
import threading
from typing import List, Optional

logger = logging.getLogger("ProteinLabTCPServer")


class RawTCPIPServer:
    """Multi-threaded TCP server supporting newline-delimited or complete-frame JSON/Plain."""

    def __init__(self, api_controller, host: str = "0.0.0.0", port: int = 8191) -> None:
        self.api_controller = api_controller
        self.host = host
        self.port = int(port)
        self._server_sock: Optional[socket.socket] = None
        self._stop_event = threading.Event()
        self._accept_thread: Optional[threading.Thread] = None
        self._clients_lock = threading.Lock()
        self._clients: List[socket.socket] = []

    def start(self) -> bool:
        if self._server_sock is not None:
            return True
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(0.35)
        sock.bind((self.host, self.port))
        sock.listen(64)
        self.port = sock.getsockname()[1]
        self._server_sock = sock
        self._stop_event.clear()

        self._accept_thread = threading.Thread(
            target=self._accept_loop, name="ProteinLab-TCP-Accept", daemon=True
        )
        self._accept_thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None
        with self._clients_lock:
            for c in list(self._clients):
                try:
                    c.close()
                except OSError:
                    pass
            self._clients.clear()
        if self._accept_thread is not None and self._accept_thread.is_alive():
            self._accept_thread.join(timeout=1.5)

    def _accept_loop(self) -> None:
        while not self._stop_event.is_set() and self._server_sock is not None:
            try:
                client, addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            client.settimeout(0.5)
            with self._clients_lock:
                self._clients.append(client)
            threading.Thread(
                target=self._client_loop,
                args=(client, addr),
                name=f"ProteinLab-TCP-{addr[1]}",
                daemon=True,
            ).start()

    def _client_loop(self, client: socket.socket, addr) -> None:
        buf = bytearray()
        send_lock = threading.Lock()
        try:
            while not self._stop_event.is_set():
                try:
                    chunk = client.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buf.extend(chunk)

                # 1) Process newline-delimited messages
                while b"\n" in buf:
                    line_bytes, buf = buf.split(b"\n", 1)
                    line_str = line_bytes.decode("utf-8", errors="ignore").strip()
                    if line_str:
                        self._send_reply(client, send_lock, line_str)

                # 2) Also process complete single-frame JSON or plain func(...) without trailing \n
                stripped = bytes(buf).strip()
                if stripped.startswith(b"{") and stripped.endswith(b"}"):
                    try:
                        text = stripped.decode("utf-8")
                        json.loads(text)
                        buf.clear()
                        self._send_reply(client, send_lock, text)
                    except Exception:
                        pass
                elif b"(" in stripped and (stripped.endswith(b")") or stripped.endswith(b");")):
                    try:
                        text = stripped.decode("utf-8")
                        if self.api_controller.is_valid_plain_call(text):
                            buf.clear()
                            self._send_reply(client, send_lock, text)
                    except Exception:
                        pass
        finally:
            with self._clients_lock:
                if client in self._clients:
                    self._clients.remove(client)
            try:
                client.close()
            except OSError:
                pass

    def _send_reply(self, client: socket.socket, send_lock: threading.Lock, msg: str) -> None:
        resp = self.api_controller.handle_request(msg)
        payload = (resp + "\n").encode("utf-8")
        with send_lock:
            try:
                client.sendall(payload)
            except OSError as exc:
                logger.debug("TCP send failed: %s", exc)
