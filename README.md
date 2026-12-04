# CubeSat Cold-Gas & Resistojet Thruster Virtual Lab (AME 310)

An interactive virtual thermodynamics laboratory modeling a **Category 6 Integrated SSSF + Transient System**: a variable-mass pressurized CubeSat propellant tank coupled to Steady-State Steady-Flow (SSSF) propulsion hardware (optional isenthalpic pressure regulator, optional electrical resistojet heater, and a choked converging-diverging vacuum nozzle).

**Live App:** [Launch Virtual Lab on Streamlit Community Cloud](https://cubesatthrusterame310-lzfcrvyux5qb8kdlqt8q4r.streamlit.app/)

---

## Key Features

* **Free-Play Mode:** Interactive 60 FPS blowdown simulation with quick presets, organized pre-collapsed sidebar controls (*Core Controls*, *Spacecraft Bus*, *Propellant & Thermal Properties*, and *Nozzle Geometry*), and a 5-step Guided Component Walkthrough featuring rendered LaTeX governing equations and live state readouts.
* **Interactive Mission Mode (4 Escalating Hohmann Transfers):**
  * **Two-Stage Flight Loop:** Execute **Step 1 (Burn 1 & Coast)**, review post-coast apogee telemetry, adjust regulator and heater commands via the **Coast-Phase Command Uplink**, and fire **Step 2 (Burn 2)**.
  * **Locked Hardware & Real Constraints:** Per-mission locked bus and orbital parameters (`V_tank`, `P_0`, `T_0`, `m_dry`, `Q_tank_wall`, and nozzle efficiency $\eta_N$ from `0.92` down to `0.84`), evaluated against target $\Delta v$, valve-freeze limits, propellant margin, peak thrust caps, max burn time, and total battery energy (Wh).
  * **Mid-Mission Anomalies:** Dynamic coast-phase faults including a Battery Bus Brownout (Mission 2), Unscheduled Orbital Eclipse (Mission 3), and a Compound Deep-Eclipse + Brownout Fault (Mission 4) requiring active mid-flight retuning.
  * **Stage-by-Stage Orbital Playback:** Interactive Plotly Hohmann transfer animation with dedicated stage controls (`▶ Burn 1`, `▶ Coast`, `▶ Burn 2`, `▶ All`, `⏸`), live thrust-scaled exhaust plumes, freeze-risk color coding, an on-chart thermodynamic HUD, undershot orbit visualization, and Earth eclipse shadows.
  * **Diagnostics & Flight Test Log:** Real-time thermodynamic failure diagnostics explaining why a constraint failed, plus a session Flight Test Log tracking every attempt.
* **Comparison Mode:** Save any two Free-Play runs as **Case A** and **Case B** to overlay $\Delta v$, thrust, pressure, temperature, and $I_{sp}$ trajectories side by side.
* **Validation Audit:** Real-time First Law energy conservation and Second Law entropy generation verification.

---

## Mission Overview

| Mission | Orbit Transfer | Locked $\eta_N$ | Mid-Mission Anomaly | Key Constraints |
| :--- | :---: | :---: | :--- | :--- |
| **Mission 1** — LEO Orbit Raising | 400 → 450 km | `0.92` | None | $T \ge 230\text{ K}$, $F \le 35\text{ N}$, $t \le 160\text{ s}$, $E \le 1.80\text{ Wh}$ |
| **Mission 2** — Power-Limited Hohmann | 400 → 500 km | `0.88` | Battery Bus Brownout (Burn 2 heater $\le 20\text{ W}$) | $T \ge 230\text{ K}$, $F \le 20\text{ N}$, $t \le 180\text{ s}$, $E \le 1.40\text{ Wh}$ |
| **Mission 3** — Rapid Burn Freeze Guard | 400 → 435 km | `0.85` | Orbital Eclipse ($\dot{Q}_{\text{wall}} = 0\text{ W}$) | $T \ge 245\text{ K}$, $F \le 25\text{ N}$, $t \le 140\text{ s}$, Reserve $\ge 15\%$ |
| **Mission 4** — Deep-Eclipse Compound Fault | 400 → 480 km | `0.84` | Eclipse ($\dot{Q}_{\text{wall}} = 0\text{ W}$) + Brownout (Burn 2 heater $\le 15\text{ W}$) | $T \ge 240\text{ K}$, $F \le 18\text{ N}$, $t \le 150\text{ s}$, $E \le 1.20\text{ Wh}$ |

---

## Verification Summary

| Benchmark | Acceptance Criterion | Measured Result | Status |
| :--- | :--- | :--- | :--- |
| First Law Energy Conservation | Relative Error $< 10^{-5}$ | $3.58 \times 10^{-10}$ ($0.0001\text{ J}$) | PASS |
| Second Law (SSSF Nozzle) | $\min(\dot{S}_{\text{gen}}) \ge 0\text{ W/K}$ | $11.60\text{ W/K}$ | PASS |
| Analytical Isentropic Blowdown | Max Temp Rel. Error $< 10^{-5}$ | $1.26 \times 10^{-10}$ ($3.23 \times 10^{-8}\text{ K}$) | PASS |
| ODE Solver Tolerance Stability | Baseline vs. Fine Diff $< 10^{-4}$ | $1.25 \times 10^{-10}$ | PASS |

---

## Run Locally

```bash
git clone [https://github.com/samleews/CubeSat_Thruster_AME310.git](https://github.com/samleews/CubeSat_Thruster_AME310.git)
cd CubeSat_Thruster_AME310
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

---

## Repository Structure

```text
├── app.py                  # Main Streamlit application & two-stage mission workflow
├── requirements.txt        # Python dependencies
├── thermo_engine/          # Ideal-gas properties, SSSF nozzle, transient ODE solver, validation
├── visuals/                # Live Canvas player, Plotly dashboards, stage-controlled Hohmann animations
└── game/                   # Guided component walkthrough & 4-mission definitions/diagnostics
```