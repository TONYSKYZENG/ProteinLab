"""Unified Network API Server Manager launching WebSocket, TCP, and UDP Beacon."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from core.physics_engine import ProteinPhysicsEngine
from net_api.controller import ProteinLabAPIController
from net_api.tcp_server import RawTCPIPServer
from net_api.udp_beacon import UDPBeaconServer
from net_api.ws_server import WebSocketAPIServer


class NetAPIServerManager:
    """Manages WebSocket (8190), Raw TCP/IP (8191), and UDP Beacon/API (8192)."""

    def __init__(
        self,
        engine: Optional[ProteinPhysicsEngine] = None,
        main_window: Optional[object] = None,
        host: str = "127.0.0.1",
        ws_port: int = 8190,
        tcp_port: int = 8191,
        udp_port: int = 8192,
        mode: str = "user",
        blacklist_name: str = "default_user_blacklist",
        project_root: Optional[Path] = None,
    ) -> None:
        self.host = host
        self.controller = ProteinLabAPIController(
            engine=engine,
            main_window=main_window,
            mode=mode,
            blacklist_name=blacklist_name,
            project_root=project_root,
        )
        self.ws_server = WebSocketAPIServer(self.controller, host=host, port=ws_port)
        self.tcp_server = RawTCPIPServer(self.controller, host=host, port=tcp_port)
        self.udp_beacon = UDPBeaconServer(
            self.controller,
            host=host,
            port=udp_port,
            tcp_port=tcp_port,
            ws_port=ws_port,
        )
        self._running = False

    def start(self) -> bool:
        ws_ok = self.ws_server.start()
        tcp_ok = self.tcp_server.start()
        # Sync actual bound ports (supports port=0 ephemeral test allocation)
        self.udp_beacon.ws_port = self.ws_server.port
        self.udp_beacon.tcp_port = self.tcp_server.port
        udp_ok = self.udp_beacon.start()
        self._running = bool(ws_ok and tcp_ok and udp_ok)
        return self._running

    def stop(self) -> None:
        self.ws_server.stop()
        self.tcp_server.stop()
        self.udp_beacon.stop()
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def ports(self) -> dict:
        return {
            "ws_port": self.ws_server.port,
            "tcp_port": self.tcp_server.port,
            "udp_port": self.udp_beacon.port,
        }
