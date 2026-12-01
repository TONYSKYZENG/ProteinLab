"""ProteinLab desktop & headless + WebUI + God-Monitor entrypoint."""

from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path

# Ensure project root is on sys.path regardless of invocation working directory
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ProteinLab Simulation Engine & Workbench")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run headless without PyQt5 window, serving Interactive WebUI + God-View Monitor + NetAPI.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for HTTP/NetAPI servers (default: 127.0.0.1)")
    parser.add_argument("--http-port", type=int, default=8080, help="Interactive WebUI HTTP port (default: 8080)")
    parser.add_argument("--monitor-port", type=int, default=8081, help="God-View Monitor HTTP port (default: 8081)")
    parser.add_argument("--ws-port", type=int, default=8190, help="NetAPI WebSocket port (default: 8190)")
    parser.add_argument("--tcp-port", type=int, default=8191, help="NetAPI TCP port (default: 8191)")
    parser.add_argument("--udp-port", type=int, default=8192, help="NetAPI UDP Beacon/API port (default: 8192)")
    parser.add_argument("--mode", default="user", choices=["user", "privileged"], help="Initial NetAPI mode")
    parser.add_argument("--task", default="", help="Optional initial Task path/key/filename to load at startup")
    parser.add_argument(
        "task_positional",
        nargs="?",
        default="",
        help="Optional positional Task .py path, filename, or key (e.g. `python main.py my_task.py`)",
    )
    args = parser.parse_args(argv)
    if not args.task and args.task_positional:
        args.task = args.task_positional
    return args


def run_headless(args: argparse.Namespace) -> int:
    from monitor.server import GodMonitorServer
    from webui.headless_runner import HeadlessProteinRunner
    from webui.server import WebUIServer

    runner = HeadlessProteinRunner(
        host=args.host,
        ws_port=args.ws_port,
        tcp_port=args.tcp_port,
        udp_port=args.udp_port,
        mode=args.mode,
        project_root=PROJECT_ROOT,
    )
    runner.start()
    if args.task:
        runner.controller.load_task(args.task)

    webui = WebUIServer(runner, host=args.host, port=args.http_port)
    webui.start()

    monitor = GodMonitorServer(runner, host=args.host, port=args.monitor_port)
    monitor.start()

    ports = runner.net_api.ports
    print("=" * 68)
    print("ProteinLab Headless Mode Started")
    print(f"  Interactive WebUI : http://{args.host}:{webui.port}/")
    print(f"  God-View Monitor  : http://{args.host}:{monitor.port}/")
    print(f"  NetAPI WebSocket  : ws://{args.host}:{ports['ws_port']}")
    print(f"  NetAPI Raw TCP    : tcp://{args.host}:{ports['tcp_port']}")
    print(f"  NetAPI UDP Beacon : udp://{args.host}:{ports['udp_port']} (我在这里)")
    print("=" * 68)

    stop_flag = False

    def _sig_handler(_signum, _frame):
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    try:
        while not stop_flag:
            time.sleep(0.3)
    finally:
        monitor.stop()
        webui.stop()
        runner.stop()
    return 0


def run_gui(args: argparse.Namespace) -> int:
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import ProteinLabMainWindow

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("ProteinLab")

    window = ProteinLabMainWindow()
    if args.task:
        if window.net_api_server is not None:
            window.net_api_server.controller.load_task(args.task)
        else:
            from net_api.controller import ProteinLabAPIController

            ProteinLabAPIController(main_window=window).load_task(args.task)
    window.show()
    return app.exec_()


def main() -> int:
    args = _parse_args()
    if args.headless:
        return run_headless(args)
    return run_gui(args)


if __name__ == "__main__":
    raise SystemExit(main())
