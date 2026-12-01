"""ProteinLab Interactive WebUI package (matching PyQt5 MainWindow)."""

from webui.headless_runner import HeadlessProteinRunner
from webui.server import WebUIServer

__all__ = ["HeadlessProteinRunner", "WebUIServer"]
