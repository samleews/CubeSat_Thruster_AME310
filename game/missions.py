from thermo_engine.hohmann import compute_hohmann_targets

MISSIONS = {
    "Mission 1 — LEO Hohmann Orbit Raising": {
        "type": "hohmann",
        "alt1_km": 400.0,
        "alt2_km": 450.0,
        "m_dry": 12.0,
        "V_tank_L": 4.0,
        "P_init_MPa": 20.0,
        "T_init_K": 295.0,
        "eta_nozzle": 0.92,
        "Q_tank_wall": 2.0,
        "briefing": (
            "Raise a **12 kg CubeSat** (locked 4.0 L tank at 20 MPa, sunlit $\\dot{Q}_{\\text{wall}} = 2.0\\text{ W}$, "
            "flight-qualified $\\eta_N = 0.92$ nozzle) from **400 km** to **450 km**. Balance throat sizing, regulation, "
            "and heating to stay within thrust, burn-time, and battery limits."
        ),
        "anomaly": None,
        "constraints": {
            "min_T_K": 230.0,
            "min_prop_margin_pct": 10.0,
            "max_heater_W": 50.0,
            "max_peak_thrust_N": 35.0,
            "max_burn_time_s": 160.0,
            "max_battery_Wh": 1.8,
        },
    },
    "Mission 2 — High-Altitude Hohmann (Power-Limited)": {
        "type": "hohmann",
        "alt1_km": 400.0,
        "alt2_km": 500.0,
        "m_dry": 10.0,
        "V_tank_L": 3.5,
        "P_init_MPa": 20.0,
        "T_init_K": 290.0,
        "eta_nozzle": 0.88,
        "Q_tank_wall": 1.5,
        "briefing": (
            "Transfer a **10 kg CubeSat** (locked 3.5 L tank at 20 MPa, $\\eta_N = 0.88$ nozzle, "
            "$\\dot{Q}_{\\text{wall}} = 1.5\\text{ W}$) from **400 km** to **500 km**. Delicate optics cap peak thrust at "
            "**20 N**, and your solar array caps the heater at **35 W**."
        ),
        "anomaly": {
            "title": "⚡ Mid-Mission Anomaly: Battery Bus Brownout",
            "message": (
                "Post-Burn 1 telemetry shows a solar-array voltage sag. Burn 2 Resistojet Heater power is now "
                "hard-capped at **20 W** (and total battery budget remains strictly enforced). Adjust your Burn 2 "
                "regulator or heater command before firing."
            ),
            "burn2_max_heater_W": 20.0,
            "coast_Q_wall_W": 1.5,
        },
        "constraints": {
            "min_T_K": 230.0,
            "min_prop_margin_pct": 5.0,
            "max_heater_W": 35.0,
            "max_peak_thrust_N": 20.0,
            "max_burn_time_s": 180.0,
            "max_battery_Wh": 1.4,
        },
    },
    "Mission 3 — Rapid Burn Freeze Guard (Eclipse)": {
        "type": "hohmann",
        "alt1_km": 400.0,
        "alt2_km": 435.0,
        "m_dry": 15.0,
        "V_tank_L": 3.0,
        "P_init_MPa": 22.0,
        "T_init_K": 290.0,
        "eta_nozzle": 0.85,
        "Q_tank_wall": 1.0,
        "briefing": (
            "Execute a tight **400 km → 435 km** transfer for a heavy **15 kg CubeSat** (locked 3.0 L tank at 22 MPa, "
            "3D-printed $\\eta_N = 0.85$ nozzle). Maintain a strict **245 K** seal margin, **≤ 25 N** peak thrust, "
            "and **≥ 15%** propellant reserve."
        ),
        "anomaly": {
            "title": "🌑 Mid-Mission Anomaly: Unscheduled Orbital Eclipse",
            "message": (
                "The CubeSat entered Earth's umbra during coast—ambient tank wall heating dropped to **0.0 W**. "
                "Without thermal recovery, Burn 2 starts colder. Retune your Burn 2 regulator or heater before firing."
            ),
            "burn2_max_heater_W": 60.0,
            "coast_Q_wall_W": 0.0,
        },
        "constraints": {
            "min_T_K": 245.0,
            "min_prop_margin_pct": 15.0,
            "max_heater_W": 60.0,
            "max_peak_thrust_N": 25.0,
            "max_burn_time_s": 140.0,
            "max_battery_Wh": 1.5,
        },
    },
    "Mission 4 — Deep-Eclipse Compound Fault (Hard Mode)": {
        "type": "hohmann",
        "alt1_km": 400.0,
        "alt2_km": 480.0,
        "m_dry": 14.0,
        "V_tank_L": 4.0,
        "P_init_MPa": 22.0,
        "T_init_K": 290.0,
        "eta_nozzle": 0.84,
        "Q_tank_wall": 1.5,
        "briefing": (
            "Raise a **14 kg CubeSat** (locked 4.0 L tank at 22 MPa, degraded $\\eta_N = 0.84$ nozzle) from "
            "**400 km** to **480 km** under tight thrust (**≤ 18 N**), burn-time (**≤ 150 s**), and battery "
            "(**≤ 1.20 Wh**) limits. Expect off-nominal conditions during coast that require active mid-flight retuning."
        ),
        "anomaly": {
            "title": "⚠️ Compound Fault: Deep Eclipse + Power Bus Brownout",
            "message": (
                "Two faults occurred during coast: (1) Earth's umbra dropped ambient wall heating to **0.0 W** "
                "(no thermal recovery), and (2) a battery bus brownout capped the Burn 2 heater at **15 W**. "
                "You must **retune both the Burn 2 Regulator and Heater** before firing to avoid freezing the valve "
                "or blowing the 1.20 Wh battery budget."
            ),
            "burn2_max_heater_W": 15.0,
            "coast_Q_wall_W": 0.0,
        },
        "constraints": {
            "min_T_K": 240.0,
            "min_prop_margin_pct": 12.0,
            "max_heater_W": 50.0,
            "max_peak_thrust_N": 18.0,
            "max_burn_time_s": 150.0,
            "max_battery_Wh": 1.20,
        },
    },
}


def evaluate_mission(
    mission_key: str,
    res: dict,
    targets: dict,
    Q_heater_b1: float,
    Q_heater_b2: float,
    cons: dict,
) -> dict:
    """Evaluate mission pass/fail criteria, compute score, and generate failure diagnostics."""
    c = MISSIONS[mission_key]["constraints"]
    dv_target = targets["dv_total_m_s"]
    dv_achieved = float(res["dv"][-1])
    dv_pct = 100.0 * dv_achieved / max(1e-6, dv_target)

    min_T = float(res["T"].min())
    prop_margin_pct = 100.0 * float(res["m"][-1]) / max(1e-9, float(res["m_init"]))
    peak_F = float(res["F"].max())

    t_b1 = float(res["t_burn1_end"])
    t_b2 = float(res["t_burn2_end"] - res["t_coast_end"])
    total_burn_s = t_b1 + t_b2
    battery_Wh = (Q_heater_b1 * t_b1 + Q_heater_b2 * t_b2) / 3600.0
    peak_heater_W = max(Q_heater_b1, Q_heater_b2)

    checks = [
        ("Target Δv Achieved (≥ 99%)", dv_achieved >= 0.99 * dv_target, f"{dv_achieved:.2f} / {dv_target:.2f} m/s ({dv_pct:.1f}%)"),
        (f"Valve Freeze Guard (T ≥ {c['min_T_K']:.0f} K)", min_T >= c["min_T_K"], f"Min T = {min_T:.1f} K"),
        (f"Propellant Margin (≥ {c['min_prop_margin_pct']:.0f}%)", prop_margin_pct >= c["min_prop_margin_pct"], f"Remaining = {prop_margin_pct:.1f}%"),
        (f"Peak Thrust Cap (≤ {c['max_peak_thrust_N']:.0f} N)", peak_F <= c["max_peak_thrust_N"], f"Peak F = {peak_F:.2f} N"),
        (f"Total Burn Time (≤ {c['max_burn_time_s']:.0f} s)", total_burn_s <= c["max_burn_time_s"], f"Burn = {total_burn_s:.1f} s"),
        (f"Battery Energy Budget (≤ {c['max_battery_Wh']:.2f} Wh)", battery_Wh <= c["max_battery_Wh"], f"Used = {battery_Wh:.2f} Wh"),
        (f"Heater Power Cap (≤ {c['max_heater_W']:.0f} W)", peak_heater_W <= c["max_heater_W"], f"Peak = {peak_heater_W:.0f} W"),
        ("First Law Conservation (< 1e-5)", cons["passed"], f"Rel Err = {cons['energy_rel_err']:.2e}"),
    ]

    # Live Thermodynamic Failure Diagnostics
    diagnostics = []
    if dv_achieved < 0.99 * dv_target:
        diagnostics.append(
            "Insufficient Δv: propellant exhausted before completing Burn 2. Increase specific impulse ($I_{sp}$) using "
            "the Resistojet Heater, a higher expansion ratio ($A_e/A^*$), or a lighter-molar-mass propellant."
        )
    if min_T < c["min_T_K"]:
        diagnostics.append(
            f"Valve freeze ({min_T:.1f} K < {c['min_T_K']:.0f} K): high mass flow rate ($\\dot{{m}}$) drove rapid adiabatic "
            "expansion cooling. Lower the regulator setpoint or shrink the throat diameter $d^*$ to reduce $\\dot{m}$."
        )
    if prop_margin_pct < c["min_prop_margin_pct"]:
        diagnostics.append(
            f"Low propellant reserve ({prop_margin_pct:.1f}%): raise $I_{{sp}}$ with the Resistojet Heater or larger $A_e/A^*$ "
            "so the thruster delivers the same $\\Delta v$ with less mass."
        )
    if peak_F > c["max_peak_thrust_N"]:
        diagnostics.append(
            f"Thrust spike ({peak_F:.1f} N > {c['max_peak_thrust_N']:.0f} N): unregulated blowdown pressure is too high. "
            "Enable the **Pressure Regulator** and lower its setpoint (or reduce throat diameter $d^*$)."
        )
    if total_burn_s > c["max_burn_time_s"]:
        diagnostics.append(
            f"Burn too slow ({total_burn_s:.1f} s > {c['max_burn_time_s']:.0f} s): throat diameter $d^*$ or regulator "
            "pressure is too low for an impulsive transfer. Increase $d^*$ or raise the regulator setpoint."
        )
    if battery_Wh > c["max_battery_Wh"]:
        diagnostics.append(
            f"Battery depleted ({battery_Wh:.2f} Wh > {c['max_battery_Wh']:.2f} Wh): heater ran too long at high power. "
            "Shorten the burn (larger $d^*$ or higher $P_{{\\text{{reg}}}}$) or reduce heater power during one of the burns."
        )

    passed_all = all(item[1] for item in checks)
    base_pts = 70.0 * (sum(1 for item in checks if item[1]) / len(checks))
    eff_pts = min(15.0, prop_margin_pct * 0.5) + min(15.0, max(0.0, (min_T - c["min_T_K"]) * 0.3))
    score = round(base_pts + (eff_pts if passed_all else 0.0), 1)

    return {
        "passed_all": passed_all,
        "score": score,
        "checks": checks,
        "diagnostics": diagnostics,
        "prop_margin_pct": prop_margin_pct,
        "min_T": min_T,
        "peak_F": peak_F,
        "total_burn_s": total_burn_s,
        "battery_Wh": battery_Wh,
    }