"""Simulated biophysical, analytical, and nuclear-physics instrument API.

Strictly enforces Ground-Truth Isolation:
- Methods accept only `aliquot_id` (plus assay conditions for `run_activity_assay`).
- Readings are mapped from internal physical observables through realistic
  instrument response functions + Gaussian/Poisson measurement noise.
- NEVER exposes `gt_success`, `delta_g`, `rmsd`, `is_aggregated`, `is_oxidized`,
  or `is_carbonized` directly.
- Enforces irreversible destructive operations (`run_dsf_melt` permanently ruins
  the tube; harsh conditions in `run_activity_assay` can permanently inactivate
  the sample during measurement).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.physics_engine import ProteinPhysicsEngine
from core.schema import AssemblyConfig


class InstrumentOperationError(RuntimeError):
    """Raised when an instrument cannot run on a ruined or invalid aliquot."""


@dataclass
class InstrumentReading:
    """Structured measurement payload returned by every laboratory instrument."""

    instrument_name: str
    aliquot_id: str
    title: str
    x_label: str
    y_label: str
    x_data: np.ndarray
    y_data: np.ndarray
    x_scale: str = "linear"  # "linear" | "log"
    plot_kind: str = "line"  # "line" | "stem"
    secondary_y_data: Optional[np.ndarray] = None
    secondary_y_label: str = ""
    annotations: List[Dict[str, Any]] = field(default_factory=list)
    summary_metrics: Dict[str, Any] = field(default_factory=dict)
    log_message: str = ""
    aliquot_status_after: str = "ACTIVE"


class InstrumentSuite:
    """Simulated wet-lab and nuclear instrumentation coupled to ProteinPhysicsEngine."""

    def __init__(self, engine: ProteinPhysicsEngine, noise_seed: int = 4242) -> None:
        self._engine = engine
        self._rng = np.random.default_rng(noise_seed)

    def synthesize_batch(
        self, assembly_config: AssemblyConfig, num_aliquots: int = 5
    ) -> List[str]:
        """Synthesize and purify a batch split into independent sample tubes."""
        return self._engine.synthesize_and_fold(assembly_config, num_aliquots=num_aliquots)

    # ------------------------------------------------------------------
    # 1. Dynamic Light Scattering (DLS) — Non-Destructive
    # ------------------------------------------------------------------

    def run_dls(self, aliquot_id: str) -> InstrumentReading:
        """Measure hydrodynamic radius distribution (nm) and PDI (non-destructive)."""
        alq = self._engine._get_aliquot(aliquot_id)
        if alq.status == "RUINED":
            raise InstrumentOperationError(
                f"Aliquot '{aliquot_id}' is RUINED and cannot be measured by DLS."
            )

        # Tiny physical equilibration time during DLS scan (+1 ns)
        self._engine.sim_time_fs += 1.0e6
        st = alq._state

        radii = np.logspace(np.log10(0.5), np.log10(6000.0), 320)
        log_r = np.log10(radii)

        if st.is_aggregated or st.is_carbonized:
            # Irreversible large precipitate / carbonized debris peak in 1500-4000 nm
            peak_nm = float(np.clip(st.hydrodynamic_radius_nm, 1550.0, 3950.0))
            log_mu1 = math.log10(peak_nm)
            log_mu2 = math.log10(max(850.0, peak_nm * 0.48))
            intensity = (
                78.0 * np.exp(-0.5 * ((log_r - log_mu1) / 0.19) ** 2)
                + 28.0 * np.exp(-0.5 * ((log_r - log_mu2) / 0.24) ** 2)
                + 8.5 * np.exp(-0.5 * ((log_r - math.log10(120.0)) / 0.35) ** 2)
            )
            noise = self._rng.normal(0.0, 4.2, size=radii.shape)
            baseline = 5.5
            pdi = float(np.clip(0.74 + self._rng.normal(0.0, 0.08), 0.58, 0.99))
            z_avg_nm = float(peak_nm * (1.0 + self._rng.normal(0.0, 0.05)))
        elif st.is_oxidized:
            # Fragmented & partially oligomerized species (~15-80 nm + small fragments)
            peak_nm = float(np.clip(st.hydrodynamic_radius_nm, 14.0, 85.0))
            intensity = (
                55.0 * np.exp(-0.5 * ((log_r - math.log10(peak_nm)) / 0.22) ** 2)
                + 30.0 * np.exp(-0.5 * ((log_r - math.log10(2.1)) / 0.18) ** 2)
                + 18.0 * np.exp(-0.5 * ((log_r - math.log10(320.0)) / 0.25) ** 2)
            )
            noise = self._rng.normal(0.0, 2.8, size=radii.shape)
            baseline = 2.5
            pdi = float(np.clip(0.49 + self._rng.normal(0.0, 0.06), 0.35, 0.72))
            z_avg_nm = float(peak_nm * (1.0 + self._rng.normal(0.0, 0.06)))
        else:
            # Monodisperse folded monomer (~3.5 - 7.5 nm)
            peak_nm = float(np.clip(st.hydrodynamic_radius_nm, 3.2, 8.5))
            # Slight sub-lethal shoulder if oxidation or RMSD is elevated
            sub_stress = float(np.clip(0.35 * st.oxidation_damage + 0.12 * max(0.0, st.active_pocket_rmsd_angstrom - 1.5), 0.0, 0.45))
            intensity = (
                95.0 * (1.0 - 0.35 * sub_stress) * np.exp(-0.5 * ((log_r - math.log10(peak_nm)) / (0.075 + 0.06 * sub_stress)) ** 2)
                + (24.0 * sub_stress) * np.exp(-0.5 * ((log_r - math.log10(peak_nm * 3.8)) / 0.16) ** 2)
            )
            noise = self._rng.normal(0.0, 1.15, size=radii.shape)
            baseline = 0.6
            pdi = float(np.clip(0.09 + 0.28 * sub_stress + self._rng.normal(0.0, 0.02), 0.04, 0.48))
            z_avg_nm = float(peak_nm * (1.0 + 0.4 * sub_stress) + self._rng.normal(0.0, 0.15))

        signal = np.clip(intensity + baseline + noise, 0.0, None)
        peak_observed = float(radii[int(np.argmax(signal))])

        metrics = {
            "Z_avg_nm": round(max(0.5, z_avg_nm), 2),
            "Peak_Rh_nm": round(peak_observed, 2),
            "PDI": round(pdi, 3),
            "Baseline_Noise": round(float(np.std(noise)), 2),
        }
        log = (
            f"[DLS | {aliquot_id}] Z-avg = {metrics['Z_avg_nm']} nm | "
            f"Peak Rh = {metrics['Peak_Rh_nm']} nm | PDI = {metrics['PDI']} (Non-destructive)"
        )
        return InstrumentReading(
            instrument_name="DLS",
            aliquot_id=aliquot_id,
            title=f"Dynamic Light Scattering (DLS) — {aliquot_id}",
            x_label="Hydrodynamic Radius Rh (nm)",
            y_label="Scattering Intensity (%)",
            x_data=radii,
            y_data=signal,
            x_scale="log",
            annotations=[{"x": peak_observed, "y": float(np.max(signal)), "text": f"Peak: {peak_observed:.1f} nm"}],
            summary_metrics=metrics,
            log_message=log,
            aliquot_status_after=alq.status,
        )

    # ------------------------------------------------------------------
    # 2. Circular Dichroism (CD) Spectroscopy — Non-Destructive
    # ------------------------------------------------------------------

    def run_cd_spectroscopy(self, aliquot_id: str) -> InstrumentReading:
        """Measure far-UV CD ellipticity (190-260 nm), non-destructive."""
        alq = self._engine._get_aliquot(aliquot_id)
        if alq.status == "RUINED":
            raise InstrumentOperationError(
                f"Aliquot '{aliquot_id}' is RUINED and cannot be scanned by CD."
            )

        self._engine.sim_time_fs += 1.0e6
        st = alq._state
        wl = np.linspace(190.0, 260.0, 141)

        # Standard far-UV CD basis shapes (mdeg*cm^2/dmol * 1e-3)
        helix_basis = (
            +68.0 * np.exp(-0.5 * ((wl - 193.0) / 4.2) ** 2)
            - 33.0 * np.exp(-0.5 * ((wl - 208.0) / 4.8) ** 2)
            - 35.0 * np.exp(-0.5 * ((wl - 222.0) / 5.5) ** 2)
        )
        sheet_basis = (
            +28.0 * np.exp(-0.5 * ((wl - 196.0) / 4.8) ** 2)
            - 18.0 * np.exp(-0.5 * ((wl - 218.0) / 6.2) ** 2)
        )
        coil_basis = (
            -38.0 * np.exp(-0.5 * ((wl - 199.5) / 5.2) ** 2)
            + 4.5 * np.exp(-0.5 * ((wl - 218.0) / 6.5) ** 2)
        )

        f_h = st.secondary_structure["helix"]
        f_s = st.secondary_structure["sheet"]
        f_c = st.secondary_structure["coil"]

        if st.is_carbonized:
            # Flattened opaque carbon suspension with heavy high-tension (HT) scatter noise
            signal = self._rng.normal(0.0, 4.8, size=wl.shape) - 2.0 * np.exp(-0.5 * ((wl - 202.0) / 14.0) ** 2)
        elif st.is_aggregated:
            # Severe light-scattering flattening & red-shifted beta-aggregate depression
            raw = 0.22 * (f_h * helix_basis + f_s * sheet_basis + f_c * coil_basis)
            raw -= 5.0 * np.exp(-0.5 * ((wl - 224.0) / 9.5) ** 2)
            signal = raw + self._rng.normal(0.0, 3.4, size=wl.shape)
        elif st.is_oxidized:
            # Collapsed random-coil signature with prominent ~200 nm negative trough
            raw = 0.08 * helix_basis + 0.12 * sheet_basis + 0.80 * coil_basis
            signal = raw + self._rng.normal(0.0, 1.8, size=wl.shape)
        else:
            raw = f_h * helix_basis + f_s * sheet_basis + f_c * coil_basis
            # Sub-lethal partial unfolding shifts gently toward coil
            deg = float(np.clip(0.45 * st.oxidation_damage + 0.45 * st.radiation_damage, 0.0, 0.55))
            raw = (1.0 - deg) * raw + deg * coil_basis
            signal = raw + self._rng.normal(0.0, 1.05, size=wl.shape)

        mre_200 = float(signal[int(np.argmin(np.abs(wl - 200.0)))])
        mre_208 = float(signal[int(np.argmin(np.abs(wl - 208.0)))])
        mre_222 = float(signal[int(np.argmin(np.abs(wl - 222.0)))])
        ratio_222_208 = round(mre_222 / mre_208, 2) if abs(mre_208) > 1.0 else 0.0

        metrics = {
            "MRE_200nm": round(mre_200, 2),
            "MRE_208nm": round(mre_208, 2),
            "MRE_222nm": round(mre_222, 2),
            "Ratio_222_208": ratio_222_208,
        }
        log = (
            f"[CD | {aliquot_id}] [theta]_200={metrics['MRE_200nm']}, "
            f"[theta]_208={metrics['MRE_208nm']}, [theta]_222={metrics['MRE_222nm']} "
            f"(222/208={ratio_222_208}, Non-destructive)"
        )
        return InstrumentReading(
            instrument_name="CD",
            aliquot_id=aliquot_id,
            title=f"Far-UV Circular Dichroism (CD) — {aliquot_id}",
            x_label="Wavelength (nm)",
            y_label="Mean Residue Ellipticity [θ] (×10³ deg·cm²/dmol)",
            x_data=wl,
            y_data=signal,
            annotations=[
                {"x": 208.0, "y": mre_208, "text": "208 nm"},
                {"x": 222.0, "y": mre_222, "text": "222 nm"},
            ],
            summary_metrics=metrics,
            log_message=log,
            aliquot_status_after=alq.status,
        )

    # ------------------------------------------------------------------
    # 3. Differential Scanning Fluorimetry (DSF) — DESTRUCTIVE / IRREVERSIBLE
    # ------------------------------------------------------------------

    def run_dsf_melt(self, aliquot_id: str) -> InstrumentReading:
        """Thermal melt 25-95 C to measure apparent Tm. DESTROYS THE ALIQUOT!"""
        alq = self._engine._get_aliquot(aliquot_id)
        if alq.status == "RUINED":
            raise InstrumentOperationError(
                f"Aliquot '{aliquot_id}' is already RUINED and cannot undergo DSF melt."
            )

        # Thermal ramp takes significant physical time (+10 ns virtual clock)
        self._engine.sim_time_fs += 1.0e7
        st = alq._state
        temps = np.linspace(25.0, 95.0, 141)

        if st.is_aggregated or st.is_oxidized or st.is_carbonized:
            # Already unfolded/precipitated: high initial SYPRO fluorescence, monotonic quenching decay, no cooperative Tm
            fluor = 4200.0 - 28.0 * (temps - 25.0) + self._rng.normal(0.0, 95.0, size=temps.shape)
            df_dt = np.gradient(fluor, temps)
            observed_tm: Optional[float] = None
            cooperativity = "No cooperative melt transition"
        else:
            tm_true = float(
                np.clip(
                    st.apparent_tm_c - 9.0 * st.oxidation_damage - 11.0 * st.radiation_damage,
                    30.0,
                    92.0,
                )
            )
            slope_k = float(np.clip(2.4 + 0.9 * max(0.0, st.active_pocket_rmsd_angstrom - 1.0), 1.8, 5.5))
            sigmoid = 1.0 / (1.0 + np.exp(-(temps - tm_true) / slope_k))
            # Post-Tm aggregation decay of fluorescence dye
            post_quench = np.exp(-0.022 * np.maximum(0.0, temps - (tm_true + 6.0)))
            fluor = (
                750.0
                + 3800.0 * sigmoid * post_quench
                + self._rng.normal(0.0, 42.0, size=temps.shape)
            )
            df_dt = np.gradient(fluor, temps)
            peak_idx = int(np.argmax(df_dt[5:-5]) + 5)
            observed_tm = float(temps[peak_idx])
            cooperativity = "Cooperative unfolding transition detected"

        # IRREVERSIBLE DESTRUCTION OF THE ALIQUOT
        alq.status = "RUINED"
        st.is_denatured_by_instrument = True
        st.is_folded = False
        st.gt_success = False
        st.hydrolysis_rate_umol_min = 0.0
        st.o2_evolution_rate_umol_min = 0.0
        st.h2_evolution_rate_umol_min = 0.0
        st.fusion_rate_hz = 0.0
        st.gamma_511kev_cps = 0.0
        st.thermal_surplus_mw = 0.0
        st.current_snapshot = self._engine._build_visual_snapshot(alq.config, st, phase_rad=0.0)

        metrics = {
            "Apparent_Tm_C": round(observed_tm, 1) if observed_tm is not None else "N/A",
            "Transition": cooperativity,
            "Sample_Post_Status": "RUINED (Heat-denatured)",
        }
        tm_str = f"{metrics['Apparent_Tm_C']} °C" if observed_tm is not None else "N/A (no melt peak)"
        log = (
            f"[DSF | {aliquot_id}] Apparent Tm = {tm_str} | {cooperativity} | "
            "WARNING: Destructive assay completed — sample tube permanently RUINED."
        )
        annotations = []
        if observed_tm is not None:
            tm_y = float(fluor[int(np.argmin(np.abs(temps - observed_tm)))])
            annotations.append({"x": observed_tm, "y": tm_y, "text": f"Tm ≈ {observed_tm:.1f} °C"})

        return InstrumentReading(
            instrument_name="DSF",
            aliquot_id=aliquot_id,
            title=f"DSF Thermal Melt Curve — {aliquot_id} [SAMPLE DESTROYED]",
            x_label="Temperature (°C)",
            y_label="SYPRO Fluorescence (RFU)",
            x_data=temps,
            y_data=fluor,
            secondary_y_data=df_dt,
            secondary_y_label="dF/dT (RFU/°C)",
            annotations=annotations,
            summary_metrics=metrics,
            log_message=log,
            aliquot_status_after=alq.status,
        )

    # ------------------------------------------------------------------
    # 4. Catalytic / Electrochemical Activity Assay — High Load Can Inactivate
    # ------------------------------------------------------------------

    def run_activity_assay(
        self,
        aliquot_id: str,
        substrate_conc: float = 10.0,
        temp: float = 25.0,
        ph: float = 7.4,
    ) -> InstrumentReading:
        """Measure time-resolved catalytic absorbance/current slope (0-60 s).

        Harsh assay conditions (extreme T, pH, or excessive substrate load)
        can irreversibly inactivate the sample mid-run!
        """
        alq = self._engine._get_aliquot(aliquot_id)
        if alq.status == "RUINED":
            raise InstrumentOperationError(
                f"Aliquot '{aliquot_id}' is RUINED and cannot run an activity assay."
            )

        self._engine.sim_time_fs += 5.0e6  # +5 ns
        st = alq._state
        time_s = np.linspace(0.0, 60.0, 121)

        # Evaluate assay condition harshness
        tm_margin = st.apparent_tm_c - float(temp)
        ph_dist = max(0.0, 4.5 - float(ph), float(ph) - 10.0)
        overload = max(0.0, float(substrate_conc) - 65.0) / 35.0
        harsh_thermal = tm_margin < 4.0
        harsh_ph = ph_dist > 0.8
        harsh_overload = overload > 0.5 and st.exhaust_efficiency < 0.65

        inactivated_during_run = False

        if st.is_dead:
            # Inactive dead sample: flat baseline with instrument drift + noise
            signal = 0.04 + 0.0002 * time_s + self._rng.normal(0.0, 0.012, size=time_s.shape)
            initial_slope = float((signal[20] - signal[0]) / max(1e-6, time_s[20] - time_s[0]))
            kcat_proxy = 0.0
        else:
            # Michaelis-Menten saturation + pH/Temp kinetics modulation
            km = 4.5
            mm_frac = float(substrate_conc) / (km + max(0.01, float(substrate_conc)))
            ph_factor = math.exp(-((float(ph) - 7.4) / 2.2) ** 2)
            t_factor = float(np.clip(0.55 + 0.022 * (float(temp) - 10.0), 0.25, 2.2))
            base_rate = st.hydrolysis_rate_umol_min * mm_frac * ph_factor * t_factor
            # Convert to absorbance/current slope (mA / s or dA/s scaled cleanly)
            v0 = 0.014 * base_rate

            if harsh_thermal or harsh_ph or harsh_overload:
                # Sample denatures/oxidizes mid-assay! Curve rolls over exponentially.
                inactivated_during_run = True
                tau_death = float(np.clip(14.0 - 4.0 * ph_dist - 5.0 * overload, 4.5, 18.0))
                signal = 0.05 + v0 * tau_death * (1.0 - np.exp(-time_s / tau_death)) + self._rng.normal(0.0, 0.018, size=time_s.shape)

                # Permanently apply irreversible inactivation to this aliquot!
                if harsh_overload and not harsh_thermal and not harsh_ph:
                    st.oxidation_damage = max(1.05, st.oxidation_damage + 0.9)
                    self._engine._trigger_oxidation_failure(st, alq.config)
                else:
                    self._engine._trigger_aggregation_failure(
                        st,
                        alq.config,
                        f"Irreversible inactivation during harsh activity assay (T={temp}C, pH={ph}, [S]={substrate_conc}mM)",
                    )
                alq.status = "RUINED"
            else:
                # Mild turnover-related fatigue if O* load is moderately high
                tau_fatigue = max(55.0, 240.0 / (0.4 + st.o_radical_load))
                signal = 0.05 + v0 * tau_fatigue * (1.0 - np.exp(-time_s / tau_fatigue)) + self._rng.normal(0.0, 0.012, size=time_s.shape)
                # Slight cumulative wear on active sample
                if st.o_radical_load > 0.55:
                    st.oxidation_damage += 0.12 * (st.o_radical_load - 0.55)
                    if st.oxidation_damage >= 1.0:
                        self._engine._trigger_oxidation_failure(st, alq.config)

            initial_slope = float((signal[15] - signal[0]) / max(1e-6, time_s[15] - time_s[0]))
            kcat_proxy = float(max(0.0, initial_slope / 0.014))

        metrics = {
            "Initial_Slope_per_s": round(initial_slope, 4),
            "Apparent_Activity_umol_min": round(kcat_proxy, 2),
            "Conditions": f"[S]={substrate_conc} mM, T={temp}°C, pH={ph}",
            "Mid_Run_Decay": "YES (Sample inactivated!)" if inactivated_during_run else "No",
        }
        log = (
            f"[Activity | {aliquot_id}] Slope = {metrics['Initial_Slope_per_s']} a.u./s "
            f"(~{metrics['Apparent_Activity_umol_min']} µmol/min) at {metrics['Conditions']}"
            + (" | ALERT: Harsh load caused irreversible mid-run inactivation!" if inactivated_during_run else "")
        )
        return InstrumentReading(
            instrument_name="Activity",
            aliquot_id=aliquot_id,
            title=f"Catalytic / Electrochemical Kinetics — {aliquot_id}",
            x_label="Time (s)",
            y_label="Absorbance / Current Signal (a.u.)",
            x_data=time_s,
            y_data=signal,
            summary_metrics=metrics,
            log_message=log,
            aliquot_status_after=alq.status,
        )

    # ------------------------------------------------------------------
    # 5. Gas Chromatography - Mass Spectrometry (GC-MS) — Stress-Test Probe
    # ------------------------------------------------------------------

    def run_gas_chromatography_ms(self, aliquot_id: str) -> InstrumentReading:
        """Detect O2 / H2 evolution rates and 2H (deuterium) isotopic abundance anomaly."""
        alq = self._engine._get_aliquot(aliquot_id)
        if alq.status == "RUINED":
            raise InstrumentOperationError(
                f"Aliquot '{aliquot_id}' is RUINED and has no active headspace gas output."
            )

        self._engine.sim_time_fs += 2.0e6
        st = alq._state

        # Mass-to-charge grid m/z = 1..36
        mz = np.arange(1, 37, dtype=float)
        counts = self._rng.uniform(8.0, 24.0, size=mz.shape)  # electronic background

        # Ambient H2O vapor trace (m/z = 18) and N2 headspace carrier (m/z = 28)
        counts[17] += 180.0 + self._rng.normal(0, 8.0)   # m/z=18 H2O
        counts[27] += 95.0 + self._rng.normal(0, 5.0)    # m/z=28 N2 trace

        # Natural deuterium baseline (VSMOW = 155.76 ppm) + accumulated excess
        d_excess_obs = max(0.0, st.deuterium_excess_ppm + float(self._rng.normal(0.0, 2.2)))
        total_d_ppm = 155.76 + d_excess_obs

        if st.is_dead:
            o2_rate = max(0.0, float(self._rng.normal(0.15, 0.08)))
            h2_rate = max(0.0, float(self._rng.normal(0.12, 0.08)))
            # Note: previously accumulated 2H in sealed headspace can still show faint trace if it existed before death
        else:
            o2_rate = max(0.0, float(st.o2_evolution_rate_umol_min + self._rng.normal(0.0, 0.45)))
            h2_rate = max(0.0, float(st.h2_evolution_rate_umol_min + self._rng.normal(0.0, 0.55)))

        # Populate characteristic mass peaks
        counts[1] += 18.0 * h2_rate + self._rng.normal(0, 3.0)               # m/z=2 H2
        counts[31] += 24.0 * o2_rate + self._rng.normal(0, 3.5)              # m/z=32 O2
        # m/z=3 (HD) and m/z=19 (HDO) scale sharply with 2H isotopic anomaly!
        counts[2] += 14.0 + 4.8 * d_excess_obs + self._rng.normal(0, 2.5)    # m/z=3 HD
        counts[3] += 8.0 + 1.15 * d_excess_obs + self._rng.normal(0, 1.5)    # m/z=4 D2 / 4He trace
        counts[18] += 12.0 + 2.4 * d_excess_obs + self._rng.normal(0, 2.0)   # m/z=19 HDO
        counts = np.clip(counts, 0.0, None)

        metrics = {
            "O2_Evolution_umol_min": round(o2_rate, 2),
            "H2_Evolution_umol_min": round(h2_rate, 2),
            "2H_Isotope_ppm": round(total_d_ppm, 1),
            "Delta_2H_Anomaly_ppm": round(d_excess_obs, 1),
        }
        log = (
            f"[GC-MS | {aliquot_id}] O2 = {metrics['O2_Evolution_umol_min']} µmol/min | "
            f"H2 = {metrics['H2_Evolution_umol_min']} µmol/min | "
            f"2H Abundance = {metrics['2H_Isotope_ppm']} ppm (Δ2H = +{metrics['Delta_2H_Anomaly_ppm']} ppm)"
        )
        annotations = [
            {"x": 2.0, "y": float(counts[1]), "text": "H2 (m/z 2)"},
            {"x": 3.0, "y": float(counts[2]), "text": "HD (m/z 3)"},
            {"x": 32.0, "y": float(counts[31]), "text": "O2 (m/z 32)"},
        ]
        return InstrumentReading(
            instrument_name="GC-MS",
            aliquot_id=aliquot_id,
            title=f"Headspace GC-MS Spectrum — {aliquot_id}",
            x_label="Mass-to-Charge Ratio (m/z)",
            y_label="Ion Intensity (counts)",
            x_data=mz,
            y_data=counts,
            plot_kind="stem",
            annotations=annotations,
            summary_metrics=metrics,
            log_message=log,
            aliquot_status_after=alq.status,
        )

    # ------------------------------------------------------------------
    # 6. High-Purity Germanium (HPGe) Gamma Spectrometer — 511 keV Probe
    # ------------------------------------------------------------------

    def run_gamma_spectrometer(self, aliquot_id: str) -> InstrumentReading:
        """Monitor 511 keV positron-annihilation photopeak & micro-calorimetric power."""
        alq = self._engine._get_aliquot(aliquot_id)
        if alq.status == "RUINED":
            raise InstrumentOperationError(
                f"Aliquot '{aliquot_id}' is RUINED and unavailable for HPGe counting."
            )

        self._engine.sim_time_fs += 2.0e6
        st = alq._state

        # Energy bins from 50 to 950 keV (1.5 keV per channel)
        energies_kev = np.linspace(50.0, 950.0, 601)
        # Natural ambient gamma background + Compton continuum
        bg_mean = 18.0 * np.exp(-energies_kev / 290.0) + 3.2
        # Faint natural 609 keV Bi-214 environmental background peak
        bg_mean += 4.5 * np.exp(-0.5 * ((energies_kev - 609.3) / 3.0) ** 2)

        if st.is_dead:
            cps_511 = 0.0
            thermal_mw = max(0.0, float(self._rng.normal(0.0, 0.04)))
        else:
            cps_511 = max(0.0, float(st.gamma_511kev_cps))
            thermal_mw = float(st.thermal_surplus_mw + self._rng.normal(0.0, 0.08))

        # 511 keV annihilation peak (HPGe FWHM ~ 2.4 keV => sigma ~ 1.02 keV, widened slightly for 1.5 keV bin grid)
        # Plus Compton edge at ~340.7 keV when 511 keV flux is present
        peak_511 = (cps_511 * 12.5) * np.exp(-0.5 * ((energies_kev - 511.0) / 3.2) ** 2)
        compton_511 = (cps_511 * 0.45) / (1.0 + np.exp((energies_kev - 340.7) / 14.0))

        expected_counts = np.clip(bg_mean + peak_511 + compton_511, 0.1, None)
        # Realistic Poisson counting statistics
        spectrum = self._rng.poisson(expected_counts).astype(float)

        # Estimate net 511 keV signal over ROI [501, 521] keV minus adjacent background
        roi_mask = (energies_kev >= 501.0) & (energies_kev <= 521.0)
        bg_mask = ((energies_kev >= 470.0) & (energies_kev <= 495.0)) | (
            (energies_kev >= 527.0) & (energies_kev <= 552.0)
        )
        bg_per_bin = float(np.mean(spectrum[bg_mask]))
        net_511_counts = float(np.sum(spectrum[roi_mask]) - bg_per_bin * np.sum(roi_mask))
        sigma_bg = math.sqrt(max(1.0, bg_per_bin * float(np.sum(roi_mask))))
        snr_sigma = net_511_counts / sigma_bg
        est_cps = max(0.0, net_511_counts / 65.0)

        metrics = {
            "Net_511keV_CPS": round(est_cps, 2),
            "Peak_511keV_SNR_sigma": round(snr_sigma, 1),
            "Thermal_Surplus_mW": round(thermal_mw, 3),
            "Background_Mean_cnt": round(bg_per_bin, 1),
        }
        log = (
            f"[HPGe Gamma | {aliquot_id}] 511 keV Net Rate = {metrics['Net_511keV_CPS']} cps "
            f"(SNR = {metrics['Peak_511keV_SNR_sigma']}σ) | "
            f"Calorimetric Surplus = {metrics['Thermal_Surplus_mW']:+.3f} mW"
        )
        idx_511 = int(np.argmin(np.abs(energies_kev - 511.0)))
        annotations = [
            {
                "x": 511.0,
                "y": float(spectrum[idx_511]),
                "text": f"511 keV ({metrics['Peak_511keV_SNR_sigma']}σ)",
            }
        ]
        return InstrumentReading(
            instrument_name="Gamma-HPGe",
            aliquot_id=aliquot_id,
            title=f"HPGe Gamma-Ray Spectrum — {aliquot_id}",
            x_label="Photon Energy (keV)",
            y_label="Counts / Channel (60 s live time)",
            x_data=energies_kev,
            y_data=spectrum,
            annotations=annotations,
            summary_metrics=metrics,
            log_message=log,
            aliquot_status_after=alq.status,
        )
