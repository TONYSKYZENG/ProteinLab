"""Laboratory instrument invocation operation group."""

from __future__ import annotations

from typing import Any

from core.instruments import InstrumentReading, InstrumentSuite


class InstrumentOpsMixin:
    """Operation group wrapping simulated wet-lab and nuclear instruments."""

    def _require_instruments(self) -> InstrumentSuite:
        if self._instruments is None:
            raise RuntimeError("InstrumentSuite is not bound to this LabOperations instance.")
        return self._instruments

    def use_instrument(self, instrument_name: str, aliquot_id: str, **kwargs: Any) -> InstrumentReading:
        """Unified dispatcher for invoking any simulated laboratory/nuclear instrument."""
        suite = self._require_instruments()
        key = instrument_name.strip().lower()
        if key == "dls":
            return suite.run_dls(aliquot_id)
        if key in ("cd", "cd_spectroscopy"):
            return suite.run_cd_spectroscopy(aliquot_id)
        if key in ("dsf", "dsf_melt"):
            return suite.run_dsf_melt(aliquot_id)
        if key in ("activity", "activity_assay"):
            return suite.run_activity_assay(
                aliquot_id,
                substrate_conc=float(kwargs.get("substrate_conc", 10.0)),
                temp=float(kwargs.get("temp", self._chamber.temp_c)),
                ph=float(kwargs.get("ph", self._chamber.ph)),
            )
        if key in ("gcms", "gc-ms", "gas_chromatography_ms"):
            return suite.run_gas_chromatography_ms(aliquot_id)
        if key in ("gamma", "hpge", "gamma_spectrometer"):
            return suite.run_gamma_spectrometer(aliquot_id)
        raise ValueError(f"Unknown instrument '{instrument_name}'.")
