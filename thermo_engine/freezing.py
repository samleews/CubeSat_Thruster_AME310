import numpy as np


def throat_static_temp(T_tank: float, gamma: float, cp: float, mdot: float, Q_heater: float) -> float:
    """Compute nozzle throat static temperature T* [K] including resistojet heating."""
    dT_heater = (Q_heater / (mdot * cp)) if (Q_heater > 0.0 and mdot > 1e-9) else 0.0
    T0_nozzle = T_tank + min(dT_heater, 600.0)
    return T0_nozzle * (2.0 / (gamma + 1.0))


def throat_plugging_rate(
    alpha: float,
    T_throat: float,
    T_freeze: float = 215.0,
    k_ice: float = 1.2e-3,
    k_melt: float = 2.0e-3,
    coasting: bool = False,
) -> float:
    """
    Rate of change d(alpha)/dt for open throat area fraction alpha = A*(t) / A*_0.
    - Freezes/plugs during firing when T_throat < T_freeze.
    - Thaws when T_throat > T_freeze, or sublimates slowly into vacuum during coast.
    """
    if (not coasting) and T_throat < T_freeze and alpha > 0.05:
        return -k_ice * alpha * (T_freeze - T_throat)
    if alpha < 1.0:
        if T_throat > T_freeze:
            return k_melt * (1.0 - alpha) * (T_throat - T_freeze)
        if coasting:
            # Slow vacuum sublimation even before full thermal soakback
            return 0.0025 * (1.0 - alpha)
    return 0.0


def apply_post_freeze_telemetry(
    res: dict,
    gamma: float,
    cp: float,
    Q_heater: float,
    eta_nozzle: float = 0.92,
    T_freeze: float = 215.0,
    k_ice: float = 1.2e-3,
    Q_wall_coast: float = 2.0,
) -> dict:
    """
    Integrate throat plugging during burns and thermal soakback + vacuum sublimation
    thawing during coast phases, computing real-time effective nozzle efficiency eta_eff(t).
    """
    t = np.asarray(res["t"], dtype=float)
    T = np.asarray(res["T"], dtype=float)
    F = np.asarray(res["F"], dtype=float)
    mdot = np.asarray(res.get("mdot", res.get("m_dot", np.zeros_like(t))), dtype=float)

    n = len(t)
    T_throat = np.zeros(n)
    alpha = np.ones(n)

    sunlit = Q_wall_coast > 0.0
    tau_soak = 180.0 if sunlit else 420.0   # thermal soakback time constant [s]
    k_melt_coast = 3.5e-3 if sunlit else 1.5e-3

    for i in range(n):
        coasting = F[i] <= 1e-4
        dt = (t[i] - t[i - 1]) if i > 0 else 0.0

        if coasting:
            # Bus thermal soakback warms the nozzle toward tank/bus temperature
            T_eq = T[i] + (15.0 if sunlit else 5.0)
            if i == 0:
                T_throat[i] = T_eq
            else:
                T_throat[i] = T_throat[i - 1] + (T_eq - T_throat[i - 1]) * (1.0 - np.exp(-dt / tau_soak))
        else:
            T_throat[i] = throat_static_temp(T[i], gamma, cp, mdot[i], Q_heater)

        if i > 0:
            d_alpha = throat_plugging_rate(
                alpha[i - 1],
                T_throat[i - 1],
                T_freeze=T_freeze,
                k_ice=k_ice,
                k_melt=k_melt_coast if coasting else 2.0e-3,
                coasting=coasting,
            )
            alpha[i] = float(np.clip(alpha[i - 1] + d_alpha * dt, 0.05, 1.0))

    eta_eff = eta_nozzle * (0.55 + 0.45 * alpha)

    out = dict(res)
    out["T_throat"] = T_throat
    out["throat_open_frac"] = alpha
    out["ice_buildup"] = 1.0 - alpha
    out["F_plugged"] = F * alpha
    out["eta_eff"] = eta_eff
    return out