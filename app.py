import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from game.guided_tour import render_guided_walkthrough
from game.missions import MISSIONS, evaluate_mission
from thermo_engine.fluid_props import PROPELLANTS, get_propellant
from thermo_engine.freezing import apply_post_freeze_telemetry
from thermo_engine.hohmann import compute_hohmann_targets
from thermo_engine.tank_transient import (
    simulate_freeplay_blowdown,
    simulate_hohmann_mission,
)
from thermo_engine.validation import audit_first_law, audit_second_law
from visuals.cubesat_3d import render_cubesat_3d
from visuals.orbital_plot import render_orbital_transfer

st.set_page_config(
    page_title="CubeSat Propulsion Virtual Lab (AME 310)",
    page_icon="🛰️",
    layout="wide",
)

# --- Default Session State ---
DEFAULTS = {
    "active_mode": "Free-Play Mode",
    "nav_mode": "Free-Play Mode",
    "propellant": "Nitrogen (N2)",
    "P_init_MPa": 20.0,
    "V_tank_L": 4.0,
    "T_init_K": 295.0,
    "m_dry": 12.0,
    "Q_tank_wall": 2.0,
    "d_throat_mm": 1.4,
    "area_ratio": 50.0,
    "eta_nozzle": 0.92,
    "burn_duration": 90.0,
    "use_regulator": False,
    "P_reg_MPa": 5.0,
    "use_heater": False,
    "Q_heater": 25.0,
    "case_a": None,
    "case_b": None,
    "last_mission_key": None,
    "mission_stage": 0,
    "mission_res_b1": None,
    "mission_res_full": None,
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v


def apply_preset(name: str):
    if name == "baseline":
        st.session_state.propellant = "Nitrogen (N2)"
        st.session_state.P_init_MPa = 20.0
        st.session_state.V_tank_L = 4.0
        st.session_state.T_init_K = 295.0
        st.session_state.m_dry = 12.0
        st.session_state.Q_tank_wall = 2.0
        st.session_state.d_throat_mm = 1.4
        st.session_state.area_ratio = 50.0
        st.session_state.eta_nozzle = 0.92
        st.session_state.burn_duration = 90.0
        st.session_state.use_regulator = False
        st.session_state.use_heater = False
    elif name == "resistojet":
        st.session_state.propellant = "Nitrogen (N2)"
        st.session_state.P_init_MPa = 20.0
        st.session_state.V_tank_L = 4.0
        st.session_state.T_init_K = 295.0
        st.session_state.d_throat_mm = 1.4
        st.session_state.burn_duration = 90.0
        st.session_state.use_regulator = True
        st.session_state.P_reg_MPa = 5.0
        st.session_state.use_heater = True
        st.session_state.Q_heater = 50.0
    elif name == "freeze":
        st.session_state.propellant = "Nitrogen (N2)"
        st.session_state.P_init_MPa = 22.0
        st.session_state.V_tank_L = 3.0
        st.session_state.T_init_K = 285.0
        st.session_state.Q_tank_wall = 0.0
        st.session_state.d_throat_mm = 2.0
        st.session_state.burn_duration = 90.0
        st.session_state.use_regulator = False
        st.session_state.use_heater = False


@st.cache_data(show_spinner=False)
def run_cached_freeplay(
    prop_name: str,
    V_tank_L: float,
    P_init_MPa: float,
    T_init_K: float,
    m_dry: float,
    d_throat_mm: float,
    area_ratio: float,
    burn_duration: float,
    eta_nozzle: float,
    use_regulator: bool,
    P_reg_MPa: float,
    use_heater: bool,
    Q_heater: float,
    Q_tank_wall: float,
) -> dict:
    gas = get_propellant(prop_name)
    A_throat = np.pi * (d_throat_mm * 1e-3 / 2.0) ** 2
    res = simulate_freeplay_blowdown(
        gas=gas,
        V_tank=V_tank_L * 1e-3,
        P_init=P_init_MPa * 1e6,
        T_init=T_init_K,
        m_dry=m_dry,
        A_throat=A_throat,
        area_ratio=area_ratio,
        burn_duration=burn_duration,
        eta_nozzle=eta_nozzle,
        use_regulator=use_regulator,
        P_reg_set=P_reg_MPa * 1e6,
        use_heater=use_heater,
        Q_heater=Q_heater,
        Q_tank_wall=Q_tank_wall,
    )
    return apply_post_freeze_telemetry(
        res,
        gamma=gas.gamma,
        cp=gas.cp,
        Q_heater=(Q_heater if use_heater else 0.0),
        eta_nozzle=eta_nozzle,
    )


# --- Header & 1-Click Pill-Style Top Navigation ---
st.title("CubeSat Cold-Gas & Resistojet Thruster Virtual Lab")

MODES = ["Free-Play Mode", "Mission Mode", "Comparison Mode", "Validation Audit"]


def _sync_mode():
    if st.session_state.nav_mode is None:
        st.session_state.nav_mode = st.session_state.active_mode
    else:
        st.session_state.active_mode = st.session_state.nav_mode


if hasattr(st, "segmented_control"):
    st.segmented_control(
        "Navigation",
        MODES,
        key="nav_mode",
        on_change=_sync_mode,
        label_visibility="collapsed",
    )
    mode = st.session_state.active_mode
else:
    mode = st.radio(
        "Navigation",
        MODES,
        horizontal=True,
        key="active_mode",
        label_visibility="collapsed",
    )

st.markdown("---")

in_mission = mode == "Mission Mode"
mission_key = None
m_cfg = None
if in_mission:
    mission_key = st.selectbox("Select Engineering Mission", list(MISSIONS.keys()))
    m_cfg = MISSIONS[mission_key]
    if st.session_state.last_mission_key != mission_key:
        st.session_state.last_mission_key = mission_key
        st.session_state.mission_stage = 0
        st.session_state.mission_res_b1 = None
        st.session_state.mission_res_full = None

# --- Sidebar: Presets (Free-Play) or Locked Bus Info (Mission Mode) ---
if not in_mission:
    st.sidebar.markdown("**Presets**")
    p1, p2 = st.sidebar.columns(2)
    p1.button("Baseline", use_container_width=True, on_click=apply_preset, args=("baseline",))
    p2.button("Resistojet", use_container_width=True, on_click=apply_preset, args=("resistojet",))
    st.sidebar.button("Freeze Risk", use_container_width=True, on_click=apply_preset, args=("freeze",))
    st.sidebar.markdown("---")
else:
    st.sidebar.info(
        f"🔒 **Mission Bus & Environment Locked**\n\n"
        f"Tank ({m_cfg['V_tank_L']:.1f} L, {m_cfg['P_init_MPa']:.0f} MPa, {m_cfg['T_init_K']:.0f} K), "
        f"Dry Mass ({m_cfg['m_dry']:.0f} kg), Wall Heat ({m_cfg['Q_tank_wall']:.1f} W), and "
        f"Base Nozzle Efficiency ($\\eta_{{N,0}} = {m_cfg['eta_nozzle']:.2f}$) are fixed."
    )

# --- Sidebar: Core Controls (Always Expanded) ---
with st.sidebar.expander("Core Controls", expanded=True):
    burn_duration = st.slider(
        "Max Burn Duration [s]", 10.0, 300.0, key="burn_duration", step=10.0, disabled=in_mission
    )
    use_regulator = st.toggle("Enable Pressure Regulator", key="use_regulator")
    if use_regulator:
        P_reg_MPa = st.slider("Regulator Setpoint [MPa]", 0.5, 15.0, key="P_reg_MPa", step=0.5)
    else:
        P_reg_MPa = st.session_state.P_reg_MPa

    use_heater = st.toggle("Enable Resistojet Heater", key="use_heater")
    if use_heater:
        Q_heater_val = st.slider("Heater Power [W]", 5.0, 100.0, key="Q_heater", step=5.0)
    else:
        Q_heater_val = st.session_state.Q_heater

# --- Sidebar: Pre-Collapsed Spacecraft Bus ---
with st.sidebar.expander("🛰️ Spacecraft Bus", expanded=False):
    P_init_MPa = st.slider(
        r"Initial Tank Pressure $P_0$ [MPa]",
        5.0,
        35.0,
        value=m_cfg["P_init_MPa"] if in_mission else st.session_state.P_init_MPa,
        step=1.0,
        disabled=in_mission,
    )
    V_tank_L = st.slider(
        "Tank Volume [L]",
        1.0,
        10.0,
        value=m_cfg["V_tank_L"] if in_mission else st.session_state.V_tank_L,
        step=0.5,
        disabled=in_mission,
    )
    T_init_K = st.slider(
        r"Initial Tank Temp $T_0$ [K]",
        260.0,
        330.0,
        value=m_cfg["T_init_K"] if in_mission else st.session_state.T_init_K,
        step=5.0,
        disabled=in_mission,
    )
    m_dry = st.slider(
        "Spacecraft Dry Mass [kg]",
        4.0,
        30.0,
        value=m_cfg["m_dry"] if in_mission else st.session_state.m_dry,
        step=1.0,
        disabled=in_mission,
    )
    if not in_mission:
        st.session_state.P_init_MPa = P_init_MPa
        st.session_state.V_tank_L = V_tank_L
        st.session_state.T_init_K = T_init_K
        st.session_state.m_dry = m_dry

# --- Sidebar: Pre-Collapsed Propellant & Thermal Properties ---
with st.sidebar.expander("🧪 Propellant & Thermal Properties", expanded=False):
    prop_name = st.selectbox("Propellant Species", list(PROPELLANTS.keys()), key="propellant")
    Q_tank_wall = st.slider(
        r"Ambient Tank Wall Heat $\dot{Q}_{\mathrm{wall}}$ [W]",
        0.0,
        10.0,
        value=m_cfg["Q_tank_wall"] if in_mission else st.session_state.Q_tank_wall,
        step=0.5,
        disabled=in_mission,
    )
    if not in_mission:
        st.session_state.Q_tank_wall = Q_tank_wall

# --- Sidebar: Pre-Collapsed Nozzle Geometry ---
with st.sidebar.expander("🚀 Nozzle Geometry", expanded=False):
    d_throat_mm = st.slider("Throat Diameter d* [mm]", 0.6, 3.0, key="d_throat_mm", step=0.1)
    area_ratio = st.slider("Expansion Ratio Ae/A*", 10.0, 120.0, key="area_ratio", step=5.0)
    eta_nozzle = st.slider(
        r"Base Nozzle Efficiency $\eta_{N,0}$",
        0.70,
        0.98,
        value=m_cfg["eta_nozzle"] if in_mission else st.session_state.eta_nozzle,
        step=0.01,
        disabled=in_mission,
    )
    if not in_mission:
        st.session_state.eta_nozzle = eta_nozzle

gas = get_propellant(prop_name)

# ==============================================================================
# VIEW 1: FREE-PLAY MODE (3D Thermal CubeSat Only)
# ==============================================================================
if mode == "Free-Play Mode":
    res = run_cached_freeplay(
        prop_name=prop_name,
        V_tank_L=V_tank_L,
        P_init_MPa=P_init_MPa,
        T_init_K=T_init_K,
        m_dry=m_dry,
        d_throat_mm=d_throat_mm,
        area_ratio=area_ratio,
        burn_duration=burn_duration,
        eta_nozzle=eta_nozzle,
        use_regulator=use_regulator,
        P_reg_MPa=P_reg_MPa,
        use_heater=use_heater,
        Q_heater=Q_heater_val,
        Q_tank_wall=Q_tank_wall,
    )

    c_tour, c_a, c_b = st.columns([4, 1, 1])
    with c_tour:
        show_tour = st.toggle("🎓 Guided Component Walkthrough", value=True)
    with c_a:
        if st.button("Save as Case A", use_container_width=True):
            st.session_state.case_a = {
                "label": f"{prop_name} | Reg={P_reg_MPa if use_regulator else 'Off'} | H={Q_heater_val if use_heater else 0}W",
                "res": res,
            }
            st.toast("Saved current run as Case A.")
    with c_b:
        if st.button("Save as Case B", use_container_width=True):
            st.session_state.case_b = {
                "label": f"{prop_name} | Reg={P_reg_MPa if use_regulator else 'Off'} | H={Q_heater_val if use_heater else 0}W",
                "res": res,
            }
            st.toast("Saved current run as Case B.")

    if show_tour:
        render_guided_walkthrough(
            res=res,
            use_regulator=use_regulator,
            use_heater=use_heater,
            Q_heater=Q_heater_val,
            case_a_saved=st.session_state.case_a is not None,
            case_b_saved=st.session_state.case_b is not None,
        )

    components.html(
        render_cubesat_3d(
            res,
            gas_gamma=gas.gamma,
            use_regulator=use_regulator,
            use_heater=use_heater,
            Q_heater=Q_heater_val,
        ),
        height=890,
        scrolling=False,
    )

# ==============================================================================
# VIEW 2: MISSION MODE (Orbital Transfer & 3D Thermal CubeSat)
# ==============================================================================
elif mode == "Mission Mode":
    targets = compute_hohmann_targets(m_cfg["alt_start_km"], m_cfg["alt_target_km"])
    st.info(
        f"**Mission Briefing:** {m_cfg['briefing']}\n\n"
        f"**Orbital Targets:** Burn 1 = `{targets['dv1_m_s']:.2f} m/s` | "
        f"Coast = `{targets['t_coast_s']/60.0:.1f} min` | "
        f"Burn 2 = `{targets['dv2_m_s']:.2f} m/s` | "
        f"Total $\\Delta v$ = `{targets['dv_total_m_s']:.2f} m/s`"
    )

    with st.expander("📐 Orbital Mechanics Math: Hohmann Transfer Equations (Optional)", expanded=False):
        st.latex(r"\Delta v_1 = \sqrt{\frac{\mu}{r_1}}\left(\sqrt{\frac{2 r_2}{r_1 + r_2}} - 1\right), \quad "
                 r"\Delta v_2 = \sqrt{\frac{\mu}{r_2}}\left(1 - \sqrt{\frac{2 r_1}{r_1 + r_2}}\right), \quad "
                 r"t_{\mathrm{coast}} = \pi \sqrt{\frac{(r_1 + r_2)^3}{8\mu}}")

    A_throat = np.pi * (d_throat_mm * 1e-3 / 2.0) ** 2

    if st.button("🚀 Step 1: Execute Burn 1 & Coast", type="primary"):
        res_full = simulate_hohmann_mission(
            gas=gas,
            V_tank=V_tank_L * 1e-3,
            P_init=P_init_MPa * 1e6,
            T_init=T_init_K,
            m_dry=m_dry,
            A_throat=A_throat,
            area_ratio=area_ratio,
            dv1_target=targets["dv1_m_s"],
            dv2_target=targets["dv2_m_s"],
            t_coast=targets["t_coast_s"],
            eta_nozzle=eta_nozzle,
            Q_heater=Q_heater_val if use_heater else 0.0,
            Q_tank_wall=Q_tank_wall,
            regulated=use_regulator,
            P_reg_set=P_reg_MPa * 1e6,
        )
        res_full = apply_post_freeze_telemetry(
            res_full,
            gamma=gas.gamma,
            cp=gas.cp,
            Q_heater=(Q_heater_val if use_heater else 0.0),
            eta_nozzle=eta_nozzle,
        )
        st.session_state.mission_res_full = res_full
        st.session_state.mission_stage = 1

    if st.session_state.mission_stage >= 1 and st.session_state.mission_res_full is not None:
        res_m = st.session_state.mission_res_full
        phase_arr = np.asarray(res_m.get("phase", []), dtype=str)
        coast_idx = np.where(phase_arr == "coast")[0]
        i_apogee = int(coast_idx[-1]) if len(coast_idx) > 0 else len(res_m["t"]) // 2

        st.subheader("📡 Apogee Coast Telemetry & Burn 2 Command Uplink")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Post-Coast Pressure", f"{res_m['P'][i_apogee]/1e6:.2f} MPa")
        m2.metric("Post-Coast Temp", f"{res_m['T'][i_apogee]:.1f} K")
        m3.metric("Propellant Remaining", f"{100.0 * res_m['m'][i_apogee] / res_m['m_init']:.1f}%")
        m4.metric("Burn 1 Δv Achieved", f"{res_m['dv'][i_apogee]:.2f} m/s")

        if st.button("🔥 Step 2: Execute Burn 2", type="primary"):
            st.session_state.mission_stage = 2

        if st.session_state.mission_stage >= 2:
            passed, checks, hints = evaluate_mission(res_m, m_cfg, targets)
            if passed:
                st.success("✅ Mission Passed! All orbital and thermodynamic criteria satisfied.")
            else:
                st.error("❌ Mission Failed — review diagnostic feedback below.")
            for chk in checks:
                st.markdown(f"- {chk}")
            if hints:
                with st.expander("💡 Thermodynamic Diagnostics & Design Suggestions", expanded=True):
                    for h in hints:
                        st.markdown(f"- {h}")

        st.subheader("Mission Playback & Live Thermal Diagnostics")
        view_choice = st.segmented_control(
            "Mission Viewer",
            ["Orbital Transfer", "3D Thermal CubeSat"],
            default="3D Thermal CubeSat",
            label_visibility="collapsed",
        ) or "3D Thermal CubeSat"

        if view_choice == "Orbital Transfer":
            fig_orb = render_orbital_transfer(res_m, m_cfg["alt_start_km"], m_cfg["alt_target_km"])
            st.plotly_chart(fig_orb, use_container_width=True)
        else:
            components.html(
                render_cubesat_3d(
                    res_m,
                    gas_gamma=gas.gamma,
                    use_regulator=use_regulator,
                    use_heater=use_heater,
                    Q_heater=Q_heater_val,
                ),
                height=890,
                scrolling=False,
            )

# ==============================================================================
# VIEW 3: COMPARISON MODE (Case A vs. Case B)
# ==============================================================================
elif mode == "Comparison Mode":
    ca, cb = st.session_state.case_a, st.session_state.case_b
    if ca is None or cb is None:
        st.info("Save both **Case A** and **Case B** in Free-Play Mode to compare their trajectories side by side.")
    else:
        ra, rb = ca["res"], cb["res"]
        df_cmp = pd.DataFrame([
            {
                "Case": f"A: {ca['label']}",
                "Final Δv [m/s]": round(float(ra["dv"][-1]), 2),
                "Peak Thrust [N]": round(float(ra["F"].max()), 2),
                "Min Tank Temp [K]": round(float(ra["T"].min()), 1),
                "Min η_N,eff [%]": round(100.0 * float(ra["eta_eff"].min()), 1),
            },
            {
                "Case": f"B: {cb['label']}",
                "Final Δv [m/s]": round(float(rb["dv"][-1]), 2),
                "Peak Thrust [N]": round(float(rb["F"].max()), 2),
                "Min Tank Temp [K]": round(float(rb["T"].min()), 1),
                "Min η_N,eff [%]": round(100.0 * float(rb["eta_eff"].min()), 1),
            },
        ])
        st.dataframe(df_cmp, use_container_width=True, hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            fig_dv = go.Figure()
            fig_dv.add_trace(go.Scatter(x=ra["t"], y=ra["dv"], name="Case A"))
            fig_dv.add_trace(go.Scatter(x=rb["t"], y=rb["dv"], name="Case B", line=dict(dash="dash")))
            fig_dv.update_layout(title="Cumulative Δv [m/s]", xaxis_title="Time [s]", yaxis_title="Δv [m/s]")
            st.plotly_chart(fig_dv, use_container_width=True)
        with c2:
            fig_t = go.Figure()
            fig_t.add_trace(go.Scatter(x=ra["t"], y=ra["T"], name="Case A"))
            fig_t.add_trace(go.Scatter(x=rb["t"], y=rb["T"], name="Case B", line=dict(dash="dash")))
            fig_t.add_hline(y=230.0, line_dash="dot", line_color="red", annotation_text="230 K Valve Freeze")
            fig_t.update_layout(title="Tank Temperature [K]", xaxis_title="Time [s]", yaxis_title="T [K]")
            st.plotly_chart(fig_t, use_container_width=True)

# ==============================================================================
# VIEW 4: VALIDATION AUDIT
# ==============================================================================
elif mode == "Validation Audit":
    res = run_cached_freeplay(
        prop_name=prop_name,
        V_tank_L=V_tank_L,
        P_init_MPa=P_init_MPa,
        T_init_K=T_init_K,
        m_dry=m_dry,
        d_throat_mm=d_throat_mm,
        area_ratio=area_ratio,
        burn_duration=burn_duration,
        eta_nozzle=eta_nozzle,
        use_regulator=use_regulator,
        P_reg_MPa=P_reg_MPa,
        use_heater=use_heater,
        Q_heater=Q_heater_val,
        Q_tank_wall=Q_tank_wall,
    )
    f1 = audit_first_law(res, gas, Q_tank_wall=Q_tank_wall)
    f2 = audit_second_law(res, gas)

    c1, c2 = st.columns(2)
    c1.metric("First Law Relative Energy Error", f"{f1['rel_error']:.2e}", "PASS" if f1["passed"] else "CHECK")
    c2.metric("Second Law Min Entropy Gen.", f"{f2['min_sgen']:.2f} W/K", "PASS" if f2["passed"] else "CHECK")

    st.markdown("---")
    st.subheader("Modeling Assumptions & Boundaries")
    st.markdown(
        "- **Calorically Perfect Ideal Gas:** Neglects real-gas compressibility ($Z \\neq 1$) at 20–35 MPa and Joule-Thomson cooling across the regulator.\n"
        "- **Lumped-Capacitance Tank:** Assumes uniform tank gas temperature and neglects transient metal-wall conduction during short pulses.\n"
        "- **Post-Processed Frost Kinetics:** Throat ice accumulation ($d\\alpha/dt$) and efficiency loss ($\\eta_{N,\\mathrm{eff}}$) use a calibrated first-order kinetic model rather than coupled two-phase boundary-layer deposition."
    )