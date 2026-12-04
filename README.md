# 🛰️ CubeSat Cold-Gas & Resistojet Thruster Virtual Lab
**AME 310 — Engineering Thermodynamics (Category 6 Project)**

An interactive Streamlit web application that models the coupled transient thermodynamics, choked compressible flow, nozzle/valve freezing, and orbital Hohmann transfer performance of a 3U CubeSat cold-gas & resistojet propulsion system.

---

## ✨ Key Features

### 1. Four Interactive Lab Modes
* **Free-Play Mode:** Explore unregulated blowdown, regulated thrust plateaus, resistojet heating, and nozzle freeze scenarios with quick presets (**Baseline**, **Resistojet**, **Freeze Risk**) and a **6-Step Guided Component Walkthrough** with live LaTeX equations and completion checks.
* **Mission Mode (Two-Stage Hohmann Transfers):** Fly 4 escalating orbital transfer missions with locked spacecraft bus constraints, mid-mission apogee coast telemetry, Burn 2 command uplink, real-time failure diagnostics, and an optional pre-collapsed **Hohmann Transfer Orbital Mechanics Math** reference.
* **Comparison Mode:** Save any two Free-Play configurations as **Case A** and **Case B** to compare key performance metrics side-by-side and overlay any telemetry curve (including $`\eta_N(t)`$, $`T^*`$, and open throat area %).
* **Validation Audit:** Quantitative **First Law** control-volume energy conservation audit ($`U_2 - U_1 = Q_{\text{in}} - E_{\text{out}}`$) and **Second Law** entropy generation verification ($`\dot{S}_{\text{gen}} \ge 0`$) across all burn and coast phases.

### 2. Synchronized 2D & 3D Live Telemetry Players
Available in both **Free-Play Mode** and **Mission Mode** via lazy-loaded segmented controls:
* **2D Live Thruster Schematic (`visuals/live_player.py`):** HTML5 Canvas schematic showing live tank/pipe temperature coloring, valve freeze alerts, resistojet heater glow, nozzle throat frost collar, and dynamic exhaust plume.
* **3D Thermal CubeSat (`visuals/cubesat_3d.py`):** Interactive Three.js 3U CubeSat with drag-to-rotate/zoom orbit camera, toggleable 3D callout labels, thermal color mapping (180 K–420 K), and live 3D frost buildup on the valve and nozzle throat.
* **6 Synchronized Live Plots:** Tank Pressure $`P(t)`$, Tank Temperature $`T(t)`$, Thrust $`F(t)`$ (nominal vs. plugged), Cumulative $`\Delta v`$, Effective Nozzle Efficiency $`\eta_N(t)`$, and Throat Static Temperature $`T^*`$ & Open Area %.
* **True Real-Time Playback & Coast Warp:** `1×` runs at true real time with `0.5×`–`25×` speed scaling, manual Play start, and automatic **adaptive coast-phase fast-forward** (`⏩ COAST`) that warps through 45-minute orbital coasts to visualize nozzle thawing before clamping cleanly at Burn 2 ignition.

---

## 🔬 Thermodynamic & Physical Modeling

| Subsystem | Control Volume Model | Key Governing Equations |
| :--- | :--- | :--- |
| **Propellant Tank** | Transient, Variable-Mass Open System (`scipy.integrate.solve_ivp`) | $`\frac{d(mu)}{dt} = \dot{Q}_{\text{wall}} - \dot{m}h_{\text{tank}}, \quad P = \frac{mRT}{V}`$ |
| **Pressure Regulator** | Adiabatic, Isenthalpic SSSF Throttling Valve | $`h_{\text{in}} = h_{\text{out}}, \quad \dot{S}_{\text{gen}} = \dot{m}R \ln(P_{\text{in}}/P_{\text{out}}) > 0`$ |
| **Resistojet Heater** | Isobaric SSSF Electrical Heat Addition | $`\dot{Q}_{\text{heater}} = \dot{m}c_p(T_{0,\text{noz}} - T_{\text{tank}})`$ |
| **Supersonic Bell Nozzle** | Choked SSSF Expansion to Vacuum | $`F = \dot{m}v_e + P_e A_e, \quad v_e = \sqrt{\eta_N}\,M_e\sqrt{\gamma R T_e}`$ |
| **Throat Freezing & Thawing** | Transient Frost Plugging ($`\alpha = A^*/A^*_0`$) & Coast Soakback | $`\frac{d\alpha}{dt} = -k_{\text{ice}}\alpha(T_{\text{freeze}} - T^*), \quad \eta_{N,\text{eff}}(t) = \eta_{N,0}(0.55 + 0.45\alpha(t))`$ |

* **Numerical Safeguards:** Terminal empty-tank `solve_ivp` events and residual mass/pressure cutoffs ($`m_{\min} = 10^{-3}\text{ kg}`$, $`P_{\min} = 0.05\text{ MPa}`$) prevent division-by-zero thermal singularities during full tank depletion.
* **Coast-Phase Recovery:** When the valve closes ($`\dot{m} = 0`$), bus thermal soakback warms the nozzle and residual throat frost sublimates into vacuum (faster in sunlight, slower in eclipse).

---

## 📁 Repository Structure

```text
cubesat_thruster_ame310/
├── app.py                        # Main Streamlit application & UI routing
├── thermo_engine/
│   ├── fluid_props.py            # Ideal-gas propellant properties (N2, He, Ar, etc.)
│   ├── tank_transient.py         # Transient tank ODE solver & Hohmann burn/coast engine
│   ├── freezing.py               # Throat frost plugging, efficiency loss & coast thawing
│   ├── hohmann.py                # Vis-viva Hohmann transfer Δv & coast time calculator
│   └── validation.py             # First Law energy & Second Law entropy audits
├── visuals/
│   ├── live_player.py            # 2D HTML5 Canvas thruster + 6 live telemetry plots
│   ├── cubesat_3d.py             # 3D Three.js thermal CubeSat + 6 live telemetry plots
│   ├── animations.py             # Plotly orbital Hohmann transfer animation
│   └── plots.py                  # Comparison overlay & First Law energy balance charts
├── game/
│   ├── guided_tour.py            # 6-step Guided Component Walkthrough definitions
│   └── missions.py               # 4 engineering missions, constraints & scoring logic
├── requirements.txt
└── README.md
```

---

## 🚀 Running Locally

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/](https://github.com/)<your-username>/cubesat_thruster_ame310.git
   cd cubesat_thruster_ame310
   ```
2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Launch the Streamlit app:**
   ```bash
   streamlit run app.py
   ```