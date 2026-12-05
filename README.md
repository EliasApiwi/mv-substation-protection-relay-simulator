[![CI](https://github.com/iliasskjaja/mv-substation-protection-relay-simulator/actions/workflows/ci.yml/badge.svg)](https://github.com/iliasskjaja/mv-substation-protection-relay-simulator/actions/workflows/ci.yml)

# MV Substation Protection & Relay Coordination Simulator

Engineering-grade Python + Streamlit workstation for a **22 kV / 400 V, 50 Hz radial industrial
substation**. It calculates short-circuit currents to IEC 60909, models two numerical
overcurrent relays to IEC 60255-151, checks current-transformer duty, grades the relays
against each other and against the transformer thermal limit, and shows the fault
oscillography with the breaker trip sequence.

![Single-line diagram](assets/sld.png)

| Tab | What it answers |
|---|---|
| Single-line & busbars | I″k, i_p and S″k at every bus for 3-phase, 2-phase and earth faults |
| TCC coordination | Are R1 and R2 selective at this fault? Where is the transformer damage curve? |
| Trip sequence | Pickup, trip coil and breaker opening in milliseconds, with the DC offset |
| Protection schedule | Relay settings, CT saturation duty, thermal and motor-start checks |

## 1. System architecture

```mermaid
flowchart LR
    G["Utility grid<br/>22 kV · Sk″ = 500 MVA<br/>R/X = 0.1"]
    C1["22 kV XLPE cable<br/>3 × 1×240 mm² Al · 3.0 km"]
    B1(("BUS 1<br/>22 kV"))
    Q0["Q0 · VCB<br/>R1: 50/51/50N/51N<br/>CT1 100/5"]
    T1["T1 · Dyn11<br/>1.6 MVA · 22/0.4 kV<br/>Uk = 6 % · Pn = 16 kW"]
    B2(("BUS 2<br/>400 V"))
    Q1["Q1 · ACB<br/>R2: 50/51/50N/51N<br/>CT2 400/5"]
    C2["400 V XLPE cable<br/>4×240 mm² Cu · 0.15 km"]
    B3(("BUS 3<br/>industrial feeder"))
    M["M1 · 110 kW motor<br/>Ist = 6.5 · In · 1 s"]
    P["Plant loads"]

    G --> C1 --> B1 --> Q0 --> T1 --> B2 --> Q1 --> C2 --> B3
    B3 --> M
    B3 --> P
```

```mermaid
flowchart TB
    subgraph Field
        CT["CTs 400/5 · 5P40"]
        VT["VT 22 kV/110 V"]
        CB["VCB / ACB with trip coil"]
    end
    subgraph Relay room
        R["Numerical relay<br/>51 · 51N · 50"]
        TCS["TCS trip-circuit supervision"]
    end
    subgraph Control
        RTU["RTU / SCADA gateway"]
        SOE["Sequence-of-events log"]
    end
    CT --> R
    VT --> R
    R -->|"trip 110 V DC"| CB
    CB -->|"52a"| TCS
    TCS --> RTU
    R --> RTU
    RTU --> SOE
```

### Single-line schematic (SVG)

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="760" height="330" viewBox="0 0 760 330">
  <rect width="760" height="330" fill="#0b1220"/>
  <line x1="90" y1="40" x2="700" y2="40" stroke="#c9d6ea" stroke-width="6"/>
  <text x="90" y="30" fill="#c9d6ea" font-family="monospace" font-size="13">BUS 1 · 22 kV</text>
  <rect x="20" y="22" width="56" height="36" fill="none" stroke="#f5a524" stroke-width="2"/>
  <text x="24" y="44" fill="#f5a524" font-family="monospace" font-size="11">GRID</text>
  <line x1="76" y1="40" x2="90" y2="40" stroke="#c9d6ea" stroke-width="2"/>
  <line x1="300" y1="40" x2="300" y2="70" stroke="#c9d6ea" stroke-width="2"/>
  <rect x="288" y="70" width="24" height="24" fill="none" stroke="#c9d6ea" stroke-width="2"/>
  <line x1="288" y1="94" x2="312" y2="70" stroke="#c9d6ea" stroke-width="1"/>
  <text x="322" y="86" fill="#c9d6ea" font-family="monospace" font-size="11">Q0 · VCB</text>
  <circle cx="300" cy="112" r="10" fill="none" stroke="#22d3ee" stroke-width="2"/>
  <text x="318" y="116" fill="#22d3ee" font-family="monospace" font-size="11">CT1 100/5</text>
  <rect x="330" y="100" width="150" height="24" fill="#111c2e" stroke="#f5a524" stroke-width="1.5"/>
  <text x="340" y="116" fill="#f5a524" font-family="monospace" font-size="11">R1 · 50/51/50N/51N</text>
  <line x1="300" y1="122" x2="300" y2="150" stroke="#c9d6ea" stroke-width="2"/>
  <circle cx="300" cy="162" r="12" fill="none" stroke="#c9d6ea" stroke-width="2"/>
  <circle cx="300" cy="186" r="12" fill="none" stroke="#c9d6ea" stroke-width="2"/>
  <text x="322" y="166" fill="#c9d6ea" font-family="monospace" font-size="11">T1 · 22/0.4 kV · Dyn11</text>
  <text x="322" y="184" fill="#7d8ca6" font-family="monospace" font-size="10">1.6 MVA · Uk = 6 %</text>
  <line x1="300" y1="198" x2="300" y2="228" stroke="#c9d6ea" stroke-width="2"/>
  <line x1="90" y1="228" x2="700" y2="228" stroke="#c9d6ea" stroke-width="6"/>
  <text x="90" y="218" fill="#c9d6ea" font-family="monospace" font-size="13">BUS 2 · 400 V</text>
  <circle cx="300" cy="248" r="10" fill="none" stroke="#22d3ee" stroke-width="2"/>
  <text x="318" y="252" fill="#22d3ee" font-family="monospace" font-size="11">CT2 400/5</text>
  <rect x="330" y="238" width="150" height="24" fill="#111c2e" stroke="#22d3ee" stroke-width="1.5"/>
  <text x="340" y="254" fill="#22d3ee" font-family="monospace" font-size="11">R2 · 50/51/50N/51N</text>
  <line x1="300" y1="258" x2="300" y2="290" stroke="#c9d6ea" stroke-width="2"/>
  <text x="312" y="278" fill="#7d8ca6" font-family="monospace" font-size="10">400 V cable · 0.15 km</text>
  <line x1="90" y1="300" x2="700" y2="300" stroke="#c9d6ea" stroke-width="6"/>
  <text x="90" y="292" fill="#c9d6ea" font-family="monospace" font-size="13">BUS 3 · industrial feeder</text>
  <circle cx="520" cy="320" r="10" fill="none" stroke="#c9d6ea" stroke-width="2"/>
  <text x="538" y="324" fill="#c9d6ea" font-family="monospace" font-size="11">M1 · 110 kW</text>
</svg>
```

## 2. Network data

| Element | Data |
|---|---|
| Grid | 22 kV, S″k = 500 MVA, R/X = 0.1 |
| 22 kV cable | 3 × XLPE 1×240 mm² Al, 3.0 km, r = 0.161 Ω/km, x = 0.100 Ω/km |
| Transformer T1 | 1.6 MVA, 22/0.4 kV, Dyn11, Uk = 6 %, Pn = 16 kW |
| 400 V cable | XLPE 4×240 mm² Cu, 0.15 km, r = 0.0754 Ω/km, x = 0.080 Ω/km |
| Neutral earthing | 0.05 Ω |
| Motor M1 | 110 kW, In ≈ 200 A, Ist = 6.5 · In for 1 s |
| Relays | R1 CT 100/5 · R2 CT 400/5, both 5P40, 5 A secondary |

## 3. Calculations

### 3.1 IEC 60909 short-circuit currents

Equivalent voltage source at the fault point, voltage factor `c = 1.10` (IEC 60909-0 table 1,
+10 % tolerance band):

```
Z_Q   = c · Un² / S″k                       source impedance
Z_T   = (uk/100) · UrT² / SrT               transformer, referred to the LV side
R_T   = Pkr · UrT² / SrT²                   transformer copper loss
X_T   = √(Z_T² − R_T²)
Z_cab = (r + jx) · L                        cable, positive sequence

I″k   = c · Un / (√3 · |Z1|)                3-phase
I″k2  = c · Un / (|Z1| + |Z2|)              line-to-line, Z2 = Z1  →  0.866 · I″k
I″k1  = √3 · c · Un / |Z1 + Z2 + Z0|        line-to-ground
```

Fault resistance `R_F` is added once for a 3-phase fault, between phases for a line-to-line
fault and as `3·R_F` for a line-to-ground fault. Peak current uses method B:

```
κ  = 1.02 + 0.98 · e^(−3·R/X)
i_p = κ · √2 · I″k
```

Zero-sequence data: source `Z0 = Z1` (solidly earthed 22 kV network), cable `Z0 = 3.5·Z1`,
Dyn11 transformer `Z0 = Z1` on the LV side with the delta blocking the HV zero sequence, plus
`3 · R_neutral`.

### 3.2 IEC 60255-151 inverse-time curves

```
t = TMS · k / ((I / Is)^α − 1)        Is = CT ratio · PSM
```

| Curve | k | α | t at 10 × Is, TMS = 1 |
|---|---|---|---|
| SI · standard inverse | 0.14 | 0.02 | 2.97 s |
| VI · very inverse | 13.5 | 1.0 | 1.50 s |
| EI · extremely inverse | 80 | 2.0 | 0.808 s |
| LTI · long-time inverse | 120 | 1.0 | 13.33 s |
| DT · ANSI 50 | — | — | fixed delay |

The element never operates for `I ≤ Is`. The 50 high-set element (optional) trips at a fixed
delay above `6 · Is`.

### 3.3 Grading

```
Δt = t_upstream − t_downstream ≥ 0.30 s
```

![TCC coordination](assets/tcc_grading.png)

### 3.4 Current transformers

```
K_ssc = I″k / I_1n        must stay below the accuracy limit factor ALF
```

Verdicts are `ok` (below 80 % of ALF), `marginal` (below ALF) and `beyond ALF`.

### 3.5 Thermal and starting limits

```
t_damage = 1250 / (M² − 1) · s        IEEE C57.109 category II, M = I / I_rated
t_start  = 1 s at 6.5 · In            the 51 element must not trip inside it
```

### 3.6 Oscillography

```
i(t) = √2 · I″k · [ sin(ωt + ψ − φ) − e^(−t/τ) · sin(ψ − φ) ]
φ = atan(X/R)      τ = (X/R) / ω
```

with `ψ = 0`, so the DC offset is at its half-wave maximum. The plotted waveform is cut at the
breaker opening.

![Fault oscillography](assets/oscillography.png)

## 4. Worked examples (default settings)

**Fault level.** With the data above, `Z_Q = 1.0648 Ω` and `Z_T = 0.006 Ω` on the LV side:

| Bus | I″k 3ph | i_p | I″k 2ph | I″k 1ph |
|---|---|---|---|---|
| Bus 1 · 22 kV | 9.43 kA | 17.17 kA | 8.17 kA | 7.39 kA |
| Transformer LV · 400 V | 39.22 kA | 87.54 kA | 33.97 kA | 4.93 kA |
| Feeder end · 400 V | 11.43 kA | 18.55 kA | 9.90 kA | 3.29 kA |

**Coordination at a feeder-end 3-phase fault (11.43 kA).**
R2 (CT 400/5, PSM 0.75 → Is = 300 A, VI, TMS 0.30) operates in **109 ms**.
R1 sees `11.43 kA · 0.4/22 = 207.9 A` (CT 100/5, PSM 0.5 → Is = 50 A, SI, TMS 0.15) and
operates in **726 ms**. Grading margin **0.617 s ≥ 0.30 s → selective**.

**CT duty.** R2: `K_ssc = 11430/400 = 28.6 < 40` (ok). R1: `K_ssc = 2.1` (ok).

**Thermal.** R2 clears in 109 ms against a transformer damage time of 53 s at that current.

**Motor start.** At `6.5 · 200 A = 1300 A` R2 needs 1.22 s, so the 1 s start is ridden through.

## 5. Files

| File | Purpose |
|---|---|
| `fault_solver.py` | IEC 60909 network model and fault currents (pure Python, no UI) |
| `protection_relay.py` | IEC 60255 curves, CT checks, grading, trip sequence, damage curve |
| `oscillography.py` | Asymmetrical fault waveform with decaying DC component |
| `plots.py` | SLD, TCC and oscillography figures on the dark palette |
| `app.py` | Streamlit workstation |
| `tests/test_protection.py` | 33 checks on curves, faults, grading, CTs and waveform |
| `scripts/make_assets.py` | Regenerates the three PNGs in `assets/` |

## 6. Setup

```bash
git clone https://github.com/iliasskjaja/mv-substation-protection-relay-simulator.git
cd mv-substation-protection-relay-simulator
python3 -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501.

## 7. Tests

```bash
pip install -r requirements-dev.txt
python3 -m pytest -q        # 33 passed
ruff check .                # All checks passed!
```

The suite pins the published IEC 60255 trip times (SI 2.97 s and VI 1.50 s at 10 × Is), the
`0.866 · I″k` line-to-line relation, the κ formula, the hand-calculated 39.22 kA LV fault,
the grading margin, CT saturation flags, the C57.109 damage curve and the waveform's DC decay.

## 8. Assumptions and limits

- Voltage factor `c = 1.10` at both voltage levels (IEC 60909 table 1, +10 % case).
- The 22 kV network is treated as solidly earthed with `Z0 = Z1`; a resonant-earthed or
  isolated MV network would give far lower single-phase currents.
- Zero-sequence cable factor 3.5 is a typical value, not a manufacturer figure.
- The C57.109 curve is the category II approximation `1250/(M²−1)`, not a full thermal model.
- Motor starting is a single locked-rotor point (6.5 · In, 1 s), not a dynamic start.
- CT checking is steady-state `K_ssc` against ALF; transient dimensioning (`K_td`) is not modelled.
- Arc flash incident energy, distance protection and differential protection are out of scope.
- The model is deterministic: no measurement noise, no CT remanence, no breaker failure.

## 9. References

- IEC 60909-0:2016 — Short-circuit currents in three-phase a.c. systems.
- IEC 60255-151:2009 — Measuring relays: functional requirements for over/under current protection.
- IEC 61869-2:2012 — Instrument transformers: current transformers.
- IEEE C57.109-1993 — Guide for liquid-immersed transformer through-fault-current duration.
- IEC 61936-1 — Power installations exceeding 1 kV a.c.

## License

MIT, see [LICENSE](LICENSE). Author: Iliass Kjaja, electrical engineering and automation student. This is a simulation and teaching project, not a certified engineering tool.
