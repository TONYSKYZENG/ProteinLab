# 03 · Simulated Instrument Diagnostics & Experimental Debugging Manual

In ProteinLab, underlying physical ground truth ($\Delta G$, RMSD, `is_aggregated`, `is_oxidized`, `is_carbonized`, `GT_SUCCESS`) is **strictly hidden** from the instrument interface by default. Like a real structural biologist or nuclear physicist, you must cross-reference six noisy simulated instruments to deduce the sample's true physical state.

---

## 1. Quick Reference for the Six Laboratory & Nuclear Instruments

| Instrument | Sample Cost | Core Observables | Typical Healthy Signal | Typical Failure / Anomaly Signal |
| :--- | :--- | :--- | :--- | :--- |
| **DLS (Dynamic Light Scattering)** | Non-destructive | Hydrodynamic radius $R_h$ (nm), PDI | **Sharp 3.5 ~ 8.5 nm single peak**, `PDI < 0.22` | **Broad 1500 ~ 4000 nm multimodal peak** + high noise floor + `PDI > 0.65` (aggregation or carbonization); **15 ~ 85 nm broad peak + 2 nm fragments** (radical oxidative cleavage) |
| **CD (Circular Dichroism)** | Non-destructive | 190–260 nm molar ellipticity $[\theta]$ | $\alpha$-helix: **clear dual negative peaks at 208 nm & 222 nm** (positive at 193 nm); $\beta$-sheet: **negative peak at 218 nm** | Oxidative collapse to **200 nm strong negative peak (random coil)**; precipitation/carbonization shows a **flat noisy baseline** due to light scattering |
| **DSF (Thermal Melt)** | **DESTRUCTIVE!** | 25–95 °C SYPRO fluorescence $F(T)$ & $dF/dT$ | Flat low-T baseline, sharp sigmoidal cooperative transition, $dF/dT$ peak yields apparent **$T_m$ (e.g., 65–90 °C)** | Abnormally high initial fluorescence with no cooperative peak (already denatured/precipitated). **Warning: tube becomes permanently `RUINED` after measurement!** |
| **Catalytic / Enzyme Kinetics** | **High-load inactivation risk** | 0–60 s absorbance / current slope | Steady linear rise (apparent activity `> 10 µmol/min`) | Dead samples give a flat noisy baseline; near $T_m$, extreme pH, or high substrate load without an exhaust channel, the curve **bends flat mid-assay and permanently ruins the tube** |
| **GC-MS** | Non-destructive | $m/z$ 1–36 peaks, $O_2/H_2$ rates, $^2\text{H}$ abundance | Scenario 1: $m/z=32\,(O_2)$ & $m/z=2\,(H_2)$ well above background; Scenario 2: **$m/z=3\,(HD)$ & $m/z=19\,(HDO)$ surge, $\Delta ^2\text{H}$ well above natural 155.76 ppm** | $O_2/H_2 \to 0$ (inactivated structure or insufficient field/coordination); $\Delta ^2\text{H} \approx 0$ (no $p\text{-}p$ fusion triggered) |
| **HPGe Gamma Spectrometer** | Non-destructive | 50–950 keV gamma counts & µcal thermal power excess | Scenario 2 fusion success: sharp high-SNR positron-annihilation photopeak at **$511\text{ keV}$** (`SNR > 5σ`) plus positive mW-level thermal excess | Only exponential environmental background + weak 609 keV background peak; no statistically significant 511 keV peak |

---

## 2. Standard Blind-Testing Workflow (Conserving Sample Budget)

Each experimental round defaults to **5 synthesis batches** (5 independent aliquot tubes `B01-T01 ~ B01-T05` per batch). Follow this sequence to conserve tubes:

1. **Step 1 (Non-destructive QC)**: Run **DLS** + **CD** on `T01` first.
   - If DLS immediately spikes to `1500~4000 nm` and CD flattens $\implies$ **aggregation/precipitation** occurred right at synthesis! Do not waste steps advancing time—check sequence GRAVY, 3D helix clashes, and buffer temperature/pH immediately.
2. **Step 2 (Thermal Stability Calibration, sacrifice 1 tube)**: Run **DSF Melt** on dedicated sacrifice tube `T05` to measure apparent $T_m$ (`T05` becomes `RUINED`, but you establish the safe temperature ceiling).
3. **Step 3 (Kinetics & Time-Advancement Testing)**: Click **[Advance Time (+10 fs)]** / **[Advance Time (+10 ns)]** on `T01`, then re-run **DLS / CD / Kinetics / GC-MS / HPGe**.
   - If DLS is normal (~5 nm) right after synthesis but degrades to 20–70 nm and CD collapses to a 200 nm negative peak after a few `+10 ns` steps $\implies$ **Singlet oxygen radical ($O^\bullet$) oxidative disintegration**! Verify `oxygen_exhaust_channel` is enabled, `pore_radius_angstrom` is `1.9~2.4 Å`, conductance is sufficient, and increase `thio_sites`.
   - If HPGe flashes a `511 keV` peak on step 1, then drops to zero after further `+10 ns` steps while DLS jumps to `2000~4000 nm` $\implies$ **511 keV gamma radiation carbonization**! Increase `calcification_sites` armor and `self_repair_rate`.
   - If the structure remains intact and catalysis produces $H_2/O_2$, yet HPGe shows no `511 keV` peak $\implies$ **Quantum phase-locking or spin frustration is out of spec**! Check all four Scenario 2 conditions:
     1. Both `stage=1` planar clamp and `stage=2` vertical `c3_tripod` heavy cluster (`Os/Ir/W` + `Th/Lu/Gd`) present with axial spacing `2.5~5.0 Å`?
     2. `frequency_thz` within `2.5~5.2 THz`?
     3. `stage_phase_delay_fs` within the `18~36 fs` lock-in window?
     4. `spin_frustration_bias_t` high enough (e.g., `≥ 6 T`) to prevent premature $H_2$ bond formation?

---

## 3. Debug Ground-Truth X-Ray Mode

For teaching demonstrations or algorithm verification, enable the **"Debug Ground-Truth"** checkbox at the top of the center panel. It reveals 5 physical status LEDs (`FOLDED`, `AGGREGATED`, `OXIDIZED`, `CARBONIZED`, `GT_SUCCESS`) along with hidden latent observables ($\Delta G$, RMSD, `tblite` $O\text{-}H$ bond order, `QuTiP` wavepacket overlap, $\Delta x$ spread, electron screening $U_e$, oxidation/radiation damage progress, and exact failure reasons). Disable it to return to strict blind scientific mode.
