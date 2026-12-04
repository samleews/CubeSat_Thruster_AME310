import json
import numpy as np


def render_live_freeplay_player(
    res: dict,
    gas_name: str = "Nitrogen",
    use_regulator: bool = False,
    use_heater: bool = False,
    Q_heater: float = 0.0,
    burn_duration: float = 90.0,
    T_freeze: float = 215.0,
    T_valve_freeze: float = 230.0,
) -> str:
    """Return self-contained HTML5 Canvas 2D thruster schematic + 6 synchronized live telemetry plots."""
    t = np.asarray(res["t"], dtype=float)
    P_MPa = np.asarray(res["P"], dtype=float) / 1e6
    T_tank = np.asarray(res["T"], dtype=float)
    F_nom = np.asarray(res["F"], dtype=float)
    F = np.asarray(res.get("F_plugged", res["F"]), dtype=float)
    dv = np.asarray(res["dv"], dtype=float)
    T_throat = np.asarray(res.get("T_throat", T_tank * 0.83), dtype=float)
    open_pct = 100.0 * np.asarray(res.get("throat_open_frac", np.ones_like(t)), dtype=float)
    eta_pct = 100.0 * np.asarray(res.get("eta_eff", np.full_like(t, 0.92)), dtype=float)

    phase = np.asarray(res.get("phase", np.full(len(t), "burn")), dtype=str)
    coast_mask = (phase == "coast")
    if np.any(coast_mask):
        t_coast_dur = float(t[coast_mask][-1] - t[coast_mask][0])
        coast_mult = max(1.0, t_coast_dur / 5.0)  # ~5 s coast playback at 1x
    else:
        coast_mult = 1.0

    n = len(t)
    idx = np.linspace(0, n - 1, min(n, 140), dtype=int)
    payload = {
        "t": np.round(t[idx], 2).tolist(),
        "P": np.round(P_MPa[idx], 3).tolist(),
        "T": np.round(T_tank[idx], 2).tolist(),
        "F": np.round(F[idx], 3).tolist(),
        "F_nom": np.round(F_nom[idx], 3).tolist(),
        "F_max": float(max(F_nom.max(), 1e-3)),
        "dv": np.round(dv[idx], 2).tolist(),
        "T_throat": np.round(T_throat[idx], 2).tolist(),
        "open_pct": np.round(open_pct[idx], 1).tolist(),
        "eta_pct": np.round(eta_pct[idx], 2).tolist(),
        "phase": phase[idx].tolist(),
        "coast_mult": round(coast_mult, 1),
        "gas_name": gas_name,
        "use_regulator": bool(use_regulator),
        "use_heater": bool(use_heater and Q_heater > 0),
        "Q_heater": float(Q_heater if use_heater else 0.0),
        "T_freeze": float(T_freeze),
        "T_valve_freeze": float(T_valve_freeze),
    }
    data_json = json.dumps(payload)

    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, sans-serif; }}
  html, body {{ background: transparent; color: #e2e8f0; overflow: hidden; }}
  #container {{ width: 100%; padding: 8px; }}
  #stage {{
    position: relative; width: 100%; height: 280px; background: #0f172a;
    border: 1px solid #1e293b; border-radius: 10px; overflow: hidden;
  }}
  #schematic {{ width: 100%; height: 100%; display: block; }}
  #controls {{
    display: flex; align-items: center; gap: 10px; margin: 10px 0;
    background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 8px 12px;
  }}
  button {{
    background: #2563eb; color: #fff; border: none; border-radius: 6px;
    padding: 5px 12px; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
  }}
  button:hover {{ background: #1d4ed8; }}
  select {{
    background: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px;
    padding: 4px 8px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  input[type=range] {{ flex: 1; accent-color: #38bdf8; cursor: pointer; }}
  #tlabel {{ font-family: monospace; font-size: 12px; color: #94a3b8; min-width: 125px; text-align: right; }}
  #plots {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }}
  .plot-card {{
    background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 8px;
  }}
  .plot-hdr {{
    display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 4px;
  }}
  .plot-title {{ font-size: 11.5px; font-weight: 700; color: #cbd5e1; }}
  .plot-val {{ font-family: monospace; font-size: 11.5px; font-weight: 700; color: #38bdf8; }}
  .math {{ font-family: "Times New Roman", Cambria, Georgia, serif; font-size: 13px; font-weight: 600; }}
  .plot-canvas {{ width: 100%; height: 155px; display: block; }}
</style>
</head>
<body>
<div id="container">
  <div id="stage">
    <canvas id="schematic"></canvas>
  </div>

  <div id="controls">
    <button id="playBtn">▶ Play</button>
    <select id="speedSel" title="Playback Speed">
      <option value="0.5">0.5×</option>
      <option value="1" selected>1× (Real Time)</option>
      <option value="2">2×</option>
      <option value="5">5×</option>
      <option value="10">10×</option>
      <option value="25">25×</option>
    </select>
    <input id="scrubber" type="range" min="0" max="1" value="0" step="1" />
    <span id="tlabel">t = 0.0 s</span>
  </div>

  <div id="plots">
    <div class="plot-card">
      <div class="plot-hdr"><span class="plot-title">Tank Pressure <span class="math"><i>P</i></span> [MPa]</span><span class="plot-val" id="v_P">—</span></div>
      <canvas class="plot-canvas" id="c_P"></canvas>
    </div>
    <div class="plot-card">
      <div class="plot-hdr"><span class="plot-title">Tank Temp <span class="math"><i>T</i></span> [K]</span><span class="plot-val" id="v_T">—</span></div>
      <canvas class="plot-canvas" id="c_T"></canvas>
    </div>
    <div class="plot-card">
      <div class="plot-hdr"><span class="plot-title">Thrust <span class="math"><i>F</i></span> [N]</span><span class="plot-val" id="v_F">—</span></div>
      <canvas class="plot-canvas" id="c_F"></canvas>
    </div>
    <div class="plot-card">
      <div class="plot-hdr"><span class="plot-title">Cumulative <span class="math">&Delta;<i>v</i></span> [m/s]</span><span class="plot-val" id="v_dv">—</span></div>
      <canvas class="plot-canvas" id="c_dv"></canvas>
    </div>
    <div class="plot-card">
      <div class="plot-hdr"><span class="plot-title">Effective Nozzle <span class="math"><i>&eta;</i><sub><i>N</i></sub>(<i>t</i>)</span> [%]</span><span class="plot-val" id="v_eta" style="color:#c084fc;">—</span></div>
      <canvas class="plot-canvas" id="c_eta"></canvas>
    </div>
    <div class="plot-card">
      <div class="plot-hdr"><span class="plot-title">Throat <span class="math"><i>T</i><sup>*</sup></span> [K] &amp; Open Area [%]</span><span class="plot-val" id="v_thr" style="color:#4ade80;">—</span></div>
      <canvas class="plot-canvas" id="c_thr"></canvas>
    </div>
  </div>
</div>

<script>
const D = {data_json};
const sch = document.getElementById("schematic");
const sctx = sch.getContext("2d");

function tempColorCSS(T) {{
  const stops = [
    [180, 37, 99, 235],
    [235, 56, 189, 248],
    [290, 34, 197, 94],
    [355, 245, 158, 11],
    [420, 239, 68, 68],
  ];
  const Tc = Math.max(180, Math.min(420, T));
  for (let i = 0; i < stops.length - 1; i++) {{
    const a = stops[i], b = stops[i + 1];
    if (Tc >= a[0] && Tc <= b[0]) {{
      const u = (Tc - a[0]) / (b[0] - a[0]);
      const r = Math.round(a[1] + (b[1] - a[1]) * u);
      const g = Math.round(a[2] + (b[2] - a[2]) * u);
      const bl = Math.round(a[3] + (b[3] - a[3]) * u);
      return `rgb(${{r}},${{g}},${{bl}})`;
    }}
  }}
  return "rgb(34,197,94)";
}}

function drawSchematic(idx) {{
  const dpr = window.devicePixelRatio || 1;
  const W = sch.clientWidth, H = sch.clientHeight;
  if (sch.width !== W * dpr || sch.height !== H * dpr) {{
    sch.width = W * dpr; sch.height = H * dpr;
  }}
  sctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  sctx.clearRect(0, 0, W, H);

  const P = D.P[idx], T = D.T[idx], F = D.F[idx], Tth = D.T_throat[idx], openP = D.open_pct[idx];
  const cy = H * 0.54;
  const valveFrozen = T < D.T_valve_freeze;
  const nozFrozen = Tth < D.T_freeze || openP < 95.0;

  sctx.fillStyle = "#94a3b8";
  sctx.font = "600 12px monospace";
  sctx.fillText(`PROPELLANT: ${{D.gas_name}}   |   P = ${{P.toFixed(2)}} MPa   |   T_tank = ${{T.toFixed(1)}} K   |   T* = ${{Tth.toFixed(1)}} K`, 16, 24);

  const statusText = (valveFrozen && nozFrozen) ? "❄ VALVE + NOZZLE FREEZE"
    : valveFrozen ? "❄ VALVE FREEZE (< 230 K)"
    : nozFrozen ? "❄ NOZZLE PLUGGING"
    : (D.phase[idx] === "coast" ? "⏩ COAST / THAWING" : "● NOMINAL FLOW");
  sctx.fillStyle = (valveFrozen || nozFrozen) ? "#f87171" : (D.phase[idx] === "coast" ? "#38bdf8" : "#4ade80");
  sctx.font = "700 12px monospace";
  sctx.fillText(statusText, W - 210, 24);

  // 1. Propellant Tank
  const tx = W * 0.10, tw = W * 0.24, th = 116;
  const tankCol = tempColorCSS(T);
  sctx.fillStyle = tankCol;
  sctx.globalAlpha = 0.25;
  sctx.beginPath();
  sctx.roundRect(tx, cy - th/2, tw, th, 44);
  sctx.fill();
  sctx.globalAlpha = 1.0;
  sctx.strokeStyle = tankCol;
  sctx.lineWidth = 3;
  sctx.stroke();

  sctx.fillStyle = "#f8fafc";
  sctx.font = "700 13px system-ui";
  sctx.textAlign = "center";
  sctx.fillText("Propellant Tank", tx + tw/2, cy - 8);
  sctx.font = "12px monospace";
  sctx.fillStyle = "#cbd5e1";
  sctx.fillText(`${{T.toFixed(1)}} K · ${{P.toFixed(1)}} MPa`, tx + tw/2, cy + 12);

  // Feed Pipe
  const pStart = tx + tw, pEnd = W * 0.64;
  sctx.strokeStyle = tankCol;
  sctx.lineWidth = 10;
  sctx.beginPath();
  sctx.moveTo(pStart, cy);
  sctx.lineTo(pEnd, cy);
  sctx.stroke();

  // 2. Regulator / Solenoid Valve
  const vx = W * 0.41;
  sctx.fillStyle = valveFrozen ? "#38bdf8" : (D.use_regulator ? "#0284c7" : "#334155");
  sctx.strokeStyle = valveFrozen ? "#e0f2fe" : "#94a3b8";
  sctx.lineWidth = valveFrozen ? 4 : 2;
  sctx.beginPath();
  sctx.roundRect(vx - 30, cy - 28, 60, 56, 8);
  sctx.fill();
  sctx.stroke();
  sctx.fillStyle = "#f8fafc";
  sctx.font = "700 11px system-ui";
  sctx.fillText(D.use_regulator ? "Regulator" : "Valve", vx, cy + 4);
  if (valveFrozen) {{
    sctx.fillStyle = "#fca5a5";
    sctx.font = "700 10.5px monospace";
    sctx.fillText("❄ FROZEN", vx, cy - 36);
  }}

  // 3. Resistojet Heater Coils
  const hx = W * 0.54;
  const hOn = D.use_heater && F > 0.02;
  sctx.strokeStyle = hOn ? "#f97316" : "#475569";
  sctx.lineWidth = 4;
  for (let k = -2; k <= 2; k++) {{
    sctx.beginPath();
    sctx.arc(hx + k * 10, cy, 18, 0, Math.PI * 2);
    sctx.stroke();
  }}
  sctx.fillStyle = hOn ? "#fdba74" : "#94a3b8";
  sctx.font = "700 11px system-ui";
  sctx.fillText(hOn ? `Heater (${{D.Q_heater.toFixed(0)}} W)` : "Heater (OFF)", hx, cy + 38);

  // 4. Converging-Diverging Nozzle
  const nx = pEnd;
  const nozCol = tempColorCSS(Tth);
  sctx.fillStyle = nozCol;
  sctx.globalAlpha = 0.25;
  sctx.beginPath();
  sctx.moveTo(nx, cy - 22);
  sctx.lineTo(nx + 32, cy - 10);
  sctx.lineTo(nx + 95, cy - 42);
  sctx.lineTo(nx + 95, cy + 42);
  sctx.lineTo(nx + 32, cy + 10);
  sctx.lineTo(nx, cy + 22);
  sctx.closePath();
  sctx.fill();
  sctx.globalAlpha = 1.0;
  sctx.strokeStyle = nozCol;
  sctx.lineWidth = 2.5;
  sctx.stroke();

  if (openP < 99.0) {{
    const iceFrac = (100 - openP) / 100;
    sctx.fillStyle = "rgba(224, 242, 254, 0.85)";
    sctx.beginPath();
    sctx.ellipse(nx + 32, cy, 8 + 10 * iceFrac, 12 + 12 * iceFrac, 0, 0, Math.PI * 2);
    sctx.fill();
    sctx.fillStyle = "#fca5a5";
    sctx.font = "700 10.5px monospace";
    sctx.fillText(`❄ ${{openP.toFixed(0)}}% OPEN`, nx + 32, cy - 36);
  }}
  sctx.fillStyle = "#cbd5e1";
  sctx.font = "700 11px system-ui";
  sctx.fillText("Bell Nozzle", nx + 48, cy + 56);

  // 5. Exhaust Plume
  if (F > 0.02) {{
    const frac = Math.min(1.0, F / D.F_max);
    const plen = 35 + frac * (W * 0.18);
    const grad = sctx.createLinearGradient(nx + 95, cy, nx + 95 + plen, cy);
    grad.addColorStop(0, D.use_heater ? "rgba(251, 146, 60, 0.85)" : "rgba(56, 189, 248, 0.85)");
    grad.addColorStop(1, "rgba(56, 189, 248, 0.0)");
    sctx.fillStyle = grad;
    sctx.beginPath();
    sctx.moveTo(nx + 95, cy - 38);
    sctx.lineTo(nx + 95 + plen, cy - 10 * frac);
    sctx.lineTo(nx + 95 + plen, cy + 10 * frac);
    sctx.lineTo(nx + 95, cy + 38);
    sctx.closePath();
    sctx.fill();
  }}
  sctx.textAlign = "left";
}}

function drawLinePlot(canvasId, seriesList, idx) {{
  const c = document.getElementById(canvasId);
  const ctx = c.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const W = c.clientWidth, H = c.clientHeight;
  if (c.width !== W * dpr || c.height !== H * dpr) {{
    c.width = W * dpr; c.height = H * dpr;
  }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  const padL = 36, padR = 10, padT = 8, padB = 18;
  const pw = W - padL - padR, ph = H - padT - padB;
  const n = D.t.length;
  const tMax = Math.max(D.t[n - 1], 1e-3);

  ctx.strokeStyle = "#1e293b";
  ctx.lineWidth = 1;
  for (let g = 0; g <= 3; g++) {{
    const y = padT + (ph * g) / 3;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
  }}

  // Phase shading & vertical markers (Mission Mode only)
  const iCoastStart = D.phase.indexOf("coast");
  const iBurn2Start = D.phase.indexOf("burn2");
  if (iCoastStart > 0) {{
    const xB1 = padL + (D.t[iCoastStart] / tMax) * pw;
    const xC  = (iBurn2Start > 0) ? (padL + (D.t[iBurn2Start] / tMax) * pw) : (W - padR);

    ctx.fillStyle = "rgba(239, 68, 68, 0.08)";
    ctx.fillRect(padL, padT, xB1 - padL, ph);
    ctx.fillStyle = "rgba(56, 189, 248, 0.07)";
    ctx.fillRect(xB1, padT, xC - xB1, ph);
    if (iBurn2Start > 0) {{
      ctx.fillStyle = "rgba(239, 68, 68, 0.08)";
      ctx.fillRect(xC, padT, (W - padR) - xC, ph);
    }}

    ctx.save();
    ctx.strokeStyle = "rgba(148, 163, 184, 0.45)";
    ctx.setLineDash([3, 3]);
    ctx.lineWidth = 1;
    [xB1, xC].forEach(xv => {{
      if (xv > padL && xv < W - padR) {{
        ctx.beginPath(); ctx.moveTo(xv, padT); ctx.lineTo(xv, padT + ph); ctx.stroke();
      }}
    }});
    ctx.restore();

    ctx.fillStyle = "#94a3b8";
    ctx.font = "600 9px monospace";
    ctx.textAlign = "center";
    if (xB1 - padL > 16) ctx.fillText("B1", (padL + xB1) / 2, padT + 9);
    if (xC - xB1 > 28)   ctx.fillText("COAST", (xB1 + xC) / 2, padT + 9);
    if (iBurn2Start > 0 && (W - padR) - xC > 16) ctx.fillText("B2", (xC + W - padR) / 2, padT + 9);
  }}

  seriesList.forEach((s, si) => {{
    const vals = s.data;
    let ymin = s.ymin !== undefined ? s.ymin : Math.min(...vals);
    let ymax = s.ymax !== undefined ? s.ymax : Math.max(...vals);
    if (Math.abs(ymax - ymin) < 1e-6) {{ ymin -= 1; ymax += 1; }}
    const pad = (ymax - ymin) * 0.08;
    if (s.ymin === undefined) ymin -= pad;
    if (s.ymax === undefined) ymax += pad;

    const toX = k => padL + (D.t[k] / tMax) * pw;
    const toY = v => padT + ph - ((v - ymin) / (ymax - ymin)) * ph;

    if (si === 0) {{
      ctx.fillStyle = "#64748b";
      ctx.font = "10px monospace";
      ctx.textAlign = "right";
      ctx.fillText(ymax.toFixed(s.dec ?? 1), padL - 4, padT + 8);
      ctx.fillText(((ymax + ymin)/2).toFixed(s.dec ?? 1), padL - 4, padT + ph/2 + 3);
      ctx.fillText(ymin.toFixed(s.dec ?? 1), padL - 4, padT + ph);
      ctx.textAlign = "left";
      ctx.fillText("0s", padL, H - 4);
      ctx.textAlign = "right";
      ctx.fillText(`${{tMax.toFixed(0)}}s`, W - padR, H - 4);
    }}

    if (s.thresh !== undefined && s.thresh >= ymin && s.thresh <= ymax) {{
      const ty = toY(s.thresh);
      ctx.save();
      ctx.strokeStyle = "#ef4444";
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(padL, ty); ctx.lineTo(W - padR, ty); ctx.stroke();
      if (s.threshLabel) {{
        ctx.fillStyle = "#f87171";
        ctx.font = "600 9px monospace";
        ctx.textAlign = "right";
        ctx.fillText(s.threshLabel, W - padR - 2, ty - 3);
      }}
      ctx.restore();
    }}

    ctx.save();
    ctx.strokeStyle = s.color;
    ctx.globalAlpha = 0.22;
    ctx.lineWidth = 1.4;
    if (s.dash) ctx.setLineDash(s.dash);
    ctx.beginPath();
    for (let k = 0; k < n; k++) {{
      const x = toX(k), y = toY(vals[k]);
      if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.restore();

    ctx.save();
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 2.2;
    if (s.dash) ctx.setLineDash(s.dash);
    ctx.beginPath();
    for (let k = 0; k <= idx; k++) {{
      const x = toX(k), y = toY(vals[k]);
      if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.restore();

    const cx = toX(idx), cy = toY(vals[idx]);
    ctx.fillStyle = s.color;
    ctx.beginPath(); ctx.arc(cx, cy, 3.6, 0, Math.PI * 2); ctx.fill();
  }});
}}

function renderAll(idx) {{
  drawSchematic(idx);
  const coastTag = (D.phase[idx] === "coast") ? " ⏩ COAST" : "";
  document.getElementById("tlabel").textContent = `t = ${{D.t[idx].toFixed(1)}} s${{coastTag}}`;
  document.getElementById("v_P").textContent = `${{D.P[idx].toFixed(2)}} MPa`;
  document.getElementById("v_T").textContent = `${{D.T[idx].toFixed(1)}} K`;
  document.getElementById("v_F").textContent = `${{D.F[idx].toFixed(2)}} N`;
  document.getElementById("v_dv").textContent = `${{D.dv[idx].toFixed(2)}} m/s`;
  document.getElementById("v_eta").textContent = `${{D.eta_pct[idx].toFixed(1)}}%`;
  document.getElementById("v_thr").textContent = `${{D.T_throat[idx].toFixed(0)}} K · ${{D.open_pct[idx].toFixed(0)}}%`;

  drawLinePlot("c_P", [{{ data: D.P, color: "#38bdf8", ymin: 0, dec: 1 }}], idx);
  drawLinePlot("c_T", [{{ data: D.T, color: "#f59e0b", thresh: D.T_valve_freeze, threshLabel: `Freeze (${{D.T_valve_freeze.toFixed(0)}} K)`, dec: 0 }}], idx);
  drawLinePlot("c_F", [
    {{ data: D.F_nom, color: "#64748b", ymin: 0, dash: [3,3], dec: 1 }},
    {{ data: D.F, color: "#fb923c", ymin: 0, dec: 1 }},
  ], idx);
  drawLinePlot("c_dv", [{{ data: D.dv, color: "#22c55e", ymin: 0, dec: 1 }}], idx);
  drawLinePlot("c_eta", [{{ data: D.eta_pct, color: "#a855f7", ymin: 45, ymax: 100, dec: 0 }}], idx);
  drawLinePlot("c_thr", [
    {{ data: D.T_throat, color: "#38bdf8", thresh: D.T_freeze, threshLabel: `Frost (${{D.T_freeze.toFixed(0)}} K)`, dec: 0 }},
    {{ data: D.open_pct, color: "#4ade80", ymin: 0, ymax: 105, dash: [4,2], dec: 0 }},
  ], idx);
}}

const scrubber = document.getElementById("scrubber");
const playBtn = document.getElementById("playBtn");
const speedSel = document.getElementById("speedSel");
scrubber.max = D.t.length - 1;

let frame = 0, playing = false, speed = 1.0;
let simTime = D.t[0], lastTs = null;

speedSel.onchange = () => {{ speed = parseFloat(speedSel.value); }};
playBtn.onclick = () => {{
  if (!playing && frame >= D.t.length - 1) {{
    frame = 0;
    simTime = D.t[0];
    scrubber.value = 0;
    renderAll(0);
  }}
  playing = !playing;
  lastTs = null;
  playBtn.textContent = playing ? "⏸ Pause" : "▶ Play";
}};
scrubber.oninput = () => {{
  frame = parseInt(scrubber.value, 10);
  simTime = D.t[frame];
  lastTs = null;
  renderAll(frame);
}};

renderAll(0);
function loop(ts) {{
  requestAnimationFrame(loop);
  if (playing) {{
    if (lastTs === null) lastTs = ts;
    const dtSec = Math.min((ts - lastTs) / 1000.0, 0.25);
    lastTs = ts;

    const isCoast = D.phase[frame] === "coast" || (frame < D.t.length - 1 && D.phase[frame + 1] === "coast");
    const effSpeed = isCoast ? speed * D.coast_mult : speed;
    simTime += dtSec * effSpeed;

    const tEnd = D.t[D.t.length - 1];
    if (simTime >= tEnd) {{
      simTime = tEnd;
      frame = D.t.length - 1;
      scrubber.value = frame;
      renderAll(frame);
      playing = false;
      playBtn.textContent = "▶ Play";
    }} else {{
      let nextFrame = frame;
      while (nextFrame < D.t.length - 1 && D.t[nextFrame + 1] <= simTime) {{
        nextFrame++;
        if (isCoast && D.phase[nextFrame] === "burn2") {{
          simTime = D.t[nextFrame];
          break;
        }}
      }}
      if (nextFrame !== frame) {{
        frame = nextFrame;
        scrubber.value = frame;
        renderAll(frame);
      }}
    }}
  }}
}}
requestAnimationFrame(loop);
window.addEventListener("resize", () => renderAll(frame));
</script>
</body>
</html>
"""