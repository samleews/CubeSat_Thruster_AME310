# AME 310 — CubeSat Cold-Gas & Resistojet Thruster Virtual Lab

An interactive 3D thermodynamics and orbital mechanics virtual laboratory built with **Streamlit**, **Three.js**, and **SciPy/NumPy**. Explore transient cold-gas blowdown, isenthalpic pressure regulation, electrical resistojet heating, nozzle frost plugging, and two-stage Hohmann orbital transfers in real time.

---

## Key Features

### 1. Free-Play Mode & 6-Step Guided Walkthrough
* **First-Visit Welcome Modal:** Lets new users jump directly into the **Guided Tour**, **Mission Mode**, or **Free Sandbox**.
* **Interactive 3D Thermal CubeSat (`visuals/cubesat_3d.py`):**
  * **COPV Propellant Tank:** Translucent pressure vessel with a volumetric gas cloud and animated gas molecules whose density and thermal speed respond to mass depletion and temperature.
  * **Solenoid / Pressure Regulator Valve:** Machined manifold with live rotating pressure gauge needle, status LED, and ice crystal formation below the valve freeze threshold.
  * **Helical Resistojet Heater:** 6.5-turn 3D helical resistance coil wrapped around an alumina ceramic core inside a translucent quartz shroud, complete with ceramic feedthroughs, power bus leads, and wattage-scaled blackbody glow.
  * **Contoured Bell Nozzle & Exhaust Plume:** Ribbed bell nozzle with dynamic frost collar plugging and a multi-layered volumetric exhaust plume featuring Mach diamonds and streaming particles.
  * **6 Synchronized Live Plots:** Tank Pressure *P*(*t*), Tank Temperature *T*(*t*), Thrust *F*(*t*), Cumulative Δ*v*(*t*), Effective Nozzle Efficiency η<sub>N</sub>(*t*), and Throat Temperature *T*\*(*t*) / Open Area %.
* **Guided Component Walkthrough (`game/guided_tour.py`):** 6-step interactive lab tour with one-click **`⚡ Apply Step Setup`** buttons, collapsible control-volume equations, and a sidebar **`🔄 Reset to Defaults`** button.

### 2. Engineering Mission Mode (`game/missions.py`)
* **4 Escalating Hohmann Transfer Missions** calibrated for **Nitrogen (N<sub>2</sub>)**:
  1. **Mission 1 — LEO Hohmann Orbit Raising** (`400 → 435 km`, baseline regulation & thrust cap).
  2. **Mission 2 — High-Altitude Hohmann (Power-Limited)** (`400 → 465 km`, mid-mission battery bus brownout capping Burn 2 heater at `20 W`).
  3. **Mission 3 — Rapid Burn Freeze Guard (Eclipse)** (`400 → 430 km`, unscheduled orbital eclipse dropping coast wall heating to `0.0 W` with a strict `245 K` seal margin).
  4. **Mission 4 — Deep-Eclipse Compound Fault (Hard Mode)** (`400 → 455 km`, combined `0.0 W` eclipse coast and `15 W` Burn 2 heater cap).
* **3-Step Mission Stepper & Live Pre-Flight Check:** Clear horizontal progression (`① Configure & Burn 1` → `② Apogee Uplink & Burn 2` → `③ Mission Debrief & 3D Replay`) with a live sidebar setup summary and auto-collapsed command uplink after Burn 2.
* **Dual 3D Mission Replays:**
  * **3D Thermal CubeSat:** Dynamically switches regulator and heater coil/plume states between Burn 1, Coast, and Burn 2.
  * **3D Hohmann Orbital Transfer (`visuals/animations.py`):** Procedural rotating 3D Earth, starfield, atmospheric halo, eclipse shadow cone, orbital rings, and an orbiting mini-CubeSat with dynamic cold-gas/resistojet plume switching and high-contrast phase controls (`Burn 1`, `Coast`, `Burn 2`).

### 3. Comparison Mode & Validation Audit
* **Side-by-Side Trade Studies:** Save any Free-Play run as **Case A** or **Case B** to compare Δ*v*, propellant usage, minimum temperature, peak thrust, and *I*<sub>sp</sub> with interactive overlay plots.
* **Quantitative Conservation & Second Law Audit (`thermo_engine/validation.py`):** Verifies First Law energy conservation (relative error < 10<sup>-5</sup>) and Second Law entropy generation (Ṡ<sub>gen</sub> ≥ 0) on the active simulation.

---

## Thermodynamic & Orbital Model Summary

* **Variable-Mass Tank Blowdown:** Unsteady First Law control volume with ideal-gas state equation and ambient wall heating:

$$
\frac{d(m u)}{dt} = \dot{Q}_{\text{wall}} - \dot{m} h_{\text{tank}}, \qquad P = \frac{m R T}{V}
$$

* **Pressure Regulator:** Steady-flow adiabatic isenthalpic throttling with positive entropy generation:

$$
h_{\text{in}} = h_{\text{out}}, \qquad \dot{S}_{\text{gen}} = \dot{m} R \ln\left(\frac{P_{\text{in}}}{P_{\text{out}}}\right) > 0
$$

* **Resistojet Heater:** Isobaric electrical heat addition upstream of the nozzle:

$$
\dot{Q}_{\text{heater}} = \dot{m} c_p \left(T_{0,\text{noz}} - T_{\text{tank}}\right)
$$

* **Choked Nozzle & Frost Plugging:** Supersonic expansion with transient throat ice buildup below *T*<sub>freeze</sub> = 215 K and coupled nozzle efficiency degradation η<sub>N,eff</sub>(*t*).

* **Hohmann Transfer:** Two-impulse vis-viva orbital mechanics for Δ*v*<sub>1</sub>, Δ*v*<sub>2</sub>, and half-orbit coast duration:

$$
t_{\text{coast}} = \pi \sqrt{\frac{a_{\text{tx}}^3}{\mu_\oplus}}
$$

---

## Repository Structure

```text
├── app.py                        # Main Streamlit application & UI routing
├── requirements.txt              # Python dependencies
├── thermo_engine/
│   ├── fluid_props.py            # Propellant thermophysical properties (N2, Ar, He)
│   ├── tank_transient.py         # Transient blowdown & Hohmann mission ODE solvers
│   ├── freezing.py               # Throat frost plugging & nozzle efficiency degradation
│   ├── hohmann.py                # Vis-viva Hohmann transfer target calculator
│   └── validation.py             # First Law & Second Law conservation audits
├── visuals/
│   ├── cubesat_3d.py             # Three.js 3D Thermal CubeSat & 6 live telemetry plots
│   ├── animations.py             # Three.js 3D Earth & Hohmann orbital transfer player
│   └── plots.py                  # Plotly comparison & energy balance charts
└── game/
    ├── guided_tour.py            # 6-step interactive component walkthrough
    └── missions.py               # 4 calibrated engineering missions & scoring engine
```

---

## Quick Start (Local Development)

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Launch the Streamlit app:**
   ```bash
   streamlit run app.py
   ```