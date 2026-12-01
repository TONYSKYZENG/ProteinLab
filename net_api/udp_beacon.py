"""Threaded UDP discovery beacon ('我在这里') & connectionless JSON/Plain API server."""

from __future__ import annotations

import json
import logging
import socket
import threading
import time
from typing import Optional

logger = logging.getLogger("ProteinLabUDPBeacon")


class UDPBeaconServer:
    """UDP discovery & API server:

    1. Immediately broadcasts a "我在这里" heartbeat packet on startup and periodically.
    2. Accepts connectionless UDP requests in either JSON or Plain format and replies
       to the sender address/port.
    """

    def __init__(
        self,
        api_controller,
        host: str = "0.0.0.0",
        port: int = 8192,
        tcp_port: int = 8191,
        ws_port: int = 8190,
        beacon_interval_s: float = 5.0,
    ) -> None:
        self.api_controller = api_controller
        self.host = host
        self.port = int(port)
        self.tcp_port = int(tcp_port)
        self.ws_port = int(ws_port)
        self.beacon_interval_s = float(beacon_interval_s)

        self._sock: Optional[socket.socket] = None
        self._stop_event = threading.Event()
        self._recv_thread: Optional[threading.Thread] = None
        self._beacon_thread: Optional[threading.Thread] = None
        self._send_lock = threading.Lock()

    def start(self) -> bool:
        if self._sock is not None:
            return True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.35)
        sock.bind((self.host, self.port))
        self.port = sock.getsockname()[1]
        self._sock = sock
        self._stop_event.clear()

        self._recv_thread = threading.Thread(
            target=self._recv_loop, name="ProteinLab-UDP-Recv", daemon=True
        )
        self._beacon_thread = threading.Thread(
            target=self._beacon_loop, name="ProteinLab-UDP-Beacon", daemon=True
        )
        self._recv_thread.start()
        self._beacon_thread.start()

        self.broadcast_beacon()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        for t in (self._recv_thread, self._beacon_thread):
            if t is not None and t.is_alive():
                t.join(timeout=1.5)

    def broadcast_beacon(self) -> None:
        if self._sock is None:
            return
        beacon_data = {
            "service": "proteinlab_net_api",
            "status": "online",
            "message": "我在这里",
            "udp_port": self.port,
            "tcp_port": self.tcp_port,
            "ws_port": self.ws_port,
            "mode": self.api_controller.security.mode,
            "timestamp": round(time.time(), 3),
        }
        raw = json.dumps(beacon_data, ensure_ascii=False).encode("utf-8")
        with self._send_lock:
            for target_ip in ("255.255.255.255", "127.0.0.1"):
                try:
                    if self._sock is not None:
                        self._sock.sendto(raw, (target_ip, self.port))
                except OSError as exc:
                    logger.debug("UDP beacon send to %s failed: %s", target_ip, exc)

    def _beacon_loop(self) -> None:
        while not self._stop_event.wait(self.beacon_interval_s):
            self.broadcast_beacon()

    def _recv_loop(self) -> None:
        while not self._stop_event.is_set() and self._sock is not None:
            try:
                data, addr = self._sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break

            raw_text = data.decode("utf-8", errors="ignore").strip()
            if not raw_text:
                continue
            # Ignore our own discovery heartbeat packets
            if '"message": "我在这里"' in raw_text and '"status": "online"' in raw_text:
                continue

            # Dispatch request in a worker thread for concurrent UDP handling
            threading.Thread(
                target=self._handle_datagram,
                args=(raw_text, addr),
                daemon=True,
            ).start()

    def _handle_datagram(self, raw_text: str, addr) -> None:
        resp = self.api_controller.handle_request(raw_text)
        with self._send_lock:
            if self._sock is not None:
                try:
                    self._sock.sendto(resp.encode("utf-8"), addr)
                except OSError as exc:
                    logger.debug("UDP reply to %s failed: %s", addr, exc)
