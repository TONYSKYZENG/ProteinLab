"""Thermodynamic & temporal environment operation group: `set_ph`, `set_temperature`, `delay`."""

from __future__ import annotations


class EnvironmentOpsMixin:
    """Operation group for chamber pH, temperature, and discrete time delay."""

    def set_ph(self, ph: float) -> None:
        """Set chamber pH (0.0 - 14.0)."""
        self._enqueue_or_execute("set_ph", {"ph": float(ph)})

    def set_temperature(self, temp_c: float) -> None:
        """Set chamber temperature in Celsius."""
        self._enqueue_or_execute("set_temperature", {"temp_c": float(temp_c)})

    def delay(self, duration_ns: float = 10.0, duration_fs: float = 0.0) -> None:
        """Advance chamber physics for `duration_ns` nanoseconds (+ optional `duration_fs`)."""
        self._enqueue_or_execute(
            "delay",
            {"duration_ns": max(0.0, float(duration_ns)), "duration_fs": max(0.0, float(duration_fs))},
        )
