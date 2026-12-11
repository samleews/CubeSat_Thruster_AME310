import json
import numpy as np


def render_hohmann_3d(
    targets: dict,
    res: dict,
    alt1_km: float = 400.0,
    alt2_km: float = 550.0,
    min_temp_K: float = 230.0,
    show_eclipse: bool = False,
    Q_heater_b1: float = 0.0,
    Q_heater_b2: float | None = None,
) -> str:
    """Return a self-contained Three.js 3D Earth & Hohmann Orbital Transfer animation
    matching the visual quality and dark-mode HUD of the 3D Thermal CubeSat."""
    t = np.asarray(res["t"], dtype=float)
    T_tank = np.asarray(res["T"], dtype=float)
    P_MPa = np.asarray(res["P"], dtype=float) / 1e6
    F = np.asarray(res.get("F_plugged", res["F"]), dtype=float)
    dv = np.asarray(res["dv"], dtype=float)
    phase = np.asarray(res.get("phase", np.full(len(t), "burn1")), dtype=str).copy()
    coast_indices = np.where(phase == "coast")[0]
    if len(coast_indices) > 0 and int(coast_indices[-1]) < len(phase) - 1:
        phase[int(coast_indices[-1]) + 1 :] = "burn2"

    # Sample smoothly across Burn 1, Coast, and Burn 2 so every phase is clearly animated
    idx_b1 = np.where(phase == "burn1")[0]
    idx_c = np.where(phase == "coast")[0]
    idx_b2 = np.where(phase == "burn2")[0]

    def _sample(arr, count):
        if len(arr) == 0:
            return np.array([], dtype=int)
        return arr[np.linspace(0, len(arr) - 1, min(len(arr), count), dtype=int)]

    s_b1 = _sample(idx_b1, 36)
    s_c = _sample(idx_c, 68)
    s_b2 = _sample(idx_b2, 36)

    if len(s_b1) + len(s_c) + len(s_b2) > 0:
        idx = np.concatenate([s_b1, s_c, s_b2])
    else:
        idx = np.linspace(0, len(t) - 1, min(len(t), 120), dtype=int)

    # Compute normalized orbital angle theta (rad) for each sampled frame:
    # Burn 1: slight arc around perigee (-0.18 -> 0.0 rad)
    # Coast:  half-orbit transfer ellipse (0.0 -> pi rad)
    # Burn 2: circularization arc around apogee (pi -> pi + 0.28 rad)
    thetas = []
    alts = []
    phases_s = phase[idx].tolist()
    n_b1 = max(len(s_b1), 1)
    n_c = max(len(s_c), 1)
    n_b2 = max(len(s_b2), 1)

    c_b1 = c_c = c_b2 = 0
    for ph in phases_s:
        if ph == "burn1":
            u = c_b1 / max(n_b1 - 1, 1)
            th = -0.22 + 0.22 * u
            alt = alt1_km
            c_b1 += 1
        elif ph == "coast":
            u = c_c / max(n_c - 1, 1)
            th = np.pi * u
            # Smooth elliptical altitude interpolation r(theta)
            alt = alt1_km + (alt2_km - alt1_km) * 0.5 * (1.0 - np.cos(th))
            c_c += 1
        else:
            u = c_b2 / max(n_b2 - 1, 1)
            th = np.pi + 0.30 * u
            alt = alt2_km
            c_b2 += 1
        thetas.append(round(float(th), 4))
        alts.append(round(float(alt), 1))

    payload = {
        "t": np.round(t[idx], 1).tolist(),
        "T_tank": np.round(T_tank[idx], 1).tolist(),
        "P_MPa": np.round(P_MPa[idx], 2).tolist(),
        "F": np.round(F[idx], 2).tolist(),
        "F_max": float(max(F.max(), 1e-3)),
        "dv": np.round(dv[idx], 2).tolist(),
        "phase": phases_s,
        "theta": thetas,
        "alt_km": alts,
        "alt1_km": float(alt1_km),
        "alt2_km": float(alt2_km),
        "dv_total": float(targets.get("dv_total_m_s", dv[-1])),
        "min_temp_K": float(min_temp_K),
        "show_eclipse": bool(show_eclipse),
        "Q_heater_b1": float(Q_heater_b1),
        "Q_heater_b2": float(Q_heater_b1 if Q_heater_b2 is None else Q_heater_b2),
        "i_b1": 0,
        "i_coast": int(len(s_b1)) if len(s_c) > 0 else 0,
        "i_b2": int(len(s_b1) + len(s_c)) if len(s_b2) > 0 else max(len(idx) - 1, 0),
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
  #outer {{ width: 100%; padding: 4px; }}
  #wrap {{
    position: relative; width: 100%; height: 560px;
    border: 1px solid #1e293b; border-radius: 10px; overflow: hidden;
    background: #020617;
  }}
  #hud {{
    position: absolute; top: 12px; left: 12px; z-index: 10;
    background: rgba(15, 23, 42, 0.88); border: 1px solid #334155; border-radius: 8px;
    padding: 10px 13px; font-size: 12px; line-height: 1.55; font-family: monospace; min-width: 240px;
  }}
  #badge {{
    display: inline-block; padding: 2px 8px; border-radius: 4px;
    font-weight: 700; font-size: 11px; margin-top: 5px;
  }}
  .b-burn {{ background: rgba(249,115,22,0.22); color: #fb923c; border: 1px solid #f97316; }}
  .b-coast {{ background: rgba(56,189,248,0.20); color: #38bdf8; border: 1px solid #38bdf8; }}
  .b-freeze {{ background: rgba(239,68,68,0.25); color: #f87171; border: 1px solid #ef4444; }}
  #legend {{
    position: absolute; top: 12px; right: 12px; z-index: 10;
    background: rgba(15, 23, 42, 0.86); border: 1px solid #334155; border-radius: 8px;
    padding: 8px 12px; font-size: 11px; line-height: 1.65;
  }}
  .leg-row {{ display: flex; align-items: center; gap: 7px; }}
  .swatch {{ width: 12px; height: 3px; border-radius: 2px; display: inline-block; }}
  #controls {{
    display: flex; align-items: center; gap: 8px; margin-top: 10px;
    background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 8px 12px;
    flex-wrap: wrap;
  }}
  button {{
    background: #2563eb; color: #ffffff; border: 1px solid #3b82f6; border-radius: 6px;
    padding: 5px 12px; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
    transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }}
  button:hover {{
    background: #1d4ed8; color: #ffffff; border-color: #60a5fa;
  }}
  button.phase-btn {{
    background: #1e293b; color: #e2e8f0; border: 1px solid #475569;
  }}
  button.phase-btn:hover {{
    background: #334155; color: #ffffff; border-color: #38bdf8;
  }}
  button.phase-btn.active {{
    background: #0284c7; color: #ffffff; border-color: #38bdf8;
  }}
  select {{
    background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 6px;
    padding: 5px 8px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  select:hover {{ border-color: #38bdf8; }}
  input[type=range] {{ flex: 1; min-width: 120px; accent-color: #38bdf8; cursor: pointer; }}
  #hint {{ font-size: 11px; color: #94a3b8; white-space: nowrap; }}
</style>
</head>
<body>
<div id="outer">
  <div id="wrap">
    <div id="hud">
      <div style="font-weight:700; color:#38bdf8; margin-bottom:2px;">3D HOHMANN ORBITAL TELEMETRY</div>
      <div id="h_time">t        = 0.0 s</div>
      <div id="h_alt">Altitude = {alt1_km:.0f} km</div>
      <div id="h_dv">Cum. Δv  = 0.00 / {targets.get("dv_total_m_s", 0.0):.1f} m/s</div>
      <div id="h_f">Thrust   = 0.00 N</div>
      <div id="h_t">T_tank   = 295.0 K</div>
      <div id="h_htr">Heater   = OFF</div>
      <div id="badge" class="b-burn">🔥 BURN 1 (PERIGEE)</div>
    </div>
    <div id="legend">
      <div class="leg-row"><span class="swatch" style="background:#38bdf8;"></span>Initial Orbit ({alt1_km:.0f} km)</div>
      <div class="leg-row"><span class="swatch" style="background:#f59e0b;"></span>Hohmann Transfer</div>
      <div class="leg-row"><span class="swatch" style="background:#22c55e;"></span>Target Orbit ({alt2_km:.0f} km)</div>
      {"<div class='leg-row'><span class='swatch' style='background:#475569;'></span>Eclipse Shadow Zone</div>" if show_eclipse else ""}
    </div>
  </div>

  <div id="controls">
    <button id="playBtn">▶ Play</button>
    <button id="btnB1" class="phase-btn active">🔥 Burn 1</button>
    <button id="btnCoast" class="phase-btn">⏩ Coast</button>
    <button id="btnB2" class="phase-btn">🔥 Burn 2</button>
    <select id="speedSel" title="Animation Speed">
      <option value="0.5">0.5×</option>
      <option value="1" selected>1×</option>
      <option value="2">2×</option>
      <option value="4">4×</option>
    </select>
    <input id="scrubber" type="range" min="0" max="1" value="0" step="1" />
    <span id="hint">Drag to rotate · Scroll to zoom</span>
  </div>
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const DATA = {data_json};
const wrap = document.getElementById("wrap");

// --- Scene, Camera, Renderer ---
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x020617);

const camera = new THREE.PerspectiveCamera(44, wrap.clientWidth / wrap.clientHeight, 0.1, 200);
const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(wrap.clientWidth, wrap.clientHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
wrap.appendChild(renderer.domElement);

scene.add(new THREE.AmbientLight(0x94a3b8, 0.55));
const sunLight = new THREE.DirectionalLight(0xfffbeb, 1.35);
sunLight.position.set(14, 5, 10);
scene.add(sunLight);
const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.35);
rimLight.position.set(-10, -4, -8);
scene.add(rimLight);

// --- Starfield ---
const starGeo = new THREE.BufferGeometry();
const starPos = new Float32Array(650 * 3);
for (let i = 0; i < 650; i++) {{
  const r = 45 + Math.random() * 45;
  const th = Math.random() * Math.PI * 2;
  const ph = Math.acos(2 * Math.random() - 1);
  starPos[i * 3]     = r * Math.sin(ph) * Math.cos(th);
  starPos[i * 3 + 1] = r * Math.cos(ph);
  starPos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
}}
starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({{ color: 0xe2e8f0, size: 0.16, transparent: true, opacity: 0.78 }})));

// --- Procedural 3D Earth Texture (Zero external URLs / CORS-safe) ---
function createEarthTexture() {{
  const cv = document.createElement("canvas");
  cv.width = 512; cv.height = 256;
  const ctx = cv.getContext("2d");

  // Deep ocean gradient
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0.0, "#e2e8f0");
  grad.addColorStop(0.08, "#1e3a8a");
  grad.addColorStop(0.5, "#0c4a6e");
  grad.addColorStop(0.92, "#1e3a8a");
  grad.addColorStop(1.0, "#e2e8f0");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 256);

  // Stylized continents
  ctx.fillStyle = "#15803d";
  const blobs = [
    [110, 82, 46, 26], [140, 148, 28, 38], [255, 76, 38, 22],
    [270, 138, 34, 40], [355, 86, 58, 30], [415, 168, 26, 20],
    [205, 52, 22, 14]
  ];
  blobs.forEach(([x, y, rx, ry]) => {{
    ctx.beginPath(); ctx.ellipse(x, y, rx, ry, 0.25, 0, Math.PI * 2); ctx.fill();
  }});

  // Subtle cloud wisps
  ctx.fillStyle = "rgba(248, 250, 252, 0.22)";
  for (let i = 0; i < 42; i++) {{
    const cx = (i * 73) % 512, cy = 28 + ((i * 41) % 200);
    ctx.beginPath(); ctx.ellipse(cx, cy, 24 + (i % 20), 4 + (i % 5), 0.1, 0, Math.PI * 2); ctx.fill();
  }}
  return new THREE.CanvasTexture(cv);
}}

const R_EARTH = 1.95;
const earth = new THREE.Mesh(
  new THREE.SphereGeometry(R_EARTH, 48, 36),
  new THREE.MeshPhongMaterial({{ map: createEarthTexture(), specular: 0x38bdf8, shininess: 18 }})
);
scene.add(earth);

// Atmospheric Halo
const atmo = new THREE.Mesh(
  new THREE.SphereGeometry(R_EARTH * 1.07, 40, 32),
  new THREE.MeshBasicMaterial({{
    color: 0x38bdf8, transparent: true, opacity: 0.16,
    blending: THREE.AdditiveBlending, side: THREE.BackSide, depthWrite: false
  }})
);
scene.add(atmo);

// Optional Eclipse Shadow Cone (when Mission has Eclipse Coast)
if (DATA.show_eclipse) {{
  const shadowGeo = new THREE.CylinderGeometry(R_EARTH * 0.96, R_EARTH * 0.96, 7.5, 32, 1, true);
  const shadowMat = new THREE.MeshBasicMaterial({{
    color: 0x020617, transparent: true, opacity: 0.52, side: THREE.DoubleSide, depthWrite: false
  }});
  const shadowCyl = new THREE.Mesh(shadowGeo, shadowMat);
  shadowCyl.rotation.z = Math.PI / 2;
  shadowCyl.position.set(-3.75, 0, 0);
  scene.add(shadowCyl);
}}

// --- 3D Orbital Rings (Scaled for Clear Visual Separation) ---
const R1 = 2.55;
const R2 = 3.85;
const A_TX = 0.5 * (R1 + R2);
const E_TX = (R2 - R1) / (R2 + R1);

function makeCircleLine(radius, colorHex, opacity) {{
  const pts = [];
  for (let i = 0; i <= 128; i++) {{
    const a = (i / 128) * Math.PI * 2;
    pts.push(new THREE.Vector3(radius * Math.cos(a), 0, radius * Math.sin(a)));
  }}
  return new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(pts),
    new THREE.LineBasicMaterial({{ color: colorHex, transparent: true, opacity: opacity }})
  );
}}
scene.add(makeCircleLine(R1, 0x38bdf8, 0.55));
scene.add(makeCircleLine(R2, 0x22c55e, 0.55));

// Hohmann Transfer Half-Ellipse (theta: 0 -> pi)
const txPts = [];
for (let i = 0; i <= 96; i++) {{
  const th = (i / 96) * Math.PI;
  const r = (A_TX * (1 - E_TX * E_TX)) / (1 + E_TX * Math.cos(th));
  txPts.push(new THREE.Vector3(r * Math.cos(th), 0, r * Math.sin(th)));
}}
scene.add(new THREE.Line(
  new THREE.BufferGeometry().setFromPoints(txPts),
  new THREE.LineBasicMaterial({{ color: 0xf59e0b, transparent: true, opacity: 0.85 }})
));

// Burn 1 (Perigee) & Burn 2 (Apogee) Glowing Waypoint Markers
const b1Marker = new THREE.Mesh(new THREE.SphereGeometry(0.085, 16, 16), new THREE.MeshBasicMaterial({{ color: 0xf97316 }}));
b1Marker.position.set(R1, 0, 0); scene.add(b1Marker);
const b2Marker = new THREE.Mesh(new THREE.SphereGeometry(0.085, 16, 16), new THREE.MeshBasicMaterial({{ color: 0x22c55e }}));
b2Marker.position.set(-R2, 0, 0); scene.add(b2Marker);

// --- 3D Miniature CubeSat + Thruster Plume ---
const satGroup = new THREE.Group();
scene.add(satGroup);

const satBody = new THREE.Mesh(
  new THREE.BoxGeometry(0.28, 0.13, 0.13),
  new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, metalness: 0.7, roughness: 0.25 }})
);
satGroup.add(satBody);
const satPanelMat = new THREE.MeshPhongMaterial({{ color: 0x1d4ed8, specular: 0x93c5fd, shininess: 70 }});
const sp1 = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.015, 0.42), satPanelMat);
sp1.position.y = 0.08; satGroup.add(sp1);

// Exhaust Plume pointing along -X (opposite to CubeSat forward +X velocity)
const plumeGroup = new THREE.Group();
plumeGroup.position.x = -0.15;
satGroup.add(plumeGroup);
const pOuterGeo = new THREE.ConeGeometry(0.11, 0.72, 18, 1, true);
pOuterGeo.translate(0, -0.36, 0);
const pOuterMat = new THREE.MeshBasicMaterial({{ color: 0x38bdf8, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, depthWrite: false }});
const pOuter = new THREE.Mesh(pOuterGeo, pOuterMat);
pOuter.rotation.z = -Math.PI / 2; plumeGroup.add(pOuter);
const pCoreGeo = new THREE.ConeGeometry(0.055, 0.45, 14, 1, true);
pCoreGeo.translate(0, -0.225, 0);
const pCoreMat = new THREE.MeshBasicMaterial({{ color: 0xe0f2fe, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, depthWrite: false }});
const pCore = new THREE.Mesh(pCoreGeo, pCoreMat);
pCore.rotation.z = -Math.PI / 2; plumeGroup.add(pCore);

// --- Orbit Camera ---
let yaw = 0.35, pitch = 0.72, dist = 10.6, dragging = false, px = 0, py = 0;
function updateCamera() {{
  camera.position.set(dist * Math.cos(pitch) * Math.sin(yaw), dist * Math.sin(pitch), dist * Math.cos(pitch) * Math.cos(yaw));
  camera.lookAt(-0.4, 0, 0);
}}
updateCamera();
renderer.domElement.addEventListener("pointerdown", e => {{ dragging = true; px = e.clientX; py = e.clientY; }});
window.addEventListener("pointerup", () => {{ dragging = false; }});
window.addEventListener("pointermove", e => {{
  if (!dragging) return;
  yaw -= (e.clientX - px) * 0.008;
  pitch = Math.max(-1.4, Math.min(1.4, pitch + (e.clientY - py) * 0.008));
  px = e.clientX; py = e.clientY; updateCamera();
}});
renderer.domElement.addEventListener("wheel", e => {{
  e.preventDefault(); dist = Math.max(5.0, Math.min(20.0, dist + e.deltaY * 0.007)); updateCamera();
}}, {{ passive: false }});

function posAtFrame(i) {{
  const ph = DATA.phase[i];
  const th = DATA.theta[i];
  let r = R1;
  if (ph === "coast") {{
    r = (A_TX * (1 - E_TX * E_TX)) / (1 + E_TX * Math.cos(th));
  }} else if (ph === "burn2") {{
    r = R2;
  }}
  return new THREE.Vector3(r * Math.cos(th), 0, r * Math.sin(th));
}}

// --- Playback & Controls ---
const scrubber = document.getElementById("scrubber");
const playBtn = document.getElementById("playBtn");
const speedSel = document.getElementById("speedSel");
const btnB1 = document.getElementById("btnB1");
const btnCoast = document.getElementById("btnCoast");
const btnB2 = document.getElementById("btnB2");
scrubber.max = DATA.t.length - 1;

let frame = 0, playing = true, speed = 1.0, acc = 0, lastTs = null;

function setActivePhaseBtn(ph) {{
  btnB1.className = "phase-btn" + (ph === "burn1" ? " active" : "");
  btnCoast.className = "phase-btn" + (ph === "coast" ? " active" : "");
  btnB2.className = "phase-btn" + (ph === "burn2" ? " active" : "");
}}

function applyFrame(i) {{
  const pos = posAtFrame(i);
  const nextPos = posAtFrame(Math.min(i + 1, DATA.t.length - 1));
  satGroup.position.copy(pos);

  // Align CubeSat +X axis along velocity tangent
  const dir = nextPos.clone().sub(pos);
  if (dir.lengthSq() > 1e-8) {{
    satGroup.rotation.y = Math.atan2(-dir.z, dir.x);
  }}

  const ph = DATA.phase[i];
  const Fk = DATA.F[i];
  const Tt = DATA.T_tank[i];
  const burning = (ph !== "coast") && (Fk > 0.02);
  const qHtr = (ph === "burn2") ? DATA.Q_heater_b2 : DATA.Q_heater_b1;
  const htrOn = burning && (qHtr > 0.0);
  plumeGroup.visible = burning;
  if (burning) {{
    const s = 0.55 + 0.85 * Math.min(1.0, Fk / DATA.F_max);
    plumeGroup.scale.set(s, s, s);
    pOuterMat.color.setHex(htrOn ? 0xf97316 : 0x38bdf8);
    pCoreMat.color.setHex(htrOn ? 0xfef08a : 0xe0f2fe);
  }}

  document.getElementById("h_time").textContent = `t        = ${{DATA.t[i].toFixed(1)}} s`;
  document.getElementById("h_alt").textContent  = `Altitude = ${{DATA.alt_km[i].toFixed(1)}} km`;
  document.getElementById("h_dv").textContent   = `Cum. Δv  = ${{DATA.dv[i].toFixed(2)}} / ${{DATA.dv_total.toFixed(1)}} m/s`;
  document.getElementById("h_f").textContent    = `Thrust   = ${{Fk.toFixed(2)}} N`;
  document.getElementById("h_t").textContent    = `T_tank   = ${{Tt.toFixed(1)}} K`;
  document.getElementById("h_htr").textContent  = ph === "coast" ? "Heater   = STANDBY" : (qHtr > 0 ? `Heater   = ${{qHtr.toFixed(0)}} W ON` : "Heater   = OFF");

  const badge = document.getElementById("badge");
  if (Tt < DATA.min_temp_K) {{
    badge.className = "b-freeze"; badge.textContent = `❄ VALVE FREEZE (< ${{DATA.min_temp_K.toFixed(0)}} K)`;
  }} else if (ph === "burn1") {{
    badge.className = "b-burn"; badge.textContent = "🔥 BURN 1 (PERIGEE)";
  }} else if (ph === "coast") {{
    badge.className = "b-coast"; badge.textContent = DATA.show_eclipse ? "🌑 ECLIPSE COAST" : "⏩ HOHMANN COAST";
  }} else {{
    badge.className = "b-burn"; badge.textContent = "🔥 BURN 2 (APOGEE)";
  }}
  setActivePhaseBtn(ph);
}}

playBtn.onclick = () => {{
  if (!playing && frame >= DATA.t.length - 1) {{ frame = 0; scrubber.value = 0; applyFrame(0); }}
  playing = !playing; lastTs = null;
  playBtn.textContent = playing ? "⏸ Pause" : "▶ Play";
}};
speedSel.onchange = () => {{ speed = parseFloat(speedSel.value); }};
scrubber.oninput = () => {{ frame = parseInt(scrubber.value, 10); applyFrame(frame); }};
btnB1.onclick = () => {{ frame = DATA.i_b1; scrubber.value = frame; applyFrame(frame); }};
btnCoast.onclick = () => {{ frame = DATA.i_coast; scrubber.value = frame; applyFrame(frame); }};
btnB2.onclick = () => {{ frame = DATA.i_b2; scrubber.value = frame; applyFrame(frame); }};

applyFrame(0);
playBtn.textContent = "⏸ Pause";

function animate(ts) {{
  requestAnimationFrame(animate);
  earth.rotation.y += 0.0012;

  if (plumeGroup.visible) {{
    const flick = 1.0 + 0.08 * Math.sin(ts * 0.04);
    pCore.scale.set(flick, flick, flick);
  }}

  if (playing) {{
    if (lastTs === null) lastTs = ts;
    const dt = Math.min((ts - lastTs) / 1000.0, 0.1);
    lastTs = ts;
    acc += dt * 14.0 * speed;
    if (acc >= 1.0) {{
      const step = Math.floor(acc);
      acc -= step;
      frame = Math.min(DATA.t.length - 1, frame + step);
      scrubber.value = frame;
      applyFrame(frame);
      if (frame >= DATA.t.length - 1) {{
        playing = false;
        playBtn.textContent = "▶ Play";
      }}
    }}
  }} else {{
    lastTs = ts;
  }}

  renderer.render(scene, camera);
}}
requestAnimationFrame(animate);

window.addEventListener("resize", () => {{
  camera.aspect = wrap.clientWidth / wrap.clientHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(wrap.clientWidth, wrap.clientHeight);
}});
</script>
</body>
</html>
"""
