import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

G0 = 9.80665
M_MIN_KG = 1e-3     # 1 g residual propellant floor
P_MIN_PA = 5.0e4    # 0.05 MPa residual pressure cutoff


def solve_exit_mach(area_ratio: float, gamma: float) -> float:
    """Solve the supersonic area-Mach relation for exit Mach number M_e."""
    if area_ratio <= 1.0:
        return 1.0
    gp1 = gamma + 1.0
    gm1 = gamma - 1.0
    exp = gp1 / (2.0 * gm1)

    def residual(M: float) -> float:
        return (1.0 / M) * ((2.0 / gp1) * (1.0 + 0.5 * gm1 * M * M)) ** exp - area_ratio

    return float(brentq(residual, 1.0 + 1e-6, 30.0))


def nozzle_performance(
    P_tank: float,
    T_tank: float,
    gas,
    A_throat: float,
    area_ratio: float,
    M_exit: float,
    eta_nozzle: float,
    Q_heater: float,
    use_regulator: bool,
    P_reg_set: float,
) -> tuple[float, float, float]:
    """
    Compute instantaneous choked mass flow rate [kg/s], thrust [N], and Isp [s].
    Includes pressure regulation and resistojet stagnation heating.
    """
    if P_tank <= P_MIN_PA or T_tank <= 50.0:
        return 0.0, 0.0, 0.0

    gamma = gas.gamma
    R = gas.R
    cp = gas.cp
    P0 = min(P_tank, P_reg_set) if use_regulator else P_tank
    if P0 <= P_MIN_PA:
        return 0.0, 0.0, 0.0

    choke_factor = np.sqrt((gamma / R) * (2.0 / (gamma + 1.0)) ** ((gamma + 1.0) / (gamma - 1.0)))

    # Fixed-point iteration coupling mdot and resistojet stagnation temperature T0
    T0 = T_tank
    mdot = 0.0
    for _ in range(4):
        mdot = P0 * A_throat * choke_factor / np.sqrt(max(T0, 50.0))
        if Q_heater > 0.0 and mdot > 1e-9:
            T0 = T_tank + min(Q_heater / (mdot * cp), 600.0)
        else:
            T0 = T_tank
            break

    # Supersonic expansion to vacuum (P_ambient = 0)
    gm1 = gamma - 1.0
    temp_ratio = 1.0 + 0.5 * gm1 * M_exit * M_exit
    T_exit = T0 / temp_ratio
    P_exit = P0 / (temp_ratio ** (gamma / gm1))

    v_exit_ideal = M_exit * np.sqrt(gamma * R * T_exit)
    v_exit = np.sqrt(max(eta_nozzle, 0.0)) * v_exit_ideal
    A_exit = A_throat * area_ratio

    F = mdot * v_exit + P_exit * A_exit
    isp = F / (mdot * G0) if mdot > 1e-12 else 0.0
    return float(mdot), float(F), float(isp)


def _integrate_burn_segment(
    gas,
    V_tank: float,
    m_start: float,
    T_start: float,
    m_dry: float,
    A_throat: float,
    area_ratio: float,
    M_exit: float,
    eta_nozzle: float,
    Q_heater: float,
    Q_tank_wall: float,
    use_regulator: bool,
    P_reg_set: float,
    t_max: float,
    dv_target: float | None = None,
    n_points: int = 120,
    phase_label: str = "burn",
) -> dict:
    """Integrate a single thruster burn segment with empty-tank and optional delta-v cutoffs."""
    R = gas.R
    cp = gas.cp
    cv = getattr(gas, "cv", cp - R)

    def ode(t, y):
        m, T, dv, e_out = y
        if m <= M_MIN_KG:
            return [0.0, 0.0, 0.0, 0.0]

        T_safe = max(T, 50.0)
        P = (m * R * T_safe) / V_tank
        if P <= P_MIN_PA:
            return [0.0, 0.0, 0.0, 0.0]

        mdot, F, _ = nozzle_performance(
            P, T_safe, gas, A_throat, area_ratio, M_exit,
            eta_nozzle, Q_heater, use_regulator, P_reg_set,
        )
        dm_dt = -mdot
        dT_dt = (Q_tank_wall - mdot * R * T_safe) / (m * cv)
        ddv_dt = F / (m_dry + m)
        de_out_dt = mdot * cp * T_safe
        return [dm_dt, dT_dt, ddv_dt, de_out_dt]

    def empty_tank_event(t, y):
        m, T = y[0], max(y[1], 50.0)
        P = (m * R * T) / V_tank
        return min(m - M_MIN_KG, (P - P_MIN_PA) / 1e6)

    empty_tank_event.terminal = True
    empty_tank_event.direction = -1

    events = [empty_tank_event]
    if dv_target is not None and dv_target > 0.0:
        def dv_event(t, y):
            return y[2] - dv_target

        dv_event.terminal = True
        dv_event.direction = 1
        events.append(dv_event)

    y0 = [max(m_start, M_MIN_KG), max(T_start, 50.0), 0.0, 0.0]
    if t_max <= 0.0 or y0[0] <= M_MIN_KG or (y0[0] * R * y0[1] / V_tank) <= P_MIN_PA:
        t_arr = np.array([0.0])
        m_arr = np.array([y0[0]])
        T_arr = np.array([y0[1]])
        P_arr = np.array([(y0[0] * R * y0[1]) / V_tank])
        z = np.array([0.0])
        return {
            "t": t_arr, "P": P_arr, "T": T_arr, "m": m_arr,
            "F": z, "isp": z, "dv": z, "mdot": z, "m_dot": z,
            "Q_in": z, "E_out": z,
            "phase": np.array([phase_label]),
            "Q_wall_total": 0.0, "Q_heater_total": 0.0, "Q_in_total": 0.0, "E_out_total": 0.0,
        }

    sol = solve_ivp(
        ode,
        (0.0, t_max),
        y0,
        method="RK45",
        events=events,
        rtol=1e-6,
        atol=1e-8,
        dense_output=True,
    )

    t_end = float(sol.t[-1])
    t_eval = np.linspace(0.0, t_end, max(n_points, 2)) if t_end > 0.0 else np.array([0.0])
    Y = sol.sol(t_eval) if t_end > 0.0 else np.array(y0)[:, None]

    m_arr = np.maximum(Y[0], M_MIN_KG)
    T_arr = np.maximum(Y[1], 50.0)
    dv_arr = np.maximum(Y[2], 0.0)
    E_out_arr = np.maximum(Y[3], 0.0)
    E_out_total = float(E_out_arr[-1])
    Q_in_arr = Q_tank_wall * t_eval
    P_arr = (m_arr * R * T_arr) / V_tank

    F_arr = np.zeros_like(t_eval)
    isp_arr = np.zeros_like(t_eval)
    mdot_arr = np.zeros_like(t_eval)
    for i in range(len(t_eval)):
        if m_arr[i] > M_MIN_KG * 1.001 and P_arr[i] > P_MIN_PA * 1.001:
            mdot_i, F_i, isp_i = nozzle_performance(
                P_arr[i], T_arr[i], gas, A_throat, area_ratio, M_exit,
                eta_nozzle, Q_heater, use_regulator, P_reg_set,
            )
            mdot_arr[i], F_arr[i], isp_arr[i] = mdot_i, F_i, isp_i

    Q_wall_total = float(Q_tank_wall * t_end)
    Q_heater_total = float(Q_heater * t_end)
    return {
        "t": t_eval,
        "P": P_arr,
        "T": T_arr,
        "m": m_arr,
        "F": F_arr,
        "isp": isp_arr,
        "dv": dv_arr,
        "mdot": mdot_arr,
        "m_dot": mdot_arr,
        "Q_in": Q_in_arr,
        "E_out": E_out_arr,
        "phase": np.full(len(t_eval), phase_label),
        "Q_wall_total": Q_wall_total,
        "Q_heater_total": Q_heater_total,
        "Q_in_total": Q_wall_total,
        "E_out_total": E_out_total,
    }


def _integrate_coast_segment(
    gas,
    V_tank: float,
    m_start: float,
    T_start: float,
    Q_tank_wall: float,
    t_coast: float,
    n_points: int = 50,
) -> dict:
    """Integrate an isochoric (closed-valve) coast phase with ambient wall heating."""
    R = gas.R
    cv = getattr(gas, "cv", gas.cp - R)
    m_safe = max(m_start, M_MIN_KG)

    t_eval = np.linspace(0.0, t_coast, max(n_points, 2))
    dT_dt = Q_tank_wall / (m_safe * cv) if m_safe > M_MIN_KG else 0.0
    # Cap passive wall warming at realistic sunlit spacecraft equilibrium (340 K)
    T_arr = np.minimum(T_start + dT_dt * t_eval, 340.0)
    m_arr = np.full_like(t_eval, m_safe)
    P_arr = (m_arr * R * T_arr) / V_tank
    z = np.zeros_like(t_eval)

    Q_in_arr = m_safe * cv * (T_arr - T_start)
    Q_wall_total = float(Q_in_arr[-1])
    return {
        "t": t_eval,
        "P": P_arr,
        "T": T_arr,
        "m": m_arr,
        "F": z,
        "isp": z,
        "dv": z,
        "mdot": z,
        "m_dot": z,
        "Q_in": Q_in_arr,
        "E_out": z,
        "phase": np.full(len(t_eval), "coast"),
        "Q_wall_total": Q_wall_total,
        "Q_heater_total": 0.0,
        "Q_in_total": Q_wall_total,
        "E_out_total": 0.0,
    }


def _concat_segments(segments: list[dict]) -> dict:
    """Concatenate sequential burn/coast segments into a single continuous telemetry dict."""
    out = {}
    t_list, P_list, T_list, m_list = [], [], [], []
    F_list, isp_list, dv_list, mdot_list = [], [], [], []
    qin_list, eout_list, phase_list = [], [], []
    t_offset = 0.0
    dv_offset = 0.0
    qin_offset = 0.0
    eout_offset = 0.0
    Q_wall_tot = 0.0
    Q_htr_tot = 0.0
    Q_in_tot = 0.0
    E_out_tot = 0.0

    for idx, seg in enumerate(segments):
        sl = slice(0, None) if idx == 0 else slice(1, None)
        t_list.append(seg["t"][sl] + t_offset)
        P_list.append(seg["P"][sl])
        T_list.append(seg["T"][sl])
        m_list.append(seg["m"][sl])
        F_list.append(seg["F"][sl])
        isp_list.append(seg["isp"][sl])
        dv_list.append(seg["dv"][sl] + dv_offset)
        mdot_list.append(seg["mdot"][sl])
        qin_list.append(seg["Q_in"][sl] + qin_offset)
        eout_list.append(seg["E_out"][sl] + eout_offset)
        phase_list.append(seg["phase"][sl])

        t_offset += float(seg["t"][-1])
        dv_offset += float(seg["dv"][-1])
        qin_offset += float(seg["Q_in"][-1])
        eout_offset += float(seg["E_out"][-1])
        Q_wall_tot += float(seg["Q_wall_total"])
        Q_htr_tot += float(seg["Q_heater_total"])
        Q_in_tot += float(seg["Q_in_total"])
        E_out_tot += float(seg["E_out_total"])

    mdot_all = np.concatenate(mdot_list)
    out.update({
        "t": np.concatenate(t_list),
        "P": np.concatenate(P_list),
        "T": np.concatenate(T_list),
        "m": np.concatenate(m_list),
        "F": np.concatenate(F_list),
        "isp": np.concatenate(isp_list),
        "dv": np.concatenate(dv_list),
        "mdot": mdot_all,
        "m_dot": mdot_all,
        "Q_in": np.concatenate(qin_list),
        "E_out": np.concatenate(eout_list),
        "phase": np.concatenate(phase_list),
        "m_init": float(segments[0]["m"][0]),
        "Q_wall_total": Q_wall_tot,
        "Q_heater_total": Q_htr_tot,
        "Q_in_total": Q_in_tot,
        "E_out_total": E_out_tot,
    })
    return out


def simulate_freeplay_blowdown(
    gas,
    V_tank: float,
    P_init: float,
    T_init: float,
    m_dry: float,
    A_throat: float,
    area_ratio: float,
    burn_duration: float,
    eta_nozzle: float = 0.92,
    use_heater: bool = False,
    Q_heater: float = 0.0,
    Q_tank_wall: float = 0.0,
    use_regulator: bool = False,
    P_reg_set: float = 5e6,
    n_frames: int = 140,
) -> dict:
    """Simulate a single Free-Play blowdown (regulated or unregulated, heated or cold-gas)."""
    M_exit = solve_exit_mach(area_ratio, gas.gamma)
    m_init = (P_init * V_tank) / (gas.R * T_init)
    Q_h = Q_heater if use_heater else 0.0

    seg = _integrate_burn_segment(
        gas=gas,
        V_tank=V_tank,
        m_start=m_init,
        T_start=T_init,
        m_dry=m_dry,
        A_throat=A_throat,
        area_ratio=area_ratio,
        M_exit=M_exit,
        eta_nozzle=eta_nozzle,
        Q_heater=Q_h,
        Q_tank_wall=Q_tank_wall,
        use_regulator=use_regulator,
        P_reg_set=P_reg_set,
        t_max=burn_duration,
        dv_target=None,
        n_points=n_frames,
        phase_label="burn",
    )
    seg["m_init"] = float(m_init)
    return seg


def simulate_hohmann_mission(
    gas,
    V_tank: float,
    P_init: float,
    T_init: float,
    m_dry: float,
    A_throat: float,
    area_ratio: float,
    dv1_target: float,
    dv2_target: float,
    t_coast: float,
    eta_nozzle: float = 0.92,
    Q_heater: float = 0.0,
    Q_tank_wall: float = 0.0,
    regulated: bool = False,
    P_reg_set: float = 5e6,
    max_burn_s: float = 600.0,
) -> dict:
    """Simulate Burn 1 -> Coast -> Burn 2 Hohmann transfer segments with empty-tank protection."""
    M_exit = solve_exit_mach(area_ratio, gas.gamma)
    m_init = (P_init * V_tank) / (gas.R * T_init)

    # Burn 1
    seg1 = _integrate_burn_segment(
        gas=gas,
        V_tank=V_tank,
        m_start=m_init,
        T_start=T_init,
        m_dry=m_dry,
        A_throat=A_throat,
        area_ratio=area_ratio,
        M_exit=M_exit,
        eta_nozzle=eta_nozzle,
        Q_heater=Q_heater,
        Q_tank_wall=Q_tank_wall,
        use_regulator=regulated,
        P_reg_set=P_reg_set,
        t_max=max_burn_s,
        dv_target=dv1_target,
        n_points=90,
        phase_label="burn1",
    )
    segments = [seg1]
    t_burn1_end = float(seg1["t"][-1])

    # Coast phase
    if t_coast > 0.0:
        seg_coast = _integrate_coast_segment(
            gas=gas,
            V_tank=V_tank,
            m_start=float(seg1["m"][-1]),
            T_start=float(seg1["T"][-1]),
            Q_tank_wall=Q_tank_wall,
            t_coast=t_coast,
            n_points=45,
        )
        segments.append(seg_coast)
        t_coast_end = t_burn1_end + float(seg_coast["t"][-1])
    else:
        t_coast_end = t_burn1_end

    # Burn 2 (if requested in a single-call mission)
    if dv2_target > 0.0:
        last = segments[-1]
        seg2 = _integrate_burn_segment(
            gas=gas,
            V_tank=V_tank,
            m_start=float(last["m"][-1]),
            T_start=float(last["T"][-1]),
            m_dry=m_dry,
            A_throat=A_throat,
            area_ratio=area_ratio,
            M_exit=M_exit,
            eta_nozzle=eta_nozzle,
            Q_heater=Q_heater,
            Q_tank_wall=Q_tank_wall,
            use_regulator=regulated,
            P_reg_set=P_reg_set,
            t_max=max_burn_s,
            dv_target=dv2_target,
            n_points=90,
            phase_label="burn2",
        )
        segments.append(seg2)
        t_burn2_end = t_coast_end + float(seg2["t"][-1])
    else:
        t_burn2_end = t_coast_end

    out = _concat_segments(segments)
    out["t_burn1_end"] = t_burn1_end
    out["t_coast_end"] = t_coast_end
    out["t_burn2_end"] = t_burn2_end
    return out