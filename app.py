import numpy as np
import pandas as pd
import streamlit as st

from thermo_engine.fluid_props import PROPELLANTS, get_propellant
from thermo_engine.freezing import apply_post_freeze_telemetry
from thermo_engine.hohmann import compute_hohmann_targets
from thermo_engine.tank_transient import simulate_freeplay_blowdown, simulate_hohmann_mission
from thermo_engine.validation import audit_conservation, audit_second_law
from visuals.plots import (
    METRIC_CONFIG,
    plot_energy_balance,
    plot_comparison_overlay,
)
from visuals.animations import plot_hohmann_animation
from visuals.cubesat_3d import render_cubesat_3d
from visuals.live_player import render_live_freeplay_player
from game.guided_tour import GUIDED_STEPS
from game.missions import MISSIONS, evaluate_mission

st.set_page_config(page_title="AME 310 — CubeSat Thruster Lab", layout="wide")

st.markdown(
    """
    <style>
      .block-container { padding-top: 1.2rem; padding-bottom: 1rem; }
      h1 { font-size: 1.8rem !important; margin-bottom: 0.1rem !important; }
      div[data-testid="stSidebar"] .stButton button { font-size: 0.82rem; padding: 0.3rem 0.5rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Default Parameter State ---
DEFAULTS = {
    "active_mode": "Free-Play Mode",
    "tour_step": 0,
    "case_a": None,
    "case_b": None,
    "gas_key": "Nitrogen (N2)",
    "V_tank_L": 4.0,
    "P_init_MPa": 20.0,
    "T_init_K": 295.0,
    "m_dry": 12.0,
    "burn_duration": 90.0,
    "d_throat_mm": 1.4,
    "area_ratio": 50.0,
    "eta_nozzle": 0.92,
    "use_regulator": False,
    "P_reg_MPa": 5.0,
    "use_heater": False,
    "Q_heater": 50.0,
    "Q_tank_wall": 2.0,
    # Interactive two-stage mission state
    "stage1_res": None,
    "stage1_meta": None,
    "mission_result": None,
    "mission_eval": None,
    "mission_result_key": None,
    "flight_log": [],
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v


def apply_preset(preset_name: str):
    if preset_name == "baseline":
        st.session_state.update(
            gas_key="Nitrogen (N2)", V_tank_L=4.0, P_init_MPa=20.0, T_init_K=295.0,
            d_throat_mm=1.4, use_regulator=False, use_heater=False, Q_tank_wall=2.0,
        )
    elif preset_name == "resistojet":
        st.session_state.update(
            gas_key="Nitrogen (N2)", V_tank_L=4.0, P_init_MPa=20.0, T_init_K=295.0,
            d_throat_mm=1.4, use_regulator=True, P_reg_MPa=5.0, use_heater=True, Q_heater=60.0, Q_tank_wall=2.0,
        )
    elif preset_name == "freeze":
        st.session_state.update(
            gas_key="Nitrogen (N2)", V_tank_L=3.0, P_init_MPa=22.0, T_init_K=285.0,
            d_throat_mm=2.0, use_regulator=False, use_heater=False, Q_tank_wall=0.0,
        )


def stitch_two_stage_mission(res1: dict, res2: dict) -> dict:
    """Combine Stage 1 (Burn 1 + Coast) and Stage 2 (Burn 2) into one continuous telemetry dict."""
    t_offset = float(res1["t"][-1])
    dv_offset = float(res1["dv"][-1])
    out = dict(res1)

    for key in ["t", "P", "T", "m", "F", "isp", "dv", "mdot", "m_dot", "Q_in", "E_out", "phase"]:
        if key in res1 and key in res2:
            a1 = np.asarray(res1[key])
            a2 = np.asarray(res2[key])[1:]  # avoid duplicating the junction point
            if key == "t":
                a2 = a2 + t_offset
            elif key == "dv":
                a2 = a2 + dv_offset
            elif key in ("Q_in", "E_out"):
                a2 = a2 + float(a1[-1])
            out[key] = np.concatenate([a1, a2])

    for scalar_sum_key in ["Q_in_total", "E_out_total", "Q_wall_total", "Q_heater_total"]:
        if scalar_sum_key in res1 and scalar_sum_key in res2:
            out[scalar_sum_key] = float(res1[scalar_sum_key]) + float(res2[scalar_sum_key])

    out["m_init"] = float(res1["m_init"])
    out["t_burn1_end"] = float(res1["t_burn1_end"])
    out["t_coast_end"] = t_offset
    out["t_burn2_end"] = t_offset + float(res2["t"][-1])
    return out


@st.cache_data(show_spinner=False)
def run_freeplay_cached(
    gas_key: str,
    V_tank_L: float,
    P_init_MPa: float,
    T_init_K: float,
    m_dry: float,
    d_throat_mm: float,
    area_ratio: float,
    burn_duration: float,
    eta_nozzle: float,
    use_heater: bool,
    Q_heater: float,
    Q_tank_wall: float,
    use_regulator: bool,
    P_reg_MPa: float,
) -> dict:
    gas = get_propellant(gas_key)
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
        use_heater=use_heater,
        Q_heater=Q_heater,
        Q_tank_wall=Q_tank_wall,
        use_regulator=use_regulator,
        P_reg_set=P_reg_MPa * 1e6,
        n_frames=140,
    )
    return apply_post_freeze_telemetry(
        res, gas.gamma, gas.cp, Q_heater, eta_nozzle=eta_nozzle, T_freeze=215.0
    )


# --- Header & Pill-Style Top Navigation ---
st.title("CubeSat Cold-Gas & Resistojet Thruster Virtual Lab")

MODES = ["Free-Play Mode", "Mission Mode", "Comparison Mode", "Validation Audit"]
if "active_mode" not in st.session_state:
    st.session_state.active_mode = MODES[0]
if "nav_mode" not in st.session_state:
    st.session_state.nav_mode = st.session_state.active_mode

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
        "Navigation", MODES, horizontal=True, key="active_mode", label_visibility="collapsed"
    )

st.markdown("---")

in_mission = (mode == "Mission Mode")
mission_key = None
m_cfg = None
if in_mission:
    mission_key = st.selectbox("Select Engineering Mission", list(MISSIONS.keys()))
    m_cfg = MISSIONS[mission_key]

# --- Sidebar: Quick Presets (Free-Play) or Locked Bus Info (Mission Mode) ---
if not in_mission:
    st.sidebar.markdown("**Presets**")
    p1, p2 = st.sidebar.columns(2)
    p1.button("Baseline", width="stretch", on_click=apply_preset, args=("baseline",))
    p2.button("Resistojet", width="stretch", on_click=apply_preset, args=("resistojet",))
    st.sidebar.button("Freeze Risk", width="stretch", on_click=apply_preset, args=("freeze",))
    st.sidebar.markdown("---")
else:
    st.sidebar.info(
        f"🔒 **Mission Bus & Environment Locked**\n\n"
        f"Tank ({m_cfg['V_tank_L']:.1f} L, {m_cfg['P_init_MPa']:.0f} MPa, {m_cfg['T_init_K']:.0f} K), "
        f"Dry Mass ({m_cfg['m_dry']:.0f} kg), Wall Heat ({m_cfg['Q_tank_wall']:.1f} W), and "
        f"Base Nozzle Efficiency ($\\eta_{{N,0}} = {m_cfg['eta_nozzle']:.2f}$) are fixed."
    )

# --- Sidebar: Core Controls (Always Visible) ---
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

# --- Sidebar: Pre-Collapsed Spacecraft Bus (Locked in Mission Mode) ---
with st.sidebar.expander("🛰️ Spacecraft Bus", expanded=False):
    P_init_MPa = st.slider(
        r"Initial Tank Pressure $P_0$ [MPa]", 5.0, 35.0,
        value=m_cfg["P_init_MPa"] if in_mission else st.session_state.P_init_MPa,
        step=1.0, disabled=in_mission,
    )
    V_tank_L = st.slider(
        "Tank Volume [L]", 1.0, 10.0,
        value=m_cfg["V_tank_L"] if in_mission else st.session_state.V_tank_L,
        step=0.5, disabled=in_mission,
    )
    T_init_K = st.slider(
        r"Initial Tank Temp $T_0$ [K]", 260.0, 330.0,
        value=m_cfg["T_init_K"] if in_mission else st.session_state.T_init_K,
        step=5.0, disabled=in_mission,
    )
    m_dry = st.slider(
        "CubeSat Dry Mass [kg]", 4.0, 30.0,
        value=m_cfg["m_dry"] if in_mission else st.session_state.m_dry,
        step=1.0, disabled=in_mission,
    )
    if not in_mission:
        st.session_state.P_init_MPa = P_init_MPa
        st.session_state.V_tank_L = V_tank_L
        st.session_state.T_init_K = T_init_K
        st.session_state.m_dry = m_dry

# --- Sidebar: Pre-Collapsed Propellant & Thermal Properties ---
with st.sidebar.expander("🧪 Propellant & Thermal Properties", expanded=False):
    gas_key = st.selectbox("Propellant Gas", list(PROPELLANTS.keys()), key="gas_key")
    Q_tank_wall = st.slider(
        r"Ambient Tank Wall Heating $\dot{Q}_{\text{wall}}$ [W]", 0.0, 10.0,
        value=m_cfg["Q_tank_wall"] if in_mission else st.session_state.Q_tank_wall,
        step=0.5, disabled=in_mission,
    )
    if not in_mission:
        st.session_state.Q_tank_wall = Q_tank_wall

# --- Sidebar: Pre-Collapsed Nozzle Geometry ---
with st.sidebar.expander("🚀 Nozzle Geometry", expanded=False):
    d_throat_mm = st.slider(r"Nozzle Throat Diameter $d^*$ [mm]", 0.6, 3.0, key="d_throat_mm", step=0.1)
    area_ratio = st.slider(r"Expansion Ratio ($A_e/A^*$)", 5.0, 100.0, key="area_ratio", step=5.0)
    eta_nozzle = st.slider(
        r"Base Nozzle Efficiency $\eta_{N,0}$", 0.70, 1.00,
        value=m_cfg["eta_nozzle"] if in_mission else st.session_state.eta_nozzle,
        step=0.01, disabled=in_mission,
    )
    if not in_mission:
        st.session_state.eta_nozzle = eta_nozzle

Q_heater = Q_heater_val if use_heater else 0.0
gas = get_propellant(gas_key)
A_throat = np.pi * (d_throat_mm * 1e-3 / 2.0) ** 2


# ==========================================
# 1. FREE-PLAY MODE
# ==========================================
if mode == "Free-Play Mode":
    res = run_freeplay_cached(
        gas_key=gas_key,
        V_tank_L=V_tank_L,
        P_init_MPa=P_init_MPa,
        T_init_K=T_init_K,
        m_dry=m_dry,
        d_throat_mm=d_throat_mm,
        area_ratio=area_ratio,
        burn_duration=burn_duration,
        eta_nozzle=eta_nozzle,
        use_heater=use_heater,
        Q_heater=Q_heater,
        Q_tank_wall=Q_tank_wall,
        use_regulator=use_regulator,
        P_reg_MPa=P_reg_MPa,
    )

    top_l, top_r1, top_r2 = st.columns([2.4, 1.0, 1.0])
    guided_on = top_l.toggle("🧭 Guided Component Walkthrough", value=True)

    run_label = f"{gas.formula} | {P_init_MPa:.0f} MPa | {'Reg' if use_regulator else 'Blow'} | Q={Q_heater:.0f}W"
    if top_r1.button("💾 Save as Case A", width="stretch"):
        st.session_state.case_a = {"label": run_label, "res": res, "gas": gas}
        st.toast(f"Saved Case A: {run_label}")
    if top_r2.button("💾 Save as Case B", width="stretch"):
        st.session_state.case_b = {"label": run_label, "res": res, "gas": gas}
        st.toast(f"Saved Case B: {run_label}")

    if guided_on:
        idx = st.session_state.tour_step
        step = GUIDED_STEPS[idx]
        cfg = {
            "gas_key": gas_key,
            "use_regulator": use_regulator,
            "use_heater": use_heater,
            "Q_heater": Q_heater,
            "d_throat_mm": d_throat_mm,
            "min_T": float(res["T"].min()),
            "has_case_a": st.session_state.case_a is not None,
            "has_case_b": st.session_state.case_b is not None,
        }
        completed = step["check"](cfg)

        with st.container(border=True):
            h_col, nav_col = st.columns([3.5, 1.2])
            h_col.markdown(f"#### {step['title']}")
            n1, n2 = nav_col.columns(2)
            if n1.button("◀ Prev", width="stretch", disabled=(idx == 0)):
                st.session_state.tour_step -= 1
                st.rerun()
            if n2.button("Next ▶", width="stretch", disabled=(idx == len(GUIDED_STEPS) - 1)):
                st.session_state.tour_step += 1
                st.rerun()

            st.progress((idx + 1) / len(GUIDED_STEPS))
            st.markdown(step["summary"])

            with st.expander(f"🔬 Component Deep Dive: {step['component_name']}", expanded=True):
                st.caption(f"**Control Volume:** {step['cv_type']}")
                st.latex(step["equation"])
                st.markdown(step["physics"])
                st.markdown(f"**Live State:** {step['live_metrics'](res, cfg)}")

            if completed:
                st.success(f"✅ **Setup Ready!** {step['prompt']}")
            else:
                st.info(f"🎯 **Try This:** {step['prompt']}\n\n*Hint: {step['hint']}*")

    fp_views = ["📊 2D Live Blowdown", "🛰️ 3D Thermal CubeSat"]
    if hasattr(st, "segmented_control"):
        fp_view = st.segmented_control("Viewer", fp_views, default=fp_views[0], label_visibility="collapsed", key="fp_view") or fp_views[0]
    else:
        fp_view = st.radio("Viewer", fp_views, horizontal=True, label_visibility="collapsed", key="fp_view")

    if fp_view == "🛰️ 3D Thermal CubeSat":
        html_3d = render_cubesat_3d(
            res=res,
            gas_gamma=gas.gamma,
            use_regulator=use_regulator,
            use_heater=use_heater,
            Q_heater=Q_heater,
            T_freeze=215.0,
            T_valve_freeze=230.0,
        )
        st.iframe(html_3d, height=935)
    else:
        html_player = render_live_freeplay_player(
            res=res,
            gas_name=gas.name,
            use_regulator=use_regulator,
            use_heater=use_heater,
            Q_heater=Q_heater,
            burn_duration=burn_duration,
            T_freeze=215.0,
            T_valve_freeze=230.0,
        )
        st.iframe(html_player, height=775)

# ==========================================
# 2. MISSION MODE (INTERACTIVE TWO-STAGE HOHMANN)
# ==========================================
elif mode == "Mission Mode":
    targets = compute_hohmann_targets(m_cfg["alt1_km"], m_cfg["alt2_km"])
    c_req = m_cfg["constraints"]

    st.info(
        f"**Mission Briefing:** {m_cfg['briefing']}\n\n"
        f"**Orbital Targets:** Burn 1 = `{targets['dv1_m_s']:.2f} m/s`  |  "
        f"Coast = `{targets['t_coast_s']/60:.1f} min`  |  "
        f"Burn 2 = `{targets['dv2_m_s']:.2f} m/s`  |  "
        f"Total Δv = `{targets['dv_total_m_s']:.2f} m/s`\n\n"
        f"**Required Pass Criteria:**\n"
        f"- **Target Δv:** ≥ `{0.99 * targets['dv_total_m_s']:.2f} m/s`  |  "
        f"**Valve Freeze Guard:** Min T ≥ `{c_req['min_T_K']:.0f} K`  |  "
        f"**Propellant Reserve:** ≥ `{c_req['min_prop_margin_pct']:.0f}%`\n"
        f"- **Peak Thrust Cap:** ≤ `{c_req['max_peak_thrust_N']:.0f} N`  |  "
        f"**Total Burn Time:** ≤ `{c_req['max_burn_time_s']:.0f} s`  |  "
        f"**Battery Budget:** ≤ `{c_req['max_battery_Wh']:.2f} Wh` (Heater ≤ `{c_req['max_heater_W']:.0f} W`)"
    )

    with st.expander("📐 Orbital Mechanics Math: Hohmann Transfer Equations (Optional)", expanded=False):
        r1_km = 6371.0 + m_cfg["alt1_km"]
        r2_km = 6371.0 + m_cfg["alt2_km"]
        a_tx_km = 0.5 * (r1_km + r2_km)

        st.caption(
            "Orbital mechanics background for how the mission Δv and coast time targets are computed "
            "(optional — not required for the thermodynamic control-volume analysis)."
        )

        st.markdown("**1. Transfer Orbit Semi-Major Axis ($a_{\\text{tx}}$) & Vis-Viva Equation**")
        st.latex(r"a_{\text{tx}} = \frac{r_1 + r_2}{2}, \qquad v = \sqrt{\mu \left(\frac{2}{r} - \frac{1}{a}\right)}")
        st.markdown(
            f"For this mission: $r_1 = {r1_km:.0f}\\text{{ km}}$ ({m_cfg['alt1_km']:.0f} km alt), "
            f"$r_2 = {r2_km:.0f}\\text{{ km}}$ ({m_cfg['alt2_km']:.0f} km alt), "
            f"$a_{{\\text{{tx}}}} = {a_tx_km:.1f}\\text{{ km}}$, with $\\mu_\\oplus = 3.986 \\times 10^{{14}}\\text{{ m}}^3/\\text{{s}}^2$."
        )

        st.markdown("**2. Burn 1 (Perigee Injection) & Burn 2 (Apogee Circularization) $\\Delta v$**")
        st.latex(
            r"\Delta v_1 = \sqrt{\frac{\mu}{r_1}}\left(\sqrt{\frac{2 r_2}{r_1 + r_2}} - 1\right), \qquad "
            r"\Delta v_2 = \sqrt{\frac{\mu}{r_2}}\left(1 - \sqrt{\frac{2 r_1}{r_1 + r_2}}\right)"
        )
        st.markdown(
            f"**Live Mission Targets:** $\\Delta v_1 = {targets['dv1_m_s']:.2f}\\text{{ m/s}}$, "
            f"$\\Delta v_2 = {targets['dv2_m_s']:.2f}\\text{{ m/s}}$, "
            f"$\\Delta v_{{\\text{{total}}}} = {targets['dv_total_m_s']:.2f}\\text{{ m/s}}$."
        )

        st.markdown("**3. Half-Orbit Coast Time ($t_{\\text{coast}}$)**")
        st.latex(r"t_{\text{coast}} = \pi \sqrt{\frac{a_{\text{tx}}^3}{\mu}}")
        st.markdown(
            f"**Live Coast Duration:** $t_{{\\text{{coast}}}} = {targets['t_coast_s']:.0f}\\text{{ s}}$ "
            f"(${targets['t_coast_s'] / 60.0:.1f}\\text{{ min}}$) — during this closed-valve coast, "
            f"the tank warms via $\\dot{{Q}}_{{\\text{{wall}}}}$ and any frosted nozzle throat thaws."
        )

        st.markdown("**4. Link to Thruster Thermodynamics (Rocket Equation)**")
        st.latex(r"\Delta v = \int_{t_0}^{t_f} \frac{F(t)}{m_{\text{dry}} + m_{\text{prop}}(t)}\,dt \;\approx\; I_{\text{sp,avg}}\, g_0 \ln\!\left(\frac{m_0}{m_f}\right)")

    b1_col, b1_msg = st.columns([1.4, 2.6])
    with b1_col:
        fire_b1 = st.button("🚀 Step 1: Execute Burn 1 & Coast", type="primary", width="stretch")

    if fire_b1:
        coast_q_wall = m_cfg["anomaly"]["coast_Q_wall_W"] if m_cfg["anomaly"] else m_cfg["Q_tank_wall"]
        with st.spinner("Firing Burn 1 and coasting to apogee..."):
            res1 = simulate_hohmann_mission(
                gas=gas,
                V_tank=m_cfg["V_tank_L"] * 1e-3,
                P_init=m_cfg["P_init_MPa"] * 1e6,
                T_init=m_cfg["T_init_K"],
                m_dry=m_cfg["m_dry"],
                A_throat=A_throat,
                area_ratio=area_ratio,
                dv1_target=targets["dv1_m_s"],
                dv2_target=0.0,
                t_coast=targets["t_coast_s"],
                eta_nozzle=m_cfg["eta_nozzle"],
                Q_heater=Q_heater,
                Q_tank_wall=coast_q_wall,
                regulated=use_regulator,
                P_reg_set=P_reg_MPa * 1e6,
            )
            st.session_state.stage1_res = res1
            st.session_state.stage1_meta = {
                "mission_key": mission_key,
                "gas_key": gas_key,
                "d_throat_mm": d_throat_mm,
                "area_ratio": area_ratio,
                "Q_heater_b1": Q_heater,
                "use_reg_b1": use_regulator,
                "P_reg_b1": P_reg_MPa,
                "coast_q_wall": coast_q_wall,
            }

    stage1_ready = (
        st.session_state.stage1_res is not None
        and st.session_state.stage1_meta is not None
        and st.session_state.stage1_meta["mission_key"] == mission_key
    )

    with b1_msg:
        if not stage1_ready:
            st.warning("Configure your thruster in the sidebar, then click **Step 1: Execute Burn 1 & Coast**.")
        else:
            st.success("Burn 1 & Coast complete! Review post-coast telemetry below and command Burn 2.")

    if stage1_ready:
        r1 = st.session_state.stage1_res
        s1m = st.session_state.stage1_meta
        with st.container(border=True):
            st.markdown("#### 🛰️ Apogee Coast Telemetry & Burn 2 Command Uplink")
            t1, t2, t3, t4 = st.columns(4)
            t1.metric("Post-Coast Pressure", f"{r1['P'][-1]/1e6:.2f} MPa")
            t2.metric("Post-Coast Temp", f"{r1['T'][-1]:.1f} K")
            t3.metric("Propellant Remaining", f"{100.0 * r1['m'][-1] / r1['m_init']:.1f}%")
            t4.metric("Burn 1 Δv Achieved", f"{r1['dv'][-1]:.2f} m/s")

            max_b2_htr = float(c_req["max_heater_W"])
            if m_cfg["anomaly"]:
                st.error(f"**{m_cfg['anomaly']['title']}** — {m_cfg['anomaly']['message']}")
                max_b2_htr = float(m_cfg["anomaly"]["burn2_max_heater_W"])

            u1, u2, u3 = st.columns([1.2, 1.2, 1.4])
            with u1:
                b2_reg_on = st.toggle("Burn 2 Regulator", value=s1m["use_reg_b1"], key=f"b2_reg_{mission_key}")
                b2_P_reg = st.slider(
                    "Burn 2 Reg Setpoint [MPa]", 0.5, 15.0,
                    value=float(s1m["P_reg_b1"]), step=0.5,
                    disabled=not b2_reg_on, key=f"b2_preg_{mission_key}",
                )
            with u2:
                b2_htr_on = st.toggle("Burn 2 Heater", value=(s1m["Q_heater_b1"] > 0), key=f"b2_htr_{mission_key}")
                b2_Q_htr = st.slider(
                    "Burn 2 Heater [W]", 0.0, max_b2_htr,
                    value=min(float(s1m["Q_heater_b1"]), max_b2_htr), step=5.0,
                    disabled=not b2_htr_on, key=f"b2_qhtr_{mission_key}",
                )
            with u3:
                st.write("")
                st.write("")
                fire_b2 = st.button("🔥 Step 2: Execute Burn 2", type="primary", width="stretch")

            if fire_b2:
                b2_gas = get_propellant(s1m["gas_key"])
                b2_A_throat = np.pi * (s1m["d_throat_mm"] * 1e-3 / 2.0) ** 2
                Q_h2 = b2_Q_htr if b2_htr_on else 0.0
                with st.spinner("Firing Burn 2 circularization burn..."):
                    res2 = simulate_hohmann_mission(
                        gas=b2_gas,
                        V_tank=m_cfg["V_tank_L"] * 1e-3,
                        P_init=float(r1["P"][-1]),
                        T_init=float(r1["T"][-1]),
                        m_dry=m_cfg["m_dry"],
                        A_throat=b2_A_throat,
                        area_ratio=s1m["area_ratio"],
                        dv1_target=targets["dv2_m_s"],
                        dv2_target=0.0,
                        t_coast=0.0,
                        eta_nozzle=m_cfg["eta_nozzle"],
                        Q_heater=Q_h2,
                        Q_tank_wall=s1m["coast_q_wall"],
                        regulated=b2_reg_on,
                        P_reg_set=b2_P_reg * 1e6,
                    )
                    res_full = stitch_two_stage_mission(r1, res2)
                    res_full = apply_post_freeze_telemetry(
                        res_full,
                        b2_gas.gamma,
                        b2_gas.cp,
                        Q_heater=max(s1m["Q_heater_b1"], Q_h2),
                        eta_nozzle=m_cfg["eta_nozzle"],
                        T_freeze=215.0,
                        Q_wall_coast=s1m["coast_q_wall"],
                    )
                    cons_m = audit_conservation(res_full, b2_gas)
                    ev = evaluate_mission(mission_key, res_full, targets, s1m["Q_heater_b1"], Q_h2, cons_m)

                    st.session_state.mission_result = res_full
                    st.session_state.mission_eval = ev
                    st.session_state.mission_result_key = mission_key
                    st.session_state.flight_log.append({
                        "Attempt": len(st.session_state.flight_log) + 1,
                        "Mission": mission_key.split("—")[0].strip(),
                        "Gas": b2_gas.formula,
                        "d* [mm]": s1m["d_throat_mm"],
                        "Q_h (B1/B2) [W]": f"{s1m['Q_heater_b1']:.0f} / {Q_h2:.0f}",
                        "Min T [K]": round(ev["min_T"], 1),
                        "Peak F [N]": round(ev["peak_F"], 1),
                        "Burn [s]": round(ev["total_burn_s"], 1),
                        "Score": ev["score"],
                        "Result": "PASS" if ev["passed_all"] else "FAIL",
                    })

    if st.session_state.mission_result is not None and st.session_state.mission_result_key == mission_key:
        res_m = st.session_state.mission_result
        ev = st.session_state.mission_eval

        st.subheader("Mission Playback & Live Thermal Diagnostics")
        show_eclipse = bool(m_cfg["anomaly"] and m_cfg["anomaly"].get("coast_Q_wall_W", 1.0) == 0.0)
        m_s1 = st.session_state.stage1_meta
        m_gas = get_propellant(m_s1["gas_key"])

        m_views = ["🛰️ Orbital Transfer", "📊 2D Live Thruster", "🧊 3D Thermal CubeSat"]
        if hasattr(st, "segmented_control"):
            m_view = st.segmented_control("Mission Viewer", m_views, default=m_views[0], label_visibility="collapsed", key="m_view") or m_views[0]
        else:
            m_view = st.radio("Mission Viewer", m_views, horizontal=True, label_visibility="collapsed", key="m_view")

        if m_view == "📊 2D Live Thruster":
            html_m2d = render_live_freeplay_player(
                res=res_m,
                gas_name=m_gas.name,
                use_regulator=m_s1["use_reg_b1"],
                use_heater=(m_s1["Q_heater_b1"] > 0),
                Q_heater=m_s1["Q_heater_b1"],
                burn_duration=float(res_m["t"][-1]),
                T_freeze=215.0,
                T_valve_freeze=c_req["min_T_K"],
            )
            st.iframe(html_m2d, height=775)
        elif m_view == "🧊 3D Thermal CubeSat":
            html_m3d = render_cubesat_3d(
                res=res_m,
                gas_gamma=m_gas.gamma,
                use_regulator=m_s1["use_reg_b1"],
                use_heater=(m_s1["Q_heater_b1"] > 0),
                Q_heater=m_s1["Q_heater_b1"],
                T_freeze=215.0,
                T_valve_freeze=c_req["min_T_K"],
            )
            st.iframe(html_m3d, height=935)
        else:
            st.plotly_chart(
                plot_hohmann_animation(targets, res_m, min_temp_K=c_req["min_T_K"], show_eclipse=show_eclipse),
                width="stretch",
                key="mission_hohmann_anim",
            )

        st.markdown("---")

        if ev["passed_all"]:
            st.success(f"🏆 **MISSION ACCOMPLISHED!** Engineering Score: **{ev['score']} / 100**")
        else:
            st.error(f"❌ **MISSION FAILED** — Review the diagnostics below, adjust your design, and re-fly. (Score: {ev['score']} / 100)")
            if ev["diagnostics"]:
                with st.expander("🩺 Live Thermodynamic Failure Diagnostics", expanded=True):
                    for diag in ev["diagnostics"]:
                        st.markdown(f"- {diag}")

        col_check, col_metrics = st.columns([1.6, 1.0])
        with col_check:
            st.subheader("Engineering Criteria Checklist")
            for label, ok, detail in ev["checks"]:
                icon = "✅" if ok else "❌"
                st.markdown(f"{icon} **{label}** — `{detail}`")
        with col_metrics:
            st.subheader("Burn Summary")
            st.metric("Burn 1 Duration", f"{res_m['t_burn1_end']:.1f} s")
            st.metric("Burn 2 Duration", f"{res_m['t_burn2_end'] - res_m['t_coast_end']:.1f} s")
            st.metric("Peak Specific Impulse", f"{res_m['isp'].max():.1f} s")
            st.metric("Min Effective η_N", f"{100.0 * float(np.min(res_m.get('eta_eff', [m_cfg['eta_nozzle']]))):.1f}%")

    if st.session_state.flight_log:
        with st.expander(f"📋 Flight Test Log ({len(st.session_state.flight_log)} attempts)", expanded=False):
            st.dataframe(pd.DataFrame(st.session_state.flight_log), width="stretch", hide_index=True)

# ==========================================
# 3. COMPARISON MODE
# ==========================================
elif mode == "Comparison Mode":
    st.subheader("Side-by-Side Simulation Comparison (Case A vs. Case B)")
    if st.session_state.case_a is None or st.session_state.case_b is None:
        st.warning(
            "Go to **Free-Play Mode**, configure a run, and click **💾 Save as Case A**. "
            "Then change your settings (or click a **Quick Preset**) and click **💾 Save as Case B**."
        )
    else:
        ca, cb = st.session_state.case_a, st.session_state.case_b
        ra, rb = ca["res"], cb["res"]

        rows = [
            ("Total Created Δv [m/s]", ra["dv"][-1], rb["dv"][-1]),
            ("Propellant Used [kg]", ra["m_init"] - ra["m"][-1], rb["m_init"] - rb["m"][-1]),
            ("Min Tank Temperature [K]", ra["T"].min(), rb["T"].min()),
            ("Final Tank Pressure [MPa]", ra["P"][-1] / 1e6, rb["P"][-1] / 1e6),
            ("Peak Thrust [N]", ra["F"].max(), rb["F"].max()),
            ("Peak Specific Impulse [s]", ra["isp"].max(), rb["isp"].max()),
        ]
        df = pd.DataFrame(
            [
                {
                    "Metric": name,
                    f"Case A ({ca['label']})": round(va, 3),
                    f"Case B ({cb['label']})": round(vb, 3),
                    "Difference (B - A)": round(vb - va, 3),
                }
                for name, va, vb in rows
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)

        comp_metric = st.selectbox("Select Parameter to Overlay", list(METRIC_CONFIG.keys()))
        st.plotly_chart(plot_comparison_overlay(ca, cb, comp_metric), width="stretch")

# ==========================================
# 4. VALIDATION AUDIT
# ==========================================
elif mode == "Validation Audit":
    res = run_freeplay_cached(
        gas_key=gas_key,
        V_tank_L=V_tank_L,
        P_init_MPa=P_init_MPa,
        T_init_K=T_init_K,
        m_dry=m_dry,
        d_throat_mm=d_throat_mm,
        area_ratio=area_ratio,
        burn_duration=burn_duration,
        eta_nozzle=eta_nozzle,
        use_heater=use_heater,
        Q_heater=Q_heater,
        Q_tank_wall=Q_tank_wall,
        use_regulator=use_regulator,
        P_reg_MPa=P_reg_MPa,
    )
    cons = audit_conservation(res, gas)
    sec = audit_second_law(
        res, gas, A_throat, area_ratio, eta_nozzle,
        Q_heater, use_regulator, P_reg_MPa * 1e6
    )
    st.subheader("Quantitative Conservation & Second Law Verification (Current Free-Play Run)")
    v1, v2, v3 = st.columns(3)
    v1.metric("First Law Energy Rel. Error", f"{cons['energy_rel_err']:.2e}", "PASS" if cons["passed"] else "FAIL")
    v2.metric("Energy Residual", f"{cons['energy_residual_J']:.4f} J")
    v3.metric("Min Nozzle S_gen", f"{sec['min_S_gen_W_K']:.4f} W/K", "PASS" if sec["passed"] else "FAIL")
    st.plotly_chart(plot_energy_balance(cons), width="stretch")