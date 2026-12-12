import json
import numpy as np


def render_cubesat_3d(
    res: dict,
    gas_gamma: float = 1.4,
    use_regulator: bool = False,
    use_heater: bool = False,
    Q_heater: float = 0.0,
    T_freeze: float = 215.0,
    T_valve_freeze: float = 230.0,
    use_regulator_b2: bool | None = None,
    Q_heater_b2: float | None = None,
) -> str:
    """Return self-contained Three.js 3D thermal CubeSat with gas-phase tank visualization,
    detailed solenoid/regulator valve, helical resistojet heater with power leads & blackbody glow,
    ribbed bell nozzle, volumetric Mach-diamond plume, and 6 live plots."""
    t = np.asarray(res["t"], dtype=float)
    T_tank = np.asarray(res["T"], dtype=float)
    P_MPa = np.asarray(res["P"], dtype=float) / 1e6
    F_nom = np.asarray(res["F"], dtype=float)
    F = np.asarray(res.get("F_plugged", res["F"]), dtype=float)
    dv = np.asarray(res["dv"], dtype=float)

    if "m" in res:
        m_arr = np.asarray(res["m"], dtype=float)
        m_init = float(res.get("m_init", max(m_arr[0], 1e-6)))
        m_frac = np.clip(m_arr / max(m_init, 1e-6), 0.0, 1.0)
    else:
        m_frac = np.clip(P_MPa / max(float(P_MPa[0]), 1e-6), 0.0, 1.0)

    if "T_throat" in res:
        T_throat = np.asarray(res["T_throat"], dtype=float)
    else:
        T_throat = T_tank * (2.0 / (gas_gamma + 1.0)) + (35.0 if use_heater and Q_heater > 0 else 0.0)

    if "ice_buildup" in res:
        ice = np.asarray(res["ice_buildup"], dtype=float)
    else:
        ice = np.clip((T_freeze - T_throat) / 45.0, 0.0, 0.95)

    open_pct = 100.0 * np.asarray(res.get("throat_open_frac", 1.0 - ice), dtype=float)
    eta_pct = 100.0 * np.asarray(res.get("eta_eff", np.full_like(t, 0.92)), dtype=float)
    valve_ice = np.clip((T_valve_freeze - T_tank) / 25.0, 0.0, 1.0)

    phase = np.asarray(res.get("phase", np.full(len(t), "burn")), dtype=str).copy()
    coast_indices = np.where(phase == "coast")[0]
    if len(coast_indices) > 0 and int(coast_indices[-1]) < len(phase) - 1:
        phase[int(coast_indices[-1]) + 1 :] = "burn2"

    coast_mask = (phase == "coast")
    if np.any(coast_mask):
        t_coast_dur = float(t[coast_mask][-1] - t[coast_mask][0])
        coast_mult = max(1.0, t_coast_dur / 35.0)
    else:
        coast_mult = 1.0

    n = len(t)
    if np.any(phase == "burn2"):
        def _pick(mask, k):
            ii = np.where(mask)[0]
            return ii[np.linspace(0, len(ii) - 1, min(len(ii), k), dtype=int)] if len(ii) else np.array([], dtype=int)
        idx = np.concatenate([
            _pick(phase == "burn1", 45),
            _pick(phase == "coast", 50),
            _pick(phase == "burn2", 45),
        ])
    else:
        idx = np.linspace(0, n - 1, min(n, 140), dtype=int)
    payload = {
        "t": np.round(t[idx], 2).tolist(),
        "T_tank": np.round(T_tank[idx], 2).tolist(),
        "T_throat": np.round(T_throat[idx], 2).tolist(),
        "P_MPa": np.round(P_MPa[idx], 3).tolist(),
        "m_frac": np.round(m_frac[idx], 3).tolist(),
        "F": np.round(F[idx], 3).tolist(),
        "F_nom": np.round(F_nom[idx], 3).tolist(),
        "F_max": float(max(F_nom.max(), 1e-3)),
        "dv": np.round(dv[idx], 2).tolist(),
        "ice": np.round(ice[idx], 3).tolist(),
        "valve_ice": np.round(valve_ice[idx], 3).tolist(),
        "open_pct": np.round(open_pct[idx], 1).tolist(),
        "eta_pct": np.round(eta_pct[idx], 2).tolist(),
        "phase": phase[idx].tolist(),
        "coast_mult": round(coast_mult, 2),
        "use_regulator": bool(use_regulator),
        "use_heater": bool(use_heater and Q_heater > 0),
        "Q_heater": float(Q_heater if use_heater else 0.0),
        "use_regulator_b2": bool(use_regulator if use_regulator_b2 is None else use_regulator_b2),
        "use_heater_b2": bool((use_heater and Q_heater > 0) if Q_heater_b2 is None else (Q_heater_b2 > 0)),
        "Q_heater_b2": float((Q_heater if use_heater else 0.0) if Q_heater_b2 is None else Q_heater_b2),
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
  #outer {{ width: 100%; padding: 6px; }}
  #wrap {{
    position: relative; width: 100%; height: 465px;
    border: 1px solid #1e293b; border-radius: 10px; overflow: hidden;
  }}
  #leader-svg {{ position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none; z-index: 6; }}
  #labels-layer {{ position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none; z-index: 7; }}
  .callout {{
    position: absolute; transform: translate(-50%, -50%);
    background: rgba(15, 23, 42, 0.88); border: 1px solid #475569; border-radius: 6px;
    padding: 4px 8px; font-size: 11px; line-height: 1.3; white-space: nowrap;
    box-shadow: 0 2px 8px rgba(0,0,0,0.45);
  }}
  .callout .title {{ font-weight: 700; color: #f8fafc; }}
  .callout .sub {{ font-family: monospace; font-size: 10.5px; color: #94a3b8; }}
  .callout.alert {{ border-color: #ef4444; background: rgba(69, 10, 10, 0.88); }}
  .callout.alert .sub {{ color: #fca5a5; font-weight: 700; }}
  #hud {{
    position: absolute; top: 12px; left: 12px; z-index: 10;
    background: rgba(15, 23, 42, 0.86); border: 1px solid #334155; border-radius: 8px;
    padding: 10px 12px; font-size: 12px; line-height: 1.5; font-family: monospace; min-width: 245px;
  }}
  #badge {{ display: inline-block; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; margin-top: 4px; }}
  .ok {{ background: rgba(34,197,94,0.2); color: #4ade80; border: 1px solid #22c55e; }}
  .coast {{ background: rgba(56,189,248,0.2); color: #38bdf8; border: 1px solid #38bdf8; }}
  .freeze {{ background: rgba(239,68,68,0.25); color: #f87171; border: 1px solid #ef4444; }}
  #colorbar {{
    position: absolute; top: 12px; right: 12px; z-index: 10;
    background: rgba(15, 23, 42, 0.86); border: 1px solid #334155; border-radius: 8px;
    padding: 8px 10px; font-size: 11px; text-align: center;
  }}
  .grad {{
    width: 14px; height: 100px; margin: 6px auto; border-radius: 4px;
    background: linear-gradient(to top, #2563eb 0%, #38bdf8 30%, #22c55e 55%, #f59e0b 80%, #ef4444 100%);
  }}
  #controls {{
    display: flex; align-items: center; gap: 10px; margin: 10px 0;
    background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 8px 12px;
  }}
  button {{
    background: #2563eb; color: #fff; border: none; border-radius: 6px;
    padding: 5px 11px; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
  }}
  button:hover {{ background: #1d4ed8; }}
  button.secondary {{ background: #334155; }}
  button.secondary:hover {{ background: #475569; }}
  select {{
    background: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px;
    padding: 4px 8px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  input[type=range] {{ flex: 1; accent-color: #38bdf8; cursor: pointer; }}
  #hint {{ font-size: 11px; color: #94a3b8; white-space: nowrap; }}
  #plots {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }}
  .plot-card {{ background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 8px; }}
  .plot-hdr {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 4px; }}
  .plot-title {{ font-size: 11.5px; font-weight: 700; color: #cbd5e1; }}
  .plot-val {{ font-family: monospace; font-size: 11.5px; font-weight: 700; color: #38bdf8; }}
  .math {{ font-family: "Times New Roman", Cambria, Georgia, serif; font-size: 13px; font-weight: 600; }}
  .plot-canvas {{ width: 100%; height: 150px; display: block; }}
</style>
</head>
<body>
<div id="outer">
  <div id="wrap">
    <svg id="leader-svg"></svg>
    <div id="labels-layer"></div>
    <div id="hud">
      <div style="font-weight:700; color:#38bdf8; margin-bottom:2px;">3D THERMAL TELEMETRY</div>
      <div id="h_time">t        = 0.0 s</div>
      <div id="h_ttank">T_tank   = 295.0 K (100%)</div>
      <div id="h_tthr">T_throat = 245.0 K</div>
      <div id="h_open">Throat   = 100.0% open</div>
      <div id="h_f">Thrust   = 0.00 N</div>
      <div id="badge" class="ok">NOMINAL FLOW</div>
    </div>
    <div id="colorbar">
      <div>420 K</div>
      <div class="grad"></div>
      <div>180 K</div>
    </div>
  </div>

  <div id="controls">
    <button id="playBtn">▶ Play</button>
    <select id="speedSel" title="Playback Speed">
      <option value="0.5">0.5×</option>
      <option value="1">1× (Real Time)</option>
      <option value="2">2×</option>
      <option value="5" selected>5×</option>
      <option value="10">10×</option>
      <option value="25">25×</option>
    </select>
    <button id="labelBtn" class="secondary">🏷️ Labels: ON</button>
    <input id="scrubber" type="range" min="0" max="1" value="0" step="1" />
    <span id="hint">Drag 3D to rotate · Scroll to zoom</span>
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

<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const DATA = {data_json};
const wrap = document.getElementById("wrap");
const svg = document.getElementById("leader-svg");
const labelsLayer = document.getElementById("labels-layer");

function tempToColor(T) {{
  const stops = [
    [180, 0x25, 0x63, 0xeb],
    [235, 0x38, 0xbd, 0xf8],
    [290, 0x22, 0xc5, 0x5e],
    [355, 0xf5, 0x9e, 0x0b],
    [420, 0xef, 0x44, 0x44],
  ];
  const Tc = Math.max(stops[0][0], Math.min(stops[stops.length - 1][0], T));
  for (let i = 0; i < stops.length - 1; i++) {{
    const a = stops[i], b = stops[i + 1];
    if (Tc >= a[0] && Tc <= b[0]) {{
      const u = (Tc - a[0]) / (b[0] - a[0]);
      return new THREE.Color(
        (a[1] + (b[1] - a[1]) * u) / 255,
        (a[2] + (b[2] - a[2]) * u) / 255,
        (a[3] + (b[3] - a[3]) * u) / 255
      );
    }}
  }}
  return new THREE.Color(0x22c55e);
}}

// --- Scene, Camera, Renderer ---
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b1120);

const camera = new THREE.PerspectiveCamera(42, wrap.clientWidth / wrap.clientHeight, 0.1, 100);
const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(wrap.clientWidth, wrap.clientHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
wrap.insertBefore(renderer.domElement, svg);

scene.add(new THREE.AmbientLight(0xffffff, 0.58));
const keyLight = new THREE.DirectionalLight(0xffffff, 1.05);
keyLight.position.set(6, 7, 8);
scene.add(keyLight);
const rimLight = new THREE.DirectionalLight(0x60a5fa, 0.55);
rimLight.position.set(-6, -4, -6);
scene.add(rimLight);
const heaterGlowLight = new THREE.PointLight(0xff6b00, 0.0, 2.4);
heaterGlowLight.position.set(1.49, 0, 0);
scene.add(heaterGlowLight);
const nozzleGlowLight = new THREE.PointLight(0x38bdf8, 0.0, 3.2);
nozzleGlowLight.position.set(2.85, 0, 0);
scene.add(nozzleGlowLight);

const sat = new THREE.Group();
scene.add(sat);

// 1. 3U CubeSat Chassis & Solar Arrays
const chassisGeo = new THREE.BoxGeometry(4.2, 1.55, 1.55);
sat.add(new THREE.LineSegments(new THREE.EdgesGeometry(chassisGeo), new THREE.LineBasicMaterial({{ color: 0x94a3b8 }})));
sat.add(new THREE.Mesh(
  chassisGeo,
  new THREE.MeshPhongMaterial({{ color: 0x334155, transparent: true, opacity: 0.10, depthWrite: false }})
));

const panelMat = new THREE.MeshPhongMaterial({{ color: 0x1e3a8a, specular: 0x60a5fa, shininess: 65 }});
const panelGeo = new THREE.BoxGeometry(3.6, 0.05, 1.45);
const pTop = new THREE.Mesh(panelGeo, panelMat); pTop.position.set(-0.2, 0.84, 0); sat.add(pTop);
const pBot = new THREE.Mesh(panelGeo, panelMat); pBot.position.set(-0.2, -0.84, 0); sat.add(pBot);

// 2. Pressurized Gas Tank (COPV Shell + Volumetric Gas Cloud + Animated Gas Molecules)
const tankGroup = new THREE.Group();
tankGroup.position.x = -0.65;
sat.add(tankGroup);

const tankShellMat = new THREE.MeshPhysicalMaterial({{
  color: 0x94a3b8, transparent: true, opacity: 0.20,
  metalness: 0.35, roughness: 0.12, depthWrite: false
}});
const shellCyl = new THREE.Mesh(new THREE.CylinderGeometry(0.56, 0.56, 1.50, 32), tankShellMat);
shellCyl.rotation.z = Math.PI / 2; tankGroup.add(shellCyl);
const shellCapGeo = new THREE.SphereGeometry(0.56, 32, 16);
const sCapL = new THREE.Mesh(shellCapGeo, tankShellMat); sCapL.position.x = -0.75; tankGroup.add(sCapL);
const sCapR = new THREE.Mesh(shellCapGeo, tankShellMat); sCapR.position.x = 0.75; tankGroup.add(sCapR);

const metalDark = new THREE.MeshStandardMaterial({{ color: 0x64748b, metalness: 0.78, roughness: 0.25 }});
const bossL = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 0.12, 20), metalDark);
bossL.rotation.z = Math.PI / 2; bossL.position.x = -1.32; tankGroup.add(bossL);
const bossR = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.12, 0.16, 20), metalDark);
bossR.rotation.z = Math.PI / 2; bossR.position.x = 1.32; tankGroup.add(bossR);
[-0.48, 0.48].forEach(sx => {{
  const strap = new THREE.Mesh(new THREE.TorusGeometry(0.565, 0.022, 10, 36), metalDark);
  strap.rotation.y = Math.PI / 2; strap.position.x = sx; tankGroup.add(strap);
}});

const tankGasMat = new THREE.MeshBasicMaterial({{
  color: 0x22c55e, transparent: true, opacity: 0.26, depthWrite: false
}});
const gasCyl = new THREE.Mesh(new THREE.CylinderGeometry(0.51, 0.51, 1.46, 28), tankGasMat);
gasCyl.rotation.z = Math.PI / 2; tankGroup.add(gasCyl);
const gasCapGeo = new THREE.SphereGeometry(0.51, 24, 14);
const gCapL = new THREE.Mesh(gasCapGeo, tankGasMat); gCapL.position.x = -0.73; tankGroup.add(gCapL);
const gCapR = new THREE.Mesh(gasCapGeo, tankGasMat); gCapR.position.x = 0.73; tankGroup.add(gCapR);

const N_GAS = 110;
const gasPositions = new Float32Array(N_GAS * 3);
const gasVelocities = [];
for (let k = 0; k < N_GAS; k++) {{
  const x = (Math.random() - 0.5) * 2.15;
  const maxR = (Math.abs(x) <= 0.72) ? 0.46 : Math.sqrt(Math.max(0.01, 0.46 * 0.46 - (Math.abs(x) - 0.72) ** 2));
  const r = maxR * Math.sqrt(Math.random());
  const a = Math.random() * Math.PI * 2;
  gasPositions[k * 3]     = x;
  gasPositions[k * 3 + 1] = r * Math.cos(a);
  gasPositions[k * 3 + 2] = r * Math.sin(a);
  gasVelocities.push({{
    vx: (Math.random() - 0.5) * 1.4,
    vy: (Math.random() - 0.5) * 1.4,
    vz: (Math.random() - 0.5) * 1.4,
    rank: k / N_GAS,
  }});
}}
const gasGeo = new THREE.BufferGeometry();
gasGeo.setAttribute("position", new THREE.BufferAttribute(gasPositions, 3));
const gasPtsMat = new THREE.PointsMaterial({{
  color: 0x86efac, size: 0.068, transparent: true, opacity: 0.90,
  blending: THREE.AdditiveBlending, depthWrite: false
}});
const tankGasPoints = new THREE.Points(gasGeo, gasPtsMat);
tankGroup.add(tankGasPoints);

// 3. Semi-Transparent Feed Line + Animated Flow Particles
const pipeMat = new THREE.MeshStandardMaterial({{
  color: 0x94a3b8, transparent: true, opacity: 0.34, metalness: 0.65, roughness: 0.22, depthWrite: false
}});
const pipe = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 1.32, 16), pipeMat);
pipe.rotation.z = Math.PI / 2; pipe.position.x = 1.18; sat.add(pipe);

const PIPE_X0 = 0.58, PIPE_X1 = 1.98;
const N_FLOW = 20;
const flowParticles = [];
const flowGeo = new THREE.SphereGeometry(0.036, 8, 8);
for (let k = 0; k < N_FLOW; k++) {{
  const fm = new THREE.MeshBasicMaterial({{ color: 0x38bdf8, transparent: true, opacity: 0.88 }});
  const fp = new THREE.Mesh(flowGeo, fm);
  fp.position.set(PIPE_X0 + (k / N_FLOW) * (PIPE_X1 - PIPE_X0), 0, 0);
  sat.add(fp);
  flowParticles.push(fp);
}}

// 4. Realistic Solenoid / Pressure Regulator Valve Assembly
const valveGroup = new THREE.Group();
valveGroup.position.x = 0.96;
sat.add(valveGroup);

const valveBodyMat = new THREE.MeshStandardMaterial({{
  color: DATA.use_regulator ? 0x0284c7 : 0x475569, metalness: 0.72, roughness: 0.28
}});
const brassMat = new THREE.MeshStandardMaterial({{ color: 0xd97706, metalness: 0.82, roughness: 0.25 }});
const steelMat = new THREE.MeshStandardMaterial({{ color: 0xcbd5e1, metalness: 0.88, roughness: 0.18 }});
const ceramicMat = new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, metalness: 0.08, roughness: 0.55 }});

const vBody = new THREE.Mesh(new THREE.CylinderGeometry(0.20, 0.20, 0.30, 8), valveBodyMat);
vBody.rotation.z = Math.PI / 2; valveGroup.add(vBody);

[-0.20, 0.20].forEach(fx => {{
  const hexNut = new THREE.Mesh(new THREE.CylinderGeometry(0.115, 0.115, 0.10, 6), brassMat);
  hexNut.rotation.z = Math.PI / 2; hexNut.position.x = fx; valveGroup.add(hexNut);
}});

const bonnet = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.16, 0.14, 20), steelMat);
bonnet.position.y = 0.21; valveGroup.add(bonnet);
const solenoidCoil = new THREE.Mesh(
  new THREE.CylinderGeometry(0.145, 0.145, 0.22, 24),
  new THREE.MeshStandardMaterial({{ color: 0x1e293b, metalness: 0.45, roughness: 0.40 }})
);
solenoidCoil.position.y = 0.38; valveGroup.add(solenoidCoil);
const topCap = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.13, 0.06, 20), brassMat);
topCap.position.y = 0.51; valveGroup.add(topCap);

const valveLedMat = new THREE.MeshBasicMaterial({{ color: 0x22c55e }});
const valveLed = new THREE.Mesh(new THREE.TorusGeometry(0.148, 0.015, 8, 24), valveLedMat);
valveLed.rotation.x = Math.PI / 2; valveLed.position.y = 0.45; valveGroup.add(valveLed);

const gaugeBody = new THREE.Mesh(new THREE.CylinderGeometry(0.095, 0.095, 0.06, 20), steelMat);
gaugeBody.rotation.x = Math.PI / 2; gaugeBody.position.set(0, 0.02, 0.20); valveGroup.add(gaugeBody);
const gaugeFace = new THREE.Mesh(new THREE.CircleGeometry(0.078, 20), new THREE.MeshBasicMaterial({{ color: 0xf8fafc }}));
gaugeFace.position.set(0, 0.02, 0.232); valveGroup.add(gaugeFace);
const gaugeNeedle = new THREE.Mesh(new THREE.BoxGeometry(0.012, 0.062, 0.005), new THREE.MeshBasicMaterial({{ color: 0xef4444 }}));
gaugeNeedle.position.set(0, 0.02, 0.236); valveGroup.add(gaugeNeedle);

const valveIceMat = new THREE.MeshStandardMaterial({{
  color: 0xe0f2fe, emissive: 0x38bdf8, emissiveIntensity: 0.45, transparent: true, opacity: 0.0, roughness: 0.15
}});
const valveIceGroup = new THREE.Group();
const vIce1 = new THREE.Mesh(new THREE.IcosahedronGeometry(0.27, 1), valveIceMat);
const vIce2 = new THREE.Mesh(new THREE.IcosahedronGeometry(0.18, 0), valveIceMat);
vIce2.position.set(0, 0.24, 0);
valveIceGroup.add(vIce1); valveIceGroup.add(vIce2);
valveGroup.add(valveIceGroup);

// 5. Realistic Helical Resistojet Heater Chamber + Quartz Shroud + Power Leads + Thermal Aura
const heaterGroup = new THREE.Group();
heaterGroup.position.x = 1.49;
sat.add(heaterGroup);

// Alumina ceramic heat-exchanger core
const coreSleeveMat = new THREE.MeshStandardMaterial({{
  color: 0xd6d3d1, metalness: 0.12, roughness: 0.60, emissive: 0x000000, emissiveIntensity: 0.0
}});
const coreSleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.115, 0.115, 0.44, 24), coreSleeveMat);
coreSleeve.rotation.z = Math.PI / 2; heaterGroup.add(coreSleeve);

// Continuous 3D Helical Nichrome/Tungsten Resistance Heating Coil
const helixPts = [];
const turns = 6.5, segs = 130, coilLen = 0.38, coilRad = 0.145;
for (let s = 0; s <= segs; s++) {{
  const u = s / segs;
  const x = -coilLen / 2 + u * coilLen;
  const ang = u * turns * Math.PI * 2;
  helixPts.push(new THREE.Vector3(x, coilRad * Math.cos(ang), coilRad * Math.sin(ang)));
}}
const helixCurve = new THREE.CatmullRomCurve3(helixPts);
const heaterCoilMat = new THREE.MeshStandardMaterial({{
  color: 0x64748b, emissive: 0x000000, emissiveIntensity: 0.0, metalness: 0.72, roughness: 0.22
}});
const helixMesh = new THREE.Mesh(new THREE.TubeGeometry(helixCurve, 140, 0.017, 10, false), heaterCoilMat);
heaterGroup.add(helixMesh);

// Translucent Quartz / Multi-Layer Thermal Shield Shroud + Metallic End Retainer Collars
const shroudMat = new THREE.MeshPhysicalMaterial({{
  color: 0xcbd5e1, transparent: true, opacity: 0.22, metalness: 0.25, roughness: 0.10, depthWrite: false
}});
const shroud = new THREE.Mesh(new THREE.CylinderGeometry(0.195, 0.195, 0.42, 28, 1, true), shroudMat);
shroud.rotation.z = Math.PI / 2; heaterGroup.add(shroud);

[-0.21, 0.21].forEach(cx => {{
  const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.21, 0.21, 0.045, 24), steelMat);
  collar.rotation.z = Math.PI / 2; collar.position.x = cx; heaterGroup.add(collar);
}});

// Volumetric Radiant Heat Aura (visible when heater is ON)
const heaterAuraMat = new THREE.MeshBasicMaterial({{
  color: 0xf97316, transparent: true, opacity: 0.0, blending: THREE.AdditiveBlending, depthWrite: false
}});
const heaterAura = new THREE.Mesh(new THREE.CylinderGeometry(0.185, 0.185, 0.40, 24), heaterAuraMat);
heaterAura.rotation.z = Math.PI / 2; heaterGroup.add(heaterAura);

// Twin Ceramic Feedthrough Insulators + Power Bus Leads (from bottom solar/power bus)
const leadColors = [0xef4444, 0x334155];
[-0.14, 0.14].forEach((lx, idxLead) => {{
  const standOff = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.034, 0.09, 12), ceramicMat);
  standOff.position.set(lx, -0.22, 0); heaterGroup.add(standOff);
  const terminal = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.04, 10), brassMat);
  terminal.position.set(lx, -0.27, 0); heaterGroup.add(terminal);

  const wireCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(lx, -0.28, 0),
    new THREE.Vector3(lx, -0.52, idxLead === 0 ? 0.08 : -0.08),
    new THREE.Vector3(lx - 0.18, -0.78, idxLead === 0 ? 0.12 : -0.12),
  ]);
  const wireMesh = new THREE.Mesh(
    new THREE.TubeGeometry(wireCurve, 16, 0.012, 8, false),
    new THREE.MeshStandardMaterial({{ color: leadColors[idxLead], roughness: 0.5 }})
  );
  heaterGroup.add(wireMesh);
}});

// 6. Realistic Thick-Walled Contoured Bell Nozzle + Flange + Cooling Ribs + Frost Collar
const nozzleGroup = new THREE.Group();
nozzleGroup.position.x = 1.72;
sat.add(nozzleGroup);

const flange = new THREE.Mesh(new THREE.CylinderGeometry(0.30, 0.30, 0.06, 24), steelMat);
flange.rotation.z = Math.PI / 2; flange.position.x = 0.03; nozzleGroup.add(flange);
for (let b = 0; b < 6; b++) {{
  const ang = (b / 6) * Math.PI * 2;
  const bolt = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 0.09, 6), metalDark);
  bolt.rotation.z = Math.PI / 2;
  bolt.position.set(0.03, 0.24 * Math.cos(ang), 0.24 * Math.sin(ang));
  nozzleGroup.add(bolt);
}}

const nozzlePts = [
  new THREE.Vector2(0.18, 0.04),
  new THREE.Vector2(0.24, 0.04),
  new THREE.Vector2(0.22, 0.14),
  new THREE.Vector2(0.135, 0.30),
  new THREE.Vector2(0.19, 0.46),
  new THREE.Vector2(0.30, 0.70),
  new THREE.Vector2(0.38, 0.90),
  new THREE.Vector2(0.41, 1.00),
  new THREE.Vector2(0.38, 1.00),
  new THREE.Vector2(0.35, 0.90),
  new THREE.Vector2(0.27, 0.70),
  new THREE.Vector2(0.155, 0.46),
  new THREE.Vector2(0.088, 0.30),
  new THREE.Vector2(0.16, 0.14),
  new THREE.Vector2(0.18, 0.04),
];
const nozzleMat = new THREE.MeshStandardMaterial({{
  color: 0x94a3b8, metalness: 0.82, roughness: 0.22, emissive: 0x000000, emissiveIntensity: 0.0
}});
const nozzleMesh = new THREE.Mesh(new THREE.LatheGeometry(nozzlePts, 44), nozzleMat);
nozzleMesh.rotation.z = -Math.PI / 2;
nozzleGroup.add(nozzleMesh);

[[0.52, 0.225], [0.74, 0.32], [0.94, 0.395]].forEach(([rx, rr]) => {{
  const rib = new THREE.Mesh(new THREE.TorusGeometry(rr, 0.014, 10, 36), steelMat);
  rib.rotation.y = Math.PI / 2; rib.position.x = rx; nozzleGroup.add(rib);
}});

const exitGlowMat = new THREE.MeshBasicMaterial({{
  color: 0x7dd3fc, transparent: true, opacity: 0.0, blending: THREE.AdditiveBlending, side: THREE.DoubleSide
}});
const exitGlowDisc = new THREE.Mesh(new THREE.CircleGeometry(0.37, 32), exitGlowMat);
exitGlowDisc.rotation.y = Math.PI / 2; exitGlowDisc.position.x = 0.98; nozzleGroup.add(exitGlowDisc);

const iceMat = new THREE.MeshStandardMaterial({{
  color: 0xe0f2fe, emissive: 0x38bdf8, emissiveIntensity: 0.40, transparent: true, opacity: 0.0, roughness: 0.15
}});
const iceRing = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.055, 12, 24), iceMat);
iceRing.rotation.y = Math.PI / 2; iceRing.position.x = 0.31; nozzleGroup.add(iceRing);

// 7. Realistic Volumetric Exhaust Plume + Parabolic Expansion + Mach Diamonds + Exhaust Stream
const plumeGroup = new THREE.Group();
plumeGroup.position.x = 2.72;
sat.add(plumeGroup);

const plumePts = [
  new THREE.Vector2(0.36, 0.00),
  new THREE.Vector2(0.46, 0.45),
  new THREE.Vector2(0.56, 1.05),
  new THREE.Vector2(0.64, 1.75),
  new THREE.Vector2(0.68, 2.35),
];
const outerMat = new THREE.MeshBasicMaterial({{
  color: 0x38bdf8, transparent: true, opacity: 0.20,
  blending: THREE.AdditiveBlending, side: THREE.DoubleSide, depthWrite: false
}});
const outerPlume = new THREE.Mesh(new THREE.LatheGeometry(plumePts, 32), outerMat);
outerPlume.rotation.z = -Math.PI / 2;
plumeGroup.add(outerPlume);

const midGeo = new THREE.ConeGeometry(0.38, 2.0, 28, 1, true);
midGeo.translate(0, -1.0, 0);
const midMat = new THREE.MeshBasicMaterial({{
  color: 0x7dd3fc, transparent: true, opacity: 0.34,
  blending: THREE.AdditiveBlending, side: THREE.DoubleSide, depthWrite: false
}});
const midPlume = new THREE.Mesh(midGeo, midMat);
midPlume.rotation.z = Math.PI / 2;
plumeGroup.add(midPlume);

const coreGeo = new THREE.ConeGeometry(0.20, 1.35, 24, 1, true);
coreGeo.translate(0, -0.675, 0);
const coreMat = new THREE.MeshBasicMaterial({{
  color: 0xf0f9ff, transparent: true, opacity: 0.72,
  blending: THREE.AdditiveBlending, side: THREE.DoubleSide, depthWrite: false
}});
const corePlume = new THREE.Mesh(coreGeo, coreMat);
corePlume.rotation.z = Math.PI / 2;
plumeGroup.add(corePlume);

const machDiamonds = [];
const diamondGeo = new THREE.OctahedronGeometry(0.115, 0);
for (let d = 0; d < 4; d++) {{
  const dm = new THREE.MeshBasicMaterial({{
    color: 0xffffff, transparent: true, opacity: 0.75 - d * 0.16,
    blending: THREE.AdditiveBlending, depthWrite: false
  }});
  const mesh = new THREE.Mesh(diamondGeo, dm);
  mesh.position.x = 0.24 + d * 0.36;
  plumeGroup.add(mesh);
  machDiamonds.push(mesh);
}}

const N_EXH = 38;
const exhParticles = [];
const exhGeo = new THREE.SphereGeometry(0.024, 6, 6);
for (let e = 0; e < N_EXH; e++) {{
  const em = new THREE.MeshBasicMaterial({{
    color: 0x7dd3fc, transparent: true, opacity: 0.65,
    blending: THREE.AdditiveBlending, depthWrite: false
  }});
  const ep = new THREE.Mesh(exhGeo, em);
  ep.userData = {{ u: Math.random(), ang: Math.random() * Math.PI * 2, rad: 0.04 + Math.random() * 0.34 }};
  plumeGroup.add(ep);
  exhParticles.push(ep);
}}

// --- Connected 3D Callout Labels ---
const CALLOUTS = [
  {{ id: "tank",   title: "Pressurized Gas Tank", anchor: new THREE.Vector3(-0.65,  0.56, 0.0), dx:  10, dy: -66 }},
  {{ id: "valve",  title: "Regulator / Valve",    anchor: new THREE.Vector3( 0.96,  0.46, 0.0), dx:  20, dy: -74 }},
  {{ id: "heater", title: "Resistojet Heater",    anchor: new THREE.Vector3( 1.49, -0.22, 0.0), dx:  15, dy:  74 }},
  {{ id: "nozzle", title: "Bell Nozzle",          anchor: new THREE.Vector3( 2.15,  0.26, 0.0), dx:  62, dy: -62 }},
  {{ id: "solar",  title: "Solar Array",          anchor: new THREE.Vector3(-1.30, -0.84, 0.5), dx: -75, dy:  48 }},
];
let showLabels = true;
const svgNS = "http://www.w3.org/2000/svg";
CALLOUTS.forEach(c => {{
  const box = document.createElement("div");
  box.className = "callout";
  box.innerHTML = `<div class="title">${{c.title}}</div><div class="sub" id="sub_${{c.id}}">—</div>`;
  labelsLayer.appendChild(box); c.box = box;

  const line = document.createElementNS(svgNS, "line");
  line.setAttribute("stroke", "#64748b"); line.setAttribute("stroke-width", "1.4"); line.setAttribute("stroke-dasharray", "3,2");
  svg.appendChild(line); c.line = line;

  const dot = document.createElementNS(svgNS, "circle");
  dot.setAttribute("r", "3.2"); dot.setAttribute("fill", "#38bdf8"); dot.setAttribute("stroke", "#0f172a"); dot.setAttribute("stroke-width", "1");
  svg.appendChild(dot); c.dot = dot;
}});

const hudEl = document.getElementById("hud");
function updateCallouts() {{
  const w = wrap.clientWidth, h = wrap.clientHeight;
  svg.style.display = showLabels ? "block" : "none";
  labelsLayer.style.display = showLabels ? "block" : "none";
  if (!showLabels) return;
  const hudRight = hudEl ? (hudEl.offsetLeft + hudEl.offsetWidth + 10) : 265;
  const hudBottom = hudEl ? (hudEl.offsetTop + hudEl.offsetHeight + 10) : 145;
  CALLOUTS.forEach(c => {{
    const p = c.anchor.clone().project(camera);
    if (p.z > 1) {{ c.box.style.display = c.line.style.display = c.dot.style.display = "none"; return; }}
    c.box.style.display = c.line.style.display = c.dot.style.display = "block";
    const ax = (p.x * 0.5 + 0.5) * w, ay = (-p.y * 0.5 + 0.5) * h;
    const halfW = Math.max(72, c.box.offsetWidth / 2);
    const halfH = Math.max(20, c.box.offsetHeight / 2);
    let bx = Math.max(halfW + 8, Math.min(w - halfW - 8, ax + c.dx));
    let by = Math.max(halfH + 8, Math.min(h - halfH - 8, ay + c.dy));
    // Keep floating labels clear of the top-left 3D Thermal Telemetry HUD
    if (bx - halfW < hudRight && by - halfH < hudBottom) {{
      if (hudRight + halfW < w - 80) {{
        bx = hudRight + halfW;
      }} else {{
        by = Math.min(h - halfH - 8, hudBottom + halfH);
      }}
    }}
    c.box.style.left = bx + "px"; c.box.style.top = by + "px";
    c.line.setAttribute("x1", ax); c.line.setAttribute("y1", ay);
    c.line.setAttribute("x2", bx); c.line.setAttribute("y2", by);
    c.dot.setAttribute("cx", ax); c.dot.setAttribute("cy", ay);
  }});
}}

// --- Orbit Camera ---
let yaw = 0.52, pitch = 0.30, dist = 8.1, dragging = false, px = 0, py = 0;
function updateCamera() {{
  camera.position.set(dist * Math.cos(pitch) * Math.sin(yaw), dist * Math.sin(pitch), dist * Math.cos(pitch) * Math.cos(yaw));
  camera.lookAt(0.15, 0.05, 0);
}}
updateCamera();
renderer.domElement.addEventListener("pointerdown", e => {{ dragging = true; px = e.clientX; py = e.clientY; }});
window.addEventListener("pointerup", () => {{ dragging = false; }});
window.addEventListener("pointermove", e => {{
  if (!dragging) return;
  yaw -= (e.clientX - px) * 0.008;
  pitch = Math.max(-1.3, Math.min(1.3, pitch + (e.clientY - py) * 0.008));
  px = e.clientX; py = e.clientY; updateCamera();
}});
renderer.domElement.addEventListener("wheel", e => {{
  e.preventDefault(); dist = Math.max(3.6, Math.min(13.0, dist + e.deltaY * 0.005)); updateCamera();
}}, {{ passive: false }});

// --- Synchronized Live Mini-Plot Engine ---
function drawLinePlot(canvasId, seriesList, idx) {{
  const c = document.getElementById(canvasId);
  const ctx = c.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const W = c.clientWidth, H = c.clientHeight;
  if (c.width !== W * dpr || c.height !== H * dpr) {{ c.width = W * dpr; c.height = H * dpr; }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  const padL = 36, padR = 10, padT = 8, padB = 18;
  const pw = W - padL - padR, ph = H - padT - padB;
  const n = DATA.t.length, tMax = Math.max(DATA.t[n - 1], 1e-3);

  ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 1;
  for (let g = 0; g <= 3; g++) {{
    const y = padT + (ph * g) / 3;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
  }}

  const iCoastStart = DATA.phase.indexOf("coast");
  const iBurn2Start = DATA.phase.indexOf("burn2");
  if (iCoastStart > 0) {{
    const xB1 = padL + (DATA.t[iCoastStart] / tMax) * pw;
    const xC  = (iBurn2Start > 0) ? (padL + (DATA.t[iBurn2Start] / tMax) * pw) : (W - padR);
    ctx.fillStyle = "rgba(239, 68, 68, 0.08)"; ctx.fillRect(padL, padT, xB1 - padL, ph);
    ctx.fillStyle = "rgba(56, 189, 248, 0.07)"; ctx.fillRect(xB1, padT, xC - xB1, ph);
    if (iBurn2Start > 0) {{
      ctx.fillStyle = "rgba(239, 68, 68, 0.08)"; ctx.fillRect(xC, padT, (W - padR) - xC, ph);
    }}
    ctx.save(); ctx.strokeStyle = "rgba(148, 163, 184, 0.45)"; ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
    [xB1, xC].forEach(xv => {{
      if (xv > padL && xv < W - padR) {{ ctx.beginPath(); ctx.moveTo(xv, padT); ctx.lineTo(xv, padT + ph); ctx.stroke(); }}
    }});
    ctx.restore();
    ctx.fillStyle = "#94a3b8"; ctx.font = "600 9px monospace"; ctx.textAlign = "center";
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

    const toX = k => padL + (DATA.t[k] / tMax) * pw;
    const toY = v => padT + ph - ((v - ymin) / (ymax - ymin)) * ph;

    if (si === 0) {{
      ctx.fillStyle = "#64748b"; ctx.font = "10px monospace"; ctx.textAlign = "right";
      ctx.fillText(ymax.toFixed(s.dec ?? 1), padL - 4, padT + 8);
      ctx.fillText(((ymax + ymin)/2).toFixed(s.dec ?? 1), padL - 4, padT + ph/2 + 3);
      ctx.fillText(ymin.toFixed(s.dec ?? 1), padL - 4, padT + ph);
      ctx.textAlign = "left"; ctx.fillText("0s", padL, H - 4);
      ctx.textAlign = "right"; ctx.fillText(`${{tMax.toFixed(0)}}s`, W - padR, H - 4);
    }}

    if (s.thresh !== undefined && s.thresh >= ymin && s.thresh <= ymax) {{
      const ty = toY(s.thresh);
      ctx.save(); ctx.strokeStyle = "#ef4444"; ctx.setLineDash([4, 3]); ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(padL, ty); ctx.lineTo(W - padR, ty); ctx.stroke();
      if (s.threshLabel) {{
        ctx.fillStyle = "#f87171"; ctx.font = "600 9px monospace"; ctx.textAlign = "right";
        ctx.fillText(s.threshLabel, W - padR - 2, ty - 3);
      }}
      ctx.restore();
    }}

    ctx.save(); ctx.strokeStyle = s.color; ctx.globalAlpha = 0.22; ctx.lineWidth = 1.4;
    if (s.dash) ctx.setLineDash(s.dash);
    ctx.beginPath();
    for (let k = 0; k < n; k++) {{ const x = toX(k), y = toY(vals[k]); if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); }}
    ctx.stroke(); ctx.restore();

    ctx.save(); ctx.strokeStyle = s.color; ctx.lineWidth = 2.2;
    if (s.dash) ctx.setLineDash(s.dash);
    ctx.beginPath();
    for (let k = 0; k <= idx; k++) {{ const x = toX(k), y = toY(vals[k]); if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); }}
    ctx.stroke(); ctx.restore();

    ctx.fillStyle = s.color;
    ctx.beginPath(); ctx.arc(toX(idx), toY(vals[idx]), 3.6, 0, Math.PI * 2); ctx.fill();
  }});
}}

// --- Playback & State Binding (Default 5x) ---
const scrubber = document.getElementById("scrubber");
const playBtn = document.getElementById("playBtn");
const speedSel = document.getElementById("speedSel");
const labelBtn = document.getElementById("labelBtn");
scrubber.max = DATA.t.length - 1;
let frame = 0, playing = false, speed = 5.0;
let simTime = DATA.t[0], lastTs = null;

speedSel.onchange = () => {{ speed = parseFloat(speedSel.value); }};
playBtn.onclick = () => {{
  if (!playing && frame >= DATA.t.length - 1) {{
    frame = 0; simTime = DATA.t[0]; scrubber.value = 0; applyFrame(0);
  }}
  playing = !playing; lastTs = null;
  playBtn.textContent = playing ? "⏸ Pause" : "▶ Play";
}};
labelBtn.onclick = () => {{ showLabels = !showLabels; labelBtn.textContent = showLabels ? "🏷️ Labels: ON" : "🏷️ Labels: OFF"; }};
scrubber.oninput = () => {{
  frame = parseInt(scrubber.value, 10); simTime = DATA.t[frame]; lastTs = null; applyFrame(frame);
}};

let curThrustFrac = 0.0;
let curMassFrac = 1.0;
let curTempK = 295.0;
let curHeaterPowerFrac = 0.0;
let curTankColor = new THREE.Color(0x22c55e);
const HOT_GAS_COLOR = new THREE.Color(0xfdba74);

function applyFrame(i) {{
  const Tt = DATA.T_tank[i], Tth = DATA.T_throat[i], Fk = DATA.F[i];
  const mFrac = DATA.m_frac[i];
  const pFrac = Math.min(1.0, DATA.P_MPa[i] / Math.max(DATA.P_MPa[0], 1e-3));
  const iceVal = DATA.ice[i], vIce = DATA.valve_ice[i], openPct = DATA.open_pct[i];
  const valveFrozen = Tt < DATA.T_valve_freeze;
  const nozzleFrozen = Tth < DATA.T_freeze || iceVal > 0.05;
  const isCoast = DATA.phase[i] === "coast";
  const isB2 = DATA.phase[i] === "burn2";
  const useReg = isB2 ? DATA.use_regulator_b2 : DATA.use_regulator;
  const useHtr = isB2 ? DATA.use_heater_b2 : DATA.use_heater;
  const qHtr   = isB2 ? DATA.Q_heater_b2 : DATA.Q_heater;

  curMassFrac = mFrac;
  curTempK = Tt;
  curTankColor = tempToColor(Tt);

  // 1. Pressurized Gas Tank Cloud + Molecules
  tankGasMat.color.copy(curTankColor);
  tankGasMat.opacity = 0.04 + 0.30 * mFrac;
  gasPtsMat.color.copy(curTankColor).lerp(new THREE.Color(0xffffff), 0.35);
  gasPtsMat.opacity = 0.25 + 0.70 * mFrac;
  pipeMat.color.copy(curTankColor);

  // 2. Realistic Solenoid / Regulator Valve + Gauge Needle + Frost
  gaugeNeedle.rotation.z = 1.8 - 3.6 * pFrac;
  if (valveFrozen) {{
    valveBodyMat.color.setHex(0x38bdf8);
    valveLedMat.color.setHex(0xef4444);
    valveIceMat.opacity = Math.min(0.88, 0.25 + vIce * 0.70);
    const vs = 0.90 + vIce * 0.25; valveIceGroup.scale.set(vs, vs, vs);
  }} else {{
    valveBodyMat.color.setHex(useReg ? 0x0284c7 : 0x475569);
    valveLedMat.color.setHex(isCoast ? 0x38bdf8 : (Fk > 0.02 ? 0x22c55e : 0x94a3b8));
    valveIceMat.opacity = 0.0;
  }}

  // 3. Helical Resistojet Heater Blackbody Glow + Thermal Aura + Point Light
  if (useHtr && Fk > 0.02) {{
    curHeaterPowerFrac = Math.min(1.0, Math.max(0.15, qHtr / 80.0));
    const bbColor = new THREE.Color(0xdc2626).lerp(new THREE.Color(0xfbbf24), curHeaterPowerFrac);
    heaterCoilMat.color.copy(bbColor);
    heaterCoilMat.emissive.copy(bbColor);
    heaterCoilMat.emissiveIntensity = 0.75 + 1.85 * curHeaterPowerFrac;
    coreSleeveMat.emissive.setHex(0x9a3412);
    coreSleeveMat.emissiveIntensity = 0.25 + 0.55 * curHeaterPowerFrac;
    heaterAuraMat.color.copy(bbColor);
    heaterAuraMat.opacity = 0.10 + 0.24 * curHeaterPowerFrac;
    heaterGlowLight.color.copy(bbColor);
    heaterGlowLight.intensity = 0.7 + 1.8 * curHeaterPowerFrac;
  }} else {{
    curHeaterPowerFrac = 0.0;
    heaterCoilMat.color.setHex(0x64748b);
    heaterCoilMat.emissive.setHex(0x000000);
    heaterCoilMat.emissiveIntensity = 0.0;
    coreSleeveMat.emissive.setHex(0x000000);
    coreSleeveMat.emissiveIntensity = 0.0;
    heaterAuraMat.opacity = 0.0;
    heaterGlowLight.intensity = 0.0;
  }}

  // 4. Contoured Bell Nozzle Thermal Tint & Ice Collar
  nozzleMat.color.copy(tempToColor(Tth)).lerp(new THREE.Color(0x94a3b8), 0.42);
  if (useHtr && Fk > 0.02) {{
    nozzleMat.emissive.setHex(0x9a3412); nozzleMat.emissiveIntensity = 0.18 + 0.25 * curHeaterPowerFrac;
  }} else {{
    nozzleMat.emissive.setHex(0x000000); nozzleMat.emissiveIntensity = 0.0;
  }}
  if (iceVal > 0.01) {{
    iceMat.opacity = Math.min(0.92, 0.2 + iceVal * 0.85);
    const s = 0.65 + iceVal * 1.15; iceRing.scale.set(s, s, s);
  }} else {{ iceMat.opacity = 0.0; }}

  // 5. Realistic Multi-Layered Plume + Exit Glow
  curThrustFrac = (Fk > 0.02) ? Math.min(1.0, Fk / DATA.F_max) : 0.0;
  if (curThrustFrac > 0.0) {{
    plumeGroup.visible = true;
    const lenScale = 0.42 + 1.18 * curThrustFrac;
    const radScale = 0.58 + 0.52 * curThrustFrac;
    plumeGroup.scale.set(lenScale, radScale, radScale);
    outerMat.color.setHex(useHtr ? 0xf97316 : 0x0284c7);
    midMat.color.setHex(useHtr ? 0xfb923c : 0x38bdf8);
    coreMat.color.setHex(useHtr ? 0xfef08a : 0xf0f9ff);
    outerMat.opacity = 0.12 + 0.22 * curThrustFrac;
    midMat.opacity = 0.22 + 0.30 * curThrustFrac;
    coreMat.opacity = 0.42 + 0.42 * curThrustFrac;
    exitGlowMat.color.setHex(useHtr ? 0xfdba74 : 0x7dd3fc);
    exitGlowMat.opacity = 0.35 + 0.50 * curThrustFrac;
    nozzleGlowLight.color.setHex(useHtr ? 0xf97316 : 0x38bdf8);
    nozzleGlowLight.intensity = 0.8 + 1.6 * curThrustFrac;
  }} else {{
    plumeGroup.visible = false;
    exitGlowMat.opacity = 0.0;
    nozzleGlowLight.intensity = 0.0;
  }}

  // 6. Callouts & HUD
  document.getElementById("sub_tank").textContent = `${{Tt.toFixed(1)}} K · ${{(mFrac*100).toFixed(0)}}% gas`;
  document.getElementById("sub_valve").textContent = valveFrozen ? `❄ FROZEN (${{Tt.toFixed(0)}} K)` : (useReg ? "Regulated" : "Unregulated");
  document.getElementById("sub_heater").textContent = useHtr ? `${{qHtr.toFixed(0)}} W ON` : "OFF";
  document.getElementById("sub_nozzle").textContent = `T*=${{Tth.toFixed(0)}} K · ${{openPct.toFixed(0)}}% open`;
  document.getElementById("sub_solar").textContent = "Power Bus";
  CALLOUTS[1].box.className = valveFrozen ? "callout alert" : "callout";
  CALLOUTS[3].box.className = nozzleFrozen ? "callout alert" : "callout";

  const phaseTag = isCoast ? " (⏩ COAST)" : (DATA.phase[i] === "burn2" ? " (BURN 2)" : "");
  document.getElementById("h_time").textContent = `t        = ${{DATA.t[i].toFixed(1)}} s${{phaseTag}}`;
  document.getElementById("h_ttank").textContent = `T_tank   = ${{Tt.toFixed(1)}} K (${{(mFrac*100).toFixed(0)}}%)`;
  document.getElementById("h_tthr").textContent = `T_throat = ${{Tth.toFixed(1)}} K`;
  document.getElementById("h_open").textContent = `Throat   = ${{openPct.toFixed(1)}}% open`;
  document.getElementById("h_f").textContent = `Thrust   = ${{Fk.toFixed(2)}} N`;

  const badge = document.getElementById("badge");
  if (valveFrozen && nozzleFrozen) {{ badge.className = "freeze"; badge.textContent = "❄ VALVE + NOZZLE FREEZE"; }}
  else if (valveFrozen) {{ badge.className = "freeze"; badge.textContent = "❄ VALVE FREEZE (< 230 K)"; }}
  else if (nozzleFrozen) {{ badge.className = "freeze"; badge.textContent = iceVal > 0.25 ? "❄ NOZZLE PLUGGING" : "❄ NOZZLE FREEZE RISK"; }}
  else if (isCoast) {{ badge.className = "coast"; badge.textContent = "⏩ COAST / THAWING"; }}
  else {{ badge.className = "ok"; badge.textContent = "NOMINAL FLOW"; }}

  document.getElementById("v_P").textContent = `${{DATA.P_MPa[i].toFixed(2)}} MPa`;
  document.getElementById("v_T").textContent = `${{Tt.toFixed(1)}} K`;
  document.getElementById("v_F").textContent = `${{Fk.toFixed(2)}} N`;
  document.getElementById("v_dv").textContent = `${{DATA.dv[i].toFixed(2)}} m/s`;
  document.getElementById("v_eta").textContent = `${{DATA.eta_pct[i].toFixed(1)}}%`;
  document.getElementById("v_thr").textContent = `${{Tth.toFixed(0)}} K · ${{openPct.toFixed(0)}}%`;

  drawLinePlot("c_P", [{{ data: DATA.P_MPa, color: "#38bdf8", ymin: 0, dec: 1 }}], i);
  drawLinePlot("c_T", [{{ data: DATA.T_tank, color: "#f59e0b", thresh: DATA.T_valve_freeze, threshLabel: `Freeze (${{DATA.T_valve_freeze.toFixed(0)}} K)`, dec: 0 }}], i);
  drawLinePlot("c_F", [
    {{ data: DATA.F_nom, color: "#64748b", ymin: 0, dash: [3,3], dec: 1 }},
    {{ data: DATA.F, color: "#fb923c", ymin: 0, dec: 1 }},
  ], i);
  drawLinePlot("c_dv", [{{ data: DATA.dv, color: "#22c55e", ymin: 0, dec: 1 }}], i);
  drawLinePlot("c_eta", [{{ data: DATA.eta_pct, color: "#a855f7", ymin: 45, ymax: 100, dec: 0 }}], i);
  drawLinePlot("c_thr", [
    {{ data: DATA.T_throat, color: "#38bdf8", thresh: DATA.T_freeze, threshLabel: `Frost (${{DATA.T_freeze.toFixed(0)}} K)`, dec: 0 }},
    {{ data: DATA.open_pct, color: "#4ade80", ymin: 0, ymax: 105, dash: [4,2], dec: 0 }},
  ], i);
}}

applyFrame(0);
function animate(ts) {{
  requestAnimationFrame(animate);
  const dtVis = (lastTs === null) ? 0.016 : Math.min((ts - lastTs) / 1000.0, 0.25);

  // 1. Animate 3D Gas Molecules inside Transient Tank
  const posAttr = gasGeo.attributes.position;
  const thermalScale = Math.sqrt(Math.max(curTempK, 120.0) / 295.0);
  const flowActive = curThrustFrac > 0.0;
  for (let k = 0; k < N_GAS; k++) {{
    const gv = gasVelocities[k];
    if (gv.rank > curMassFrac) {{
      posAttr.setXYZ(k, 999, 999, 999);
      continue;
    }}
    let x = posAttr.getX(k), y = posAttr.getY(k), z = posAttr.getZ(k);
    if (x > 100) {{ x = (Math.random() - 0.5) * 1.4; y = (Math.random() - 0.5) * 0.4; z = (Math.random() - 0.5) * 0.4; }}

    const driftX = flowActive ? (0.45 * curThrustFrac) : 0.0;
    x += (gv.vx * thermalScale + driftX) * dtVis;
    y += (gv.vy * thermalScale) * dtVis;
    z += (gv.vz * thermalScale) * dtVis;

    if (x > 1.16) {{
      if (flowActive) {{ x = -1.10; }} else {{ x = 1.16; gv.vx = -Math.abs(gv.vx); }}
    }} else if (x < -1.16) {{
      x = -1.16; gv.vx = Math.abs(gv.vx);
    }}
    const ax = Math.abs(x);
    const maxR = (ax <= 0.72) ? 0.47 : Math.sqrt(Math.max(0.01, 0.47 * 0.47 - (ax - 0.72) ** 2));
    const r = Math.hypot(y, z);
    if (r > maxR) {{
      const scale = maxR / r;
      y *= scale; z *= scale;
      gv.vy = -gv.vy; gv.vz = -gv.vz;
    }}
    posAttr.setXYZ(k, x, y, z);
  }}
  posAttr.needsUpdate = true;

  // 2. Animate Pipe Flow Particles (smooth thermal ramp & expansion through heater)
  flowParticles.forEach(fp => {{
    fp.visible = flowActive;
    if (flowActive) {{
      const heatBoost = (curHeaterPowerFrac > 0 && fp.position.x > 1.30) ? (1.0 + 0.45 * curHeaterPowerFrac) : 1.0;
      if (playing) {{
        fp.position.x += dtVis * (1.3 + 2.9 * curThrustFrac) * heatBoost;
        if (fp.position.x > PIPE_X1) fp.position.x = PIPE_X0;
      }}
      if (curHeaterPowerFrac > 0 && fp.position.x > 1.28) {{
        const uHeat = Math.min(1.0, (fp.position.x - 1.28) / 0.40);
        fp.material.color.copy(curTankColor).lerp(HOT_GAS_COLOR, uHeat);
        const s = 1.0 + 0.35 * uHeat * curHeaterPowerFrac;
        fp.scale.set(s * 1.25, s, s);
      }} else {{
        fp.material.color.copy(curTankColor);
        fp.scale.set(1.0, 1.0, 1.0);
      }}
    }}
  }});

  // 3. Subtle Heater Radiant Pulse
  if (curHeaterPowerFrac > 0) {{
    const pulse = 1.0 + 0.12 * Math.sin(ts * 0.008);
    heaterAuraMat.opacity = (0.10 + 0.22 * curHeaterPowerFrac) * pulse;
    heaterGlowLight.intensity = (0.7 + 1.8 * curHeaterPowerFrac) * (0.94 + 0.06 * Math.sin(ts * 0.011));
  }}

  // 4. Animate Volumetric Plume Shimmer, Mach Diamonds & Exhaust Stream
  if (flowActive) {{
    const flick = 1.0 + 0.045 * Math.sin(ts * 0.038);
    corePlume.scale.set(flick, flick, flick);
    midPlume.scale.set(1.0 + 0.025 * Math.cos(ts * 0.031), 1.0, 1.0);
    machDiamonds.forEach((md, k) => {{
      const s = 1.0 + 0.09 * Math.sin(ts * 0.045 + k * 1.6);
      md.scale.set((1.85 - k * 0.24) * s, (0.62 - k * 0.11) * s, (0.62 - k * 0.11) * s);
    }});
    exhParticles.forEach(ep => {{
      if (playing) {{
        ep.userData.u += dtVis * (2.0 + 2.8 * curThrustFrac);
        if (ep.userData.u > 1.0) ep.userData.u -= 1.0;
      }}
      const u = ep.userData.u;
      const spread = 0.25 + 1.15 * u;
      ep.position.set(
        u * 2.35,
        Math.cos(ep.userData.ang) * ep.userData.rad * spread,
        Math.sin(ep.userData.ang) * ep.userData.rad * spread
      );
      ep.material.color.setHex(curHeaterPowerFrac > 0 ? 0xfdba74 : 0x7dd3fc);
      ep.material.opacity = (1.0 - u) * 0.78;
    }});
  }}

  if (playing) {{
    if (lastTs === null) lastTs = ts;
    const dtSec = Math.min((ts - lastTs) / 1000.0, 0.25);
    lastTs = ts;

    const curPhase = DATA.phase[frame];
    const isCoast = curPhase === "coast" || (frame < DATA.t.length - 1 && DATA.phase[frame + 1] === "coast");
    let effSpeed = speed;
    if (isCoast) {{
      effSpeed = speed * DATA.coast_mult;
    }} else if (curPhase === "burn2") {{
      effSpeed = speed * 0.35;
    }}
    simTime += dtSec * effSpeed;

    const tEnd = DATA.t[DATA.t.length - 1];
    if (simTime >= tEnd) {{
      simTime = tEnd; frame = DATA.t.length - 1; scrubber.value = frame; applyFrame(frame);
      playing = false; playBtn.textContent = "▶ Play";
    }} else {{
      let nextFrame = frame;
      while (nextFrame < DATA.t.length - 1 && DATA.t[nextFrame + 1] <= simTime) {{
        nextFrame++;
        if (isCoast && DATA.phase[nextFrame] === "burn2") {{
          simTime = DATA.t[nextFrame]; break;
        }}
      }}
      if (nextFrame !== frame) {{
        frame = nextFrame; scrubber.value = frame; applyFrame(frame);
      }}
    }}
  }} else {{
    lastTs = ts;
  }}

  renderer.render(scene, camera);
  updateCallouts();
}}
requestAnimationFrame(animate);

window.addEventListener("resize", () => {{
  camera.aspect = wrap.clientWidth / wrap.clientHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(wrap.clientWidth, wrap.clientHeight);
  applyFrame(frame);
}});
</script>
</body>
</html>
"""