"""Multi-threaded RFC 6455 WebSocket API server supporting JSON & Plain messages."""

from __future__ import annotations

import base64
import hashlib
import logging
import socket
import struct
import threading
from typing import List, Optional, Tuple

logger = logging.getLogger("ProteinLabWSServer")

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _recv_exact(sock: socket.socket, n: int) -> Optional[bytes]:
    buf = bytearray()
    while len(buf) < n:
        try:
            chunk = sock.recv(n - len(buf))
        except socket.timeout:
            continue
        except OSError:
            return None
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def encode_ws_text_frame(text: str) -> bytes:
    payload = text.encode("utf-8")
    length = len(payload)
    header = bytearray([0x81])  # FIN=1, opcode=1 (text)
    if length <= 125:
        header.append(length)
    elif length <= 65535:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    return bytes(header) + payload


def decode_ws_frame(sock: socket.socket) -> Optional[Tuple[int, bytes]]:
    hdr = _recv_exact(sock, 2)
    if hdr is None:
        return None
    b1, b2 = hdr[0], hdr[1]
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        ext = _recv_exact(sock, 2)
        if ext is None:
            return None
        length = struct.unpack("!H", ext)[0]
    elif length == 127:
        ext = _recv_exact(sock, 8)
        if ext is None:
            return None
        length = struct.unpack("!Q", ext)[0]

    mask_key = _recv_exact(sock, 4) if masked else b""
    if masked and mask_key is None:
        return None

    data = _recv_exact(sock, length) if length > 0 else b""
    if data is None:
        return None

    if masked and mask_key:
        data = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
    return opcode, data


class WebSocketAPIServer:
    """Multi-threaded RFC 6455 WebSocket server for JSON & Plain API calls."""

    def __init__(self, api_controller, host: str = "0.0.0.0", port: int = 8190) -> None:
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
            target=self._accept_loop, name="ProteinLab-WS-Accept", daemon=True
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
            client.settimeout(1.0)
            with self._clients_lock:
                self._clients.append(client)
            threading.Thread(
                target=self._client_loop,
                args=(client, addr),
                name=f"ProteinLab-WS-{addr[1]}",
                daemon=True,
            ).start()

    @staticmethod
    def _perform_handshake(client: socket.socket) -> bool:
        buf = bytearray()
        while b"\r\n\r\n" not in buf and len(buf) < 16384:
            try:
                chunk = client.recv(4096)
            except OSError:
                return False
            if not chunk:
                return False
            buf.extend(chunk)
        header_text = buf.decode("utf-8", errors="ignore")
        ws_key = ""
        for line in header_text.split("\r\n"):
            if line.lower().startswith("sec-websocket-key:"):
                ws_key = line.split(":", 1)[1].strip()
                break
        if not ws_key:
            return False
        accept = base64.b64encode(
            hashlib.sha1((ws_key + _WS_GUID).encode("utf-8")).digest()
        ).decode("ascii")
        resp = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        )
        client.sendall(resp.encode("ascii"))
        return True

    def _client_loop(self, client: socket.socket, addr) -> None:
        send_lock = threading.Lock()
        try:
            if not self._perform_handshake(client):
                return
            while not self._stop_event.is_set():
                frame = decode_ws_frame(client)
                if frame is None:
                    break
                opcode, data = frame
                if opcode == 0x8:  # Close frame
                    break
                if opcode == 0x9:  # Ping -> Pong
                    with send_lock:
                        client.sendall(bytes([0x8A, len(data)]) + data)
                    continue
                if opcode in (0x1, 0x2):  # Text or Binary
                    msg = data.decode("utf-8", errors="ignore").strip()
                    if msg:
                        resp = self.api_controller.handle_request(msg)
                        with send_lock:
                            client.sendall(encode_ws_text_frame(resp))
        except OSError:
            pass
        finally:
            with self._clients_lock:
                if client in self._clients:
                    self._clients.remove(client)
            try:
                client.close()
            except OSError:
                pass
