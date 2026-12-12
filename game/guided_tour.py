import numpy as np
import streamlit as st

GUIDED_STEPS = [
    {
        "title": "Step 1 of 6 — Pressurized Tank (Unregulated Blowdown)",
        "summary": (
            "Start with the simplest configuration: a pressurized cold-gas tank venting directly through a nozzle. "
            "Watch the **3D Thermal CubeSat** and live telemetry plots below as tank pressure, gas density, "
            "and temperature drop together during expansion."
        ),
        "component_name": "Variable-Mass Propellant Tank",
        "cv_type": "Transient Control Volume (Unsteady, Variable Mass)",
        "equation": r"\frac{d(m u)}{dt} = \dot{Q}_{\text{wall}} - \dot{m} h_{\text{tank}}, \qquad P = \frac{m R T}{V}",
        "physics": (
            "As propellant leaves the tank, the remaining gas expands to fill the fixed volume $V$. "
            "Without enough ambient wall heat ($\\dot{Q}_{\\text{wall}}$), this expansion cools the gas rapidly, "
            "causing both tank pressure $P(t)$ and thrust $F(t)$ to decay over time."
        ),
        "live_metrics": lambda res, cfg: (
            f"Final P = **{res['P'][-1]/1e6:.2f} MPa** | "
            f"Min Tank T = **{res['T'].min():.1f} K** | "
            f"Peak Thrust = **{res['F'].max():.2f} N**"
        ),
        "check": lambda cfg: (not cfg["use_regulator"]) and (not cfg["use_heater"]),
        "prompt": "Click **⚡ Apply Step Setup** above (or turn off Regulator & Heater) and press **▶ Play** to observe unregulated blowdown.",
        "hint": "Click ⚡ Apply Step Setup at the top-right of this card, or click 🔄 Reset to Defaults in the left sidebar.",
    },
    {
        "title": "Step 2 of 6 — Pressure Regulator (Flattening Thrust)",
        "summary": (
            "Unregulated blowdown creates a huge initial thrust spike that can damage delicate CubeSat payloads. "
            "A **Pressure Regulator** throttles the gas to a steady downstream pressure."
        ),
        "component_name": "Isenthalpic Pressure Regulator",
        "cv_type": "SSSF Control Volume (Throttling Valve, Adiabatic)",
        "equation": r"h_{\text{in}} = h_{\text{out}} \implies T_{\text{out}} = T_{\text{in}} \quad (\text{Ideal Gas}), \qquad \dot{S}_{\text{gen}} = \dot{m} R \ln\!\left(\frac{P_{\text{in}}}{P_{\text{out}}}\right) > 0",
        "physics": (
            "Throttling drops the pressure feeding the nozzle while keeping enthalpy constant. "
            "This caps peak thrust $F(t)$ to a flat plateau and lowers mass flow rate $\\dot{m}$, "
            "which slows down adiabatic cooling in the tank."
        ),
        "live_metrics": lambda res, cfg: (
            f"Regulator = **{'ON' if cfg['use_regulator'] else 'OFF'}** | "
            f"Peak Thrust = **{res['F'].max():.2f} N** | "
            f"Min Tank T = **{res['T'].min():.1f} K**"
        ),
        "check": lambda cfg: bool(cfg["use_regulator"]),
        "prompt": "Click **⚡ Apply Step Setup** above (or toggle **Enable Pressure Regulator** ON in the sidebar) and watch the thrust profile flatten out.",
        "hint": "Click ⚡ Apply Step Setup at the top-right of this card, or flip Enable Pressure Regulator under Core Controls.",
    },
    {
        "title": "Step 3 of 6 — Resistojet Heater (Boosting Specific Impulse)",
        "summary": (
            "Cold-gas thrusters are simple but have low exhaust velocity. Adding an electrical **Resistojet Heater** "
            "upstream of the nozzle raises stagnation temperature $T_0$, increasing specific impulse ($I_{sp}$) and $\\Delta v$."
        ),
        "component_name": "Electrical Resistojet Heater",
        "cv_type": "SSSF Control Volume (Isobaric Heat Addition)",
        "equation": r"\dot{Q}_{\text{heater}} = \dot{m} c_p (T_{0,\text{noz}} - T_{\text{tank}}), \qquad I_{sp} \propto \sqrt{\frac{T_{0,\text{noz}}}{M}}",
        "physics": (
            "Heating the gas right before the nozzle increases its thermal energy, which converts into higher "
            "kinetic energy during expansion. Higher $I_{sp}$ means you get more $\\Delta v$ per kilogram of propellant."
        ),
        "live_metrics": lambda res, cfg: (
            f"Heater = **{cfg['Q_heater']:.0f} W** | "
            f"Peak $I_{{sp}}$ = **{res['isp'].max():.1f} s** | "
            f"Total $\\Delta v$ = **{res['dv'][-1]:.2f} m/s**"
        ),
        "check": lambda cfg: bool(cfg["use_heater"]) and cfg["Q_heater"] >= 30.0,
        "prompt": "Click **⚡ Apply Step Setup** above (or enable **Resistojet Heater** ≥ 30 W) and watch the helical coil glow and $\\Delta v$ jump.",
        "hint": "Click ⚡ Apply Step Setup at the top-right of this card, or enable Resistojet Heater in Core Controls.",
    },
    {
        "title": "Step 4 of 6 — Nozzle Freezing, Efficiency Loss & 3D Thermal Model",
        "summary": (
            "When gas expands rapidly through the nozzle throat, static temperature $T^*$ drops sharply. "
            "If $T^*$ falls below the freezing threshold ($215\\text{ K}$), frost collars begin **plugging the throat**, "
            "increasing boundary-layer and shock losses that **degrade real-time nozzle efficiency $\\eta_N(t)$** and thrust."
        ),
        "component_name": "Choked Nozzle, Frost Plugging & Efficiency Degradation",
        "cv_type": "SSSF Nozzle + Transient Ice-Buildup State",
        "equation": (
            r"T^* = T_{0,\text{noz}}\left(\frac{2}{\gamma + 1}\right), \qquad "
            r"\frac{d\alpha}{dt} = -k_{\text{ice}}\,\alpha\,(T_{\text{freeze}} - T^*), \qquad "
            r"\eta_{N,\text{eff}}(t) = \eta_{N,0}\,(0.55 + 0.45\,\alpha(t))"
        ),
        "physics": (
            "Here $\\alpha(t) = A^*(t)/A^*_0$ is the open throat area fraction. As frost accumulates below $T_{\\text{freeze}}$, "
            "wall roughness and oblique shocks off the ice collar disrupt the designed expansion profile, dragging down "
            "effective nozzle efficiency $\\eta_{N,\\text{eff}}(t)$ alongside thrust. Watch the purple **Effective Nozzle $\\eta_N(t)$** "
            "and green **Open Area %** curves fall together while the 3D frost collar grows."
        ),
        "live_metrics": lambda res, cfg: (
            f"Min Throat $T^*$ = **{float(np.min(res.get('T_throat', res['T']))):.1f} K** | "
            f"Min Open Throat = **{100.0 * float(np.min(res.get('throat_open_frac', [1.0]))):.1f}%** | "
            f"Min $\\eta_N(t)$ = **{100.0 * float(np.min(res.get('eta_eff', [0.92]))):.1f}%**"
        ),
        "check": lambda cfg: cfg["min_T"] < 235.0,
        "prompt": "Click **⚡ Apply Step Setup** above to load a high-flow freeze-risk case, then press **▶ Play** to watch the frost collar grow and $\\eta_N(t)$ drop.",
        "hint": "Click ⚡ Apply Step Setup at the top-right of this card (sets a 2.0 mm throat, 0 W wall heat, and no heater).",
    },
    {
        "title": "Step 5 of 6 — Preventing Freezing (Thermal Mitigation)",
        "summary": (
            "Now fix the freezing failure you just triggered. You can protect the nozzle by **throttling flow** "
            "(enabling the Pressure Regulator or shrinking throat diameter $d^*$) and **adding heat** (Resistojet Heater). "
            "Watch the 3D CubeSat's heater coils glow orange, the frost collar vanish, and $\\eta_N(t)$ stay flat at its nominal value."
        ),
        "component_name": "Integrated Thermal & Flow Control",
        "cv_type": "Coupled Tank–Regulator–Heater–Nozzle System",
        "equation": r"\dot{m} \propto \frac{P_{\text{reg}} A^*}{\sqrt{T_{\text{tank}}}}, \qquad T^* > T_{\text{freeze}} \implies \alpha(t) = 1.0,\; \eta_{N,\text{eff}}(t) = \eta_{N,0}",
        "physics": (
            "Lowering $\\dot{m}$ reduces the rate of adiabatic cooling in the tank, while resistojet heating directly "
            "raises $T^*$ at the throat so $\\alpha(t)$ remains at $100\\%$ and full nozzle efficiency $\\eta_{N,0}$ is preserved. "
            "Balancing burn speed against thermal margin is the core trade-off in Mission Mode."
        ),
        "live_metrics": lambda res, cfg: (
            f"Min Throat $T^*$ = **{float(np.min(res.get('T_throat', res['T']))):.1f} K** | "
            f"Min $\\eta_N(t)$ = **{100.0 * float(np.min(res.get('eta_eff', [0.92]))):.1f}%** | "
            f"Status = **{'NOMINAL' if float(np.min(res.get('throat_open_frac', [1.0]))) > 0.95 else 'PLUGGING'}**"
        ),
        "check": lambda cfg: cfg["min_T"] >= 235.0 and (cfg["use_heater"] or cfg["use_regulator"]),
        "prompt": "Click **⚡ Apply Step Setup** above (or enable Regulator + Heater) until tank temperature stays ≥ 235 K and $\\eta_N(t)$ stays flat.",
        "hint": "Click ⚡ Apply Step Setup at the top-right of this card to clear the freeze warning.",
    },
    {
        "title": "Step 6 of 6 — Trade-Off Comparison & Mission Mode",
        "summary": (
            "Before jumping into **Mission Mode**, expand the collapsed sections in the left sidebar "
            "(**Spacecraft Bus**, **Propellant & Thermal Properties**, and **Nozzle Geometry**) to explore "
            "how hardware choices trade off against each other. Watch how changing propellant gas "
            "($\\text{N}_2$ vs. $\\text{He}$ vs. $\\text{Ar}$), throat diameter ($d^*$), tank pressure, "
            "and ambient wall heating ($\\dot{Q}_{\\text{wall}}$) shifts total $\\Delta v$, peak thrust, "
            "$I_{sp}$, and freeze margins in the summary strip below."
        ),
        "component_name": "System-Level Trade Study",
        "cv_type": "Multi-Case Performance & Conservation Audit",
        "equation": r"\Delta v = I_{sp} g_0 \ln\!\left(\frac{m_{\text{dry}} + m_{p,0}}{m_{\text{dry}} + m_{p,f}}\right)",
        "physics": (
            "Overlaying an unregulated cold-gas run against a regulated resistojet run makes the trade-off between "
            "thrust, burn duration, battery energy, and propellant margin immediately visible."
        ),
        "live_metrics": lambda res, cfg: (
            f"Case A: **{'Saved ✅' if cfg['has_case_a'] else 'Empty'}** | "
            f"Case B: **{'Saved ✅' if cfg['has_case_b'] else 'Empty'}**"
        ),
        "check": lambda cfg: cfg["has_case_a"] and cfg["has_case_b"],
        "prompt": (
            "Open the sidebar expanders, test a trade-off (such as switching propellant gas or adjusting "
            "$d^*$ and $P_0$), save two runs as **Case A** and **Case B** to compare in **Comparison Mode** "
            "(or run the **Compare N₂ vs. He vs. Ar** sweep), then click **🚀 Go to Mission Mode**."
        ),
        "hint": "Use the two Save buttons directly above this walkthrough card.",
    },
]