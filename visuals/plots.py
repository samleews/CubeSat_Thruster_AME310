import numpy as np
import plotly.graph_objects as go


METRIC_CONFIG = {
    "Cumulative Δv [m/s]": ("dv", 1.0, "#4ade80"),
    "Tank Pressure P(t) [MPa]": ("P", 1e-6, "#38bdf8"),
    "Tank Temperature T(t) [K]": ("T", 1.0, "#f97316"),
    "Propellant Mass m(t) [kg]": ("m", 1.0, "#a78bfa"),
    "Thruster Force F(t) [N]": ("F", 1.0, "#e879f9"),
    "Specific Impulse Isp [s]": ("isp", 1.0, "#facc15"),
    "Effective Nozzle Efficiency η_N [%]": ("eta_eff", 100.0, "#c084fc"),
    "Throat Temperature T* [K]": ("T_throat", 1.0, "#38bdf8"),
    "Open Throat Area [%]": ("throat_open_frac", 100.0, "#22c55e"),
}


def plot_energy_balance(cons: dict) -> go.Figure:
    """Bar chart comparing initial internal energy, wall heat input, enthalpy outflow, and final internal energy."""
    labels = ["Initial U₁", "+ Tank Heat Q_in", "- Enthalpy Out E_out", "Final U₂"]
    values = [cons["U_init_kJ"], cons["Q_in_kJ"], -cons["E_out_kJ"], cons["U_final_kJ"]]
    colors = ["#38bdf8", "#facc15", "#f97316", "#4ade80"]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            marker_color=colors,
            text=[f"{v:.1f} kJ" for v in values],
            textposition="auto",
        )
    )
    fig.update_layout(
        title="Control Volume First Law Energy Balance [kJ]",
        yaxis_title="Energy [kJ]",
        template="plotly_dark",
        height=320,
        margin=dict(l=40, r=20, t=45, b=40),
    )
    return fig


def plot_comparison_overlay(case_a: dict, case_b: dict, metric_label: str) -> go.Figure:
    """Overlay two saved Free-Play runs on a single chart for direct comparison."""
    key, scale, _ = METRIC_CONFIG[metric_label]
    t_a = np.asarray(case_a["res"]["t"], dtype=float)
    t_b = np.asarray(case_b["res"]["t"], dtype=float)
    y_a = np.asarray(case_a["res"][key], dtype=float) * float(scale)
    y_b = np.asarray(case_b["res"][key], dtype=float) * float(scale)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=t_a,
            y=y_a,
            mode="lines",
            name=f"Case A: {case_a['label']}",
            line=dict(color="#38bdf8", width=3),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=t_b,
            y=y_b,
            mode="lines",
            name=f"Case B: {case_b['label']}",
            line=dict(color="#f97316", width=3, dash="dash"),
        )
    )

    if key == "T":
        fig.add_hline(y=230.0, line_dash="dot", line_color="#ef4444", annotation_text="Valve Freeze (230 K)")
    elif key == "T_throat":
        fig.add_hline(y=215.0, line_dash="dot", line_color="#ef4444", annotation_text="Nozzle Freeze (215 K)")

    fig.update_layout(
        title=f"Case A vs. Case B — {metric_label}",
        xaxis_title="Burn Time [s]",
        yaxis_title=metric_label,
        template="plotly_dark",
        height=400,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
        margin=dict(l=50, r=25, t=60, b=45),
    )
    return fig