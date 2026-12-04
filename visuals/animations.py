import numpy as np
import plotly.graph_objects as go


def _sample_phase_indices(res: dict, n_b1: int = 18, n_coast: int = 34, n_b2: int = 18) -> np.ndarray:
    """Sample balanced frame indices across Burn 1, Coast, and Burn 2."""
    t = np.asarray(res["t"], dtype=float)
    t_b1 = float(res.get("t_burn1_end", t[-1] * 0.1))
    t_coast = float(res.get("t_coast_end", t[-1] * 0.9))

    idx_b1 = np.where(t <= t_b1)[0]
    idx_coast = np.where((t > t_b1) & (t <= t_coast))[0]
    idx_b2 = np.where(t > t_coast)[0]

    def pick(arr, n):
        if len(arr) == 0:
            return np.array([], dtype=int)
        if len(arr) <= n:
            return arr
        return arr[np.linspace(0, len(arr) - 1, n, dtype=int)]

    combined = np.concatenate([pick(idx_b1, n_b1), pick(idx_coast, n_coast), pick(idx_b2, n_b2)])
    if len(combined) == 0:
        return np.linspace(0, len(t) - 1, 60, dtype=int)
    return np.unique(combined)


def plot_hohmann_animation(
    targets: dict,
    res: dict,
    min_temp_K: float = 230.0,
    show_eclipse: bool = False,
) -> go.Figure:
    """
    Build an interactive Plotly Hohmann transfer animation with:
    - Exaggerated LEO orbital rings for readability
    - Live thrust-scaled directional exhaust plume
    - Freeze-risk spacecraft color coding
    - Live on-chart thermodynamic HUD
    - Actual vs. Target orbit comparison on undershoot
    - Stage-by-stage playback controls (Burn 1, Coast, Burn 2, All, Pause)
    """
    # Exaggerated visual radii (Earth = 0.65, Start = 1.0, Target = 1.55)
    r_earth = 0.65
    r1 = 1.00
    r2_target = 1.55

    t_arr = np.asarray(res["t"], dtype=float)
    T_arr = np.asarray(res["T"], dtype=float)
    P_arr = np.asarray(res["P"], dtype=float) / 1e6
    F_arr = np.asarray(res["F"], dtype=float)
    dv_arr = np.asarray(res["dv"], dtype=float)

    t_b1_end = float(res.get("t_burn1_end", t_arr[-1] * 0.1))
    t_coast_end = float(res.get("t_coast_end", t_arr[-1] * 0.9))
    F_max = max(float(F_arr.max()), 1e-6)

    dv_target = float(targets["dv_total_m_s"])
    dv_achieved = float(dv_arr[-1])
    dv_ratio = min(1.0, max(0.0, dv_achieved / max(dv_target, 1e-6)))
    undershot = dv_achieved < 0.99 * dv_target
    r2_actual = r1 + (r2_target - r1) * dv_ratio

    # Transfer ellipse geometry (perigee at theta=0 -> r1, apogee at theta=pi -> r2_actual)
    a_tr = 0.5 * (r1 + r2_actual)
    e_tr = (r2_actual - r1) / (r2_actual + r1) if (r2_actual + r1) > 0 else 0.0

    def ellipse_pos(theta):
        r = a_tr * (1.0 - e_tr**2) / (1.0 + e_tr * np.cos(theta))
        return r * np.cos(theta), r * np.sin(theta)

    # Sample balanced frames
    frame_idxs = _sample_phase_indices(res)
    n_frames = len(frame_idxs)

    # Map each sampled frame to an orbital angle theta and radius
    xs, ys, txs, tys, phases = [], [], [], [], []
    for k, idx in enumerate(frame_idxs):
        tk = t_arr[idx]
        if tk <= t_b1_end:
            frac = tk / max(t_b1_end, 1e-6)
            theta = -0.35 * (1.0 - frac)  # approach perigee at theta = 0
            x, y = r1 * np.cos(theta), r1 * np.sin(theta)
            tx, ty = -np.sin(theta), np.cos(theta)
            phase = "BURN 1 (Perigee)"
        elif tk <= t_coast_end:
            frac = (tk - t_b1_end) / max(t_coast_end - t_b1_end, 1e-6)
            theta = np.pi * frac  # 0 -> pi along Hohmann transfer ellipse
            x, y = ellipse_pos(theta)
            x2, y2 = ellipse_pos(theta + 0.02)
            dx, dy = x2 - x, y2 - y
            norm = np.hypot(dx, dy) or 1.0
            tx, ty = dx / norm, dy / norm
            phase = "COAST (Transfer)"
        else:
            frac = (tk - t_coast_end) / max(t_arr[-1] - t_coast_end, 1e-6)
            theta = np.pi + 0.45 * frac  # circularize past apogee
            x, y = r2_actual * np.cos(theta), r2_actual * np.sin(theta)
            tx, ty = -np.sin(theta), np.cos(theta)
            phase = "BURN 2 (Apogee)"

        xs.append(x)
        ys.append(y)
        txs.append(tx)
        tys.append(ty)
        phases.append(phase)

    xs, ys = np.array(xs), np.array(ys)
    txs, tys = np.array(txs), np.array(tys)

    # --- Static Background Traces (Indices 0..4) ---
    th_circle = np.linspace(0, 2 * np.pi, 180)
    th_half = np.linspace(0, np.pi, 120)

    # 0. Earth
    earth_trace = go.Scatter(
        x=r_earth * np.cos(th_circle),
        y=r_earth * np.sin(th_circle),
        fill="toself",
        fillcolor="rgba(37, 99, 235, 0.85)",
        line=dict(color="#60a5fa", width=2),
        name="Earth",
        hoverinfo="skip",
    )

    # 1. Optional Eclipse Shadow (covers full upper-half coast phase, y >= 0)
    if show_eclipse:
        shadow_x = [-2.1, 2.1, 2.1, -2.1, -2.1]
        shadow_y = [0.0, 0.0, 2.1, 2.1, 0.0]
        eclipse_trace = go.Scatter(
            x=shadow_x,
            y=shadow_y,
            mode="lines",
            fill="toself",
            fillcolor="rgba(15, 23, 42, 0.55)",
            line=dict(color="rgba(148, 163, 184, 0.35)", width=1, dash="dot"),
            name="Earth Eclipse (Q_wall = 0 W)",
            hoverinfo="skip",
        )
    else:
        eclipse_trace = go.Scatter(x=[None], y=[None], showlegend=False, hoverinfo="skip")

    # 2. Initial Orbit
    orbit1_trace = go.Scatter(
        x=r1 * np.cos(th_circle),
        y=r1 * np.sin(th_circle),
        mode="lines",
        line=dict(color="#38bdf8", width=1.8, dash="dot"),
        name=f"Start Orbit ({targets.get('alt1_km', 400):.0f} km)",
        hoverinfo="skip",
    )

    # 3. Target Orbit
    orbit2_trace = go.Scatter(
        x=r2_target * np.cos(th_circle),
        y=r2_target * np.sin(th_circle),
        mode="lines",
        line=dict(color="#22c55e", width=2.0, dash="dash"),
        name=f"Target Orbit ({targets.get('alt2_km', 450):.0f} km)",
        hoverinfo="skip",
    )

    # 4. Transfer Ellipse (or Undershot Actual Orbit in red)
    if undershot:
        orbit_actual_trace = go.Scatter(
            x=r2_actual * np.cos(th_circle),
            y=r2_actual * np.sin(th_circle),
            mode="lines",
            line=dict(color="#ef4444", width=1.8, dash="dashdot"),
            name=f"Achieved Orbit ({dv_ratio*100:.0f}% Δv)",
            hoverinfo="skip",
        )
    else:
        ex, ey = ellipse_pos(th_half)
        orbit_actual_trace = go.Scatter(
            x=ex,
            y=ey,
            mode="lines",
            line=dict(color="rgba(251, 146, 60, 0.45)", width=1.5, dash="dot"),
            name="Hohmann Transfer",
            hoverinfo="skip",
        )

    def make_plume(k):
        fk = F_arr[frame_idxs[k]]
        if fk <= 0.05:
            return [None, None], [None, None]
        length = 0.14 + 0.24 * (fk / F_max)
        px = xs[k] - txs[k] * length
        py = ys[k] - tys[k] * length
        return [xs[k], px], [ys[k], py]

    def make_hud(k):
        idx = frame_idxs[k]
        tk = t_arr[idx]
        Tk = T_arr[idx]
        Pk = P_arr[idx]
        Fk = F_arr[idx]
        dvk = dv_arr[idx]
        freeze_tag = "  <b style='color:#ef4444'>[FREEZE!]</b>" if Tk < min_temp_K else ""
        return dict(
            x=0.015,
            y=0.985,
            xref="paper",
            yref="paper",
            xanchor="left",
            yanchor="top",
            align="left",
            showarrow=False,
            bgcolor="rgba(15, 23, 42, 0.88)",
            bordercolor="#334155",
            borderwidth=1,
            borderpad=7,
            font=dict(size=12, color="#e2e8f0", family="monospace"),
            text=(
                f"<b>{phases[k]}</b><br>"
                f"t  = {tk/60.0:5.1f} min<br>"
                f"T  = {Tk:5.1f} K{freeze_tag}<br>"
                f"P  = {Pk:5.2f} MPa<br>"
                f"F  = {Fk:5.2f} N<br>"
                f"Δv = {dvk:5.2f} m/s"
            ),
        )

    # --- Dynamic Traces (Indices 5, 6, 7) ---
    p0x, p0y = make_plume(0)
    c0 = "#ef4444" if T_arr[frame_idxs[0]] < min_temp_K else "#38bdf8"

    trail_trace = go.Scatter(
        x=[xs[0]],
        y=[ys[0]],
        mode="lines",
        line=dict(color="#f8fafc", width=2.5),
        name="Flight Path",
    )
    plume_trace = go.Scatter(
        x=p0x,
        y=p0y,
        mode="lines",
        line=dict(color="#fb923c", width=6),
        name="Thruster Plume",
        hoverinfo="skip",
    )
    sat_trace = go.Scatter(
        x=[xs[0]],
        y=[ys[0]],
        mode="markers",
        marker=dict(size=13, color=c0, symbol="diamond", line=dict(color="#ffffff", width=1.5)),
        name="CubeSat",
    )

    # --- Animation Frames (only redraw dynamic traces 5, 6, 7 + HUD) ---
    frames = []
    for k in range(n_frames):
        pkx, pky = make_plume(k)
        ck = "#ef4444" if T_arr[frame_idxs[k]] < min_temp_K else "#38bdf8"
        frames.append(
            go.Frame(
                name=str(k),
                traces=[5, 6, 7],
                data=[
                    go.Scatter(x=xs[: k + 1], y=ys[: k + 1]),
                    go.Scatter(x=pkx, y=pky),
                    go.Scatter(
                        x=[xs[k]],
                        y=[ys[k]],
                        marker=dict(size=13, color=ck, symbol="diamond", line=dict(color="#ffffff", width=1.5)),
                    ),
                ],
                layout=go.Layout(annotations=[make_hud(k)]),
            )
        )

    fig = go.Figure(
        data=[
            eclipse_trace,
            earth_trace,
            orbit1_trace,
            orbit2_trace,
            orbit_actual_trace,
            trail_trace,
            plume_trace,
            sat_trace,
        ],
        frames=frames,
    )

    # Group frame names by mission stage for step-by-step playback
    b1_frames = [str(k) for k in range(n_frames) if phases[k].startswith("BURN 1")]
    coast_frames = [str(k) for k in range(n_frames) if phases[k].startswith("COAST")]
    b2_frames = [str(k) for k in range(n_frames) if phases[k].startswith("BURN 2")]
    anim_opts = dict(frame=dict(duration=65, redraw=True), fromcurrent=False, transition=dict(duration=0))

    fig.update_layout(
        template="plotly_dark",
        height=560,
        margin=dict(l=15, r=15, t=50, b=85),
        xaxis=dict(range=[-1.95, 1.95], visible=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[-1.75, 1.75], visible=False),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5,
            font=dict(size=11),
        ),
        annotations=[make_hud(0)],
        updatemenus=[
            dict(
                type="buttons",
                direction="left",
                x=0.015,
                y=-0.04,
                xanchor="left",
                yanchor="top",
                showactive=False,
                bgcolor="#1e293b",
                bordercolor="#475569",
                font=dict(color="#f8fafc", size=11),
                buttons=[
                    dict(label="▶ Burn 1", method="animate", args=[b1_frames, anim_opts]),
                    dict(label="▶ Coast", method="animate", args=[coast_frames, anim_opts]),
                    dict(label="▶ Burn 2", method="animate", args=[b2_frames, anim_opts]),
                    dict(
                        label="▶ All",
                        method="animate",
                        args=[None, dict(frame=dict(duration=65, redraw=True), fromcurrent=True, transition=dict(duration=0))],
                    ),
                    dict(
                        label="⏸",
                        method="animate",
                        args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate", transition=dict(duration=0))],
                    ),
                ],
            )
        ],
        sliders=[
            dict(
                active=0,
                x=0.38,
                len=0.60,
                y=-0.02,
                yanchor="top",
                currentvalue=dict(visible=False),
                pad=dict(t=0, b=0),
                steps=[
                    dict(
                        method="animate",
                        args=[[str(k)], dict(mode="immediate", frame=dict(duration=0, redraw=True), transition=dict(duration=0))],
                        label="",
                    )
                    for k in range(n_frames)
                ],
            )
        ],
    )

    return fig