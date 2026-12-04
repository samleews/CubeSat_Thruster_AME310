import json
import numpy as np


def render_cubesat_3d(
    res: dict,
    gas_gamma: float = 1.4,
    use_regulator: bool = False,
    use_heater: bool = False,
    Q_heater: float = 0.0,
    T_freeze: float = 215.0,
) -> str:
    """Return self-contained Three.js HTML for an interactive 3D thermal CubeSat & thruster."""
    t = np.asarray(res["t"], dtype=float)
    T_tank = np.asarray(res["T"], dtype=float)
    P_MPa = np.asarray(res["P"], dtype=float) / 1e6
    F = np.asarray(res.get("F_plugged", res["F"]), dtype=float)

    # Fallback throat temperature & ice buildup if freezing helper wasn't run
    if "T_throat" in res:
        T_throat = np.asarray(res["T_throat"], dtype=float)
    else:
        T_throat = T_tank * (2.0 / (gas_gamma + 1.0)) + (35.0 if use_heater and Q_heater > 0 else 0.0)

    if "ice_buildup" in res:
        ice = np.asarray(res["ice_buildup"], dtype=float)
    else:
        ice = np.clip((T_freeze - T_throat) / 45.0, 0.0, 0.95)

    # Downsample to ~120 frames for lightweight JSON transfer
    n = len(t)
    idx = np.linspace(0, n - 1, min(n, 120), dtype=int)
    payload = {
        "t": np.round(t[idx], 2).tolist(),
        "T_tank": np.round(T_tank[idx], 2).tolist(),
        "T_throat": np.round(T_throat[idx], 2).tolist(),
        "P_MPa": np.round(P_MPa[idx], 3).tolist(),
        "F": np.round(F[idx], 3).tolist(),
        "F_max": float(max(F.max(), 1e-3)),
        "ice": np.round(ice[idx], 3).tolist(),
        "use_regulator": bool(use_regulator),
        "use_heater": bool(use_heater and Q_heater > 0),
        "Q_heater": float(Q_heater if use_heater else 0.0),
        "T_freeze": float(T_freeze),
    }
    data_json = json.dumps(payload)

    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, sans-serif; }}
  body {{ background: #0b1120; color: #e2e8f0; overflow: hidden; }}
  #wrap {{ position: relative; width: 100%; height: 540px; border: 1px solid #1e293b; border-radius: 10px; overflow: hidden; }}
  #hud {{
    position: absolute; top: 12px; left: 12px; z-index: 10;
    background: rgba(15, 23, 42, 0.86); border: 1px solid #334155; border-radius: 8px;
    padding: 10px 12px; font-size: 12px; line-height: 1.55; font-family: monospace; min-width: 215px;
  }}
  #badge {{
    display: inline-block; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 11px; margin-top: 4px;
  }}
  .ok {{ background: rgba(34,197,94,0.2); color: #4ade80; border: 1px solid #22c55e; }}
  .freeze {{ background: rgba(239,68,68,0.25); color: #f87171; border: 1px solid #ef4444; }}
  #colorbar {{
    position: absolute; top: 12px; right: 12px; z-index: 10;
    background: rgba(15, 23, 42, 0.86); border: 1px solid #334155; border-radius: 8px;
    padding: 8px 10px; font-size: 11px; text-align: center;
  }}
  .grad {{
    width: 14px; height: 110px; margin: 6px auto; border-radius: 4px;
    background: linear-gradient(to top, #2563eb 0%, #38bdf8 30%, #22c55e 55%, #f59e0b 80%, #ef4444 100%);
  }}
  #controls {{
    position: absolute; bottom: 12px; left: 12px; right: 12px; z-index: 10;
    display: flex; align-items: center; gap: 10px;
    background: rgba(15, 23, 42, 0.88); border: 1px solid #334155; border-radius: 8px; padding: 8px 12px;
  }}
  button {{
    background: #2563eb; color: #fff; border: none; border-radius: 6px;
    padding: 5px 12px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  button:hover {{ background: #1d4ed8; }}
  input[type=range] {{ flex: 1; accent-color: #38bdf8; cursor: pointer; }}
  #hint {{ font-size: 11px; color: #94a3b8; white-space: nowrap; }}
</style>
</head>
<body>
<div id="wrap">
  <div id="hud">
    <div style="font-weight:700; color:#38bdf8; margin-bottom:2px;">3D THERMAL TELEMETRY</div>
    <div id="h_time">t        = 0.0 s</div>
    <div id="h_ttank">T_tank   = 295.0 K</div>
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
  <div id="controls">
    <button id="playBtn">⏸ Pause</button>
    <input id="scrubber" type="range" min="0" max="1" value="0" step="1" />
    <span id="hint">Drag to rotate · Scroll to zoom</span>
  </div>
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const DATA = {data_json};
const wrap = document.getElementById("wrap");

// --- Thermal Colormap: 180 K (cryo blue) -> 235 K (cyan) -> 290 K (green) -> 355 K (amber) -> 420 K (red) ---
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
      const r = (a[1] + (b[1] - a[1]) * u) / 255;
      const g = (a[2] + (b[2] - a[2]) * u) / 255;
      const bl = (a[3] + (b[3] - a[3]) * u) / 255;
      return new THREE.Color(r, g, bl);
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
wrap.appendChild(renderer.domElement);

// Lights
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const keyLight = new THREE.DirectionalLight(0xffffff, 0.9);
keyLight.position.set(6, 7, 8);
scene.add(keyLight);
const rimLight = new THREE.DirectionalLight(0x60a5fa, 0.45);
rimLight.position.set(-6, -4, -6);
scene.add(rimLight);

const sat = new THREE.Group();
scene.add(sat);

// 1. 3U CubeSat Cutaway Chassis (semi-transparent shell + metal frame edges)
const chassisGeo = new THREE.BoxGeometry(4.2, 1.55, 1.55);
const chassisEdges = new THREE.EdgesGeometry(chassisGeo);
const chassisWire = new THREE.LineSegments(chassisEdges, new THREE.LineBasicMaterial({{ color: 0x94a3b8 }}));
sat.add(chassisWire);
const chassisGlass = new THREE.Mesh(
  chassisGeo,
  new THREE.MeshPhongMaterial({{ color: 0x334155, transparent: true, opacity: 0.14, depthWrite: false }})
);
sat.add(chassisGlass);

// Solar Arrays (top & bottom wings)
const panelMat = new THREE.MeshPhongMaterial({{ color: 0x1e3a8a, specular: 0x60a5fa, shininess: 60 }});
const panelGeo = new THREE.BoxGeometry(3.6, 0.05, 1.45);
const pTop = new THREE.Mesh(panelGeo, panelMat);
pTop.position.set(-0.2, 0.84, 0);
sat.add(pTop);
const pBot = new THREE.Mesh(panelGeo, panelMat);
pBot.position.set(-0.2, -0.84, 0);
sat.add(pBot);

// 2. Propellant Tank (Cylinder + Hemispherical End Caps)
const tankMat = new THREE.MeshStandardMaterial({{ color: 0x22c55e, metalness: 0.35, roughness: 0.35 }});
const tankGroup = new THREE.Group();
const tankCyl = new THREE.Mesh(new THREE.CylinderGeometry(0.56, 0.56, 1.5, 32), tankMat);
tankCyl.rotation.z = Math.PI / 2;
tankGroup.add(tankCyl);
const capGeo = new THREE.SphereGeometry(0.56, 32, 16);
const capL = new THREE.Mesh(capGeo, tankMat);
capL.position.x = -0.75;
tankGroup.add(capL);
const capR = new THREE.Mesh(capGeo, tankMat);
capR.position.x = 0.75;
tankGroup.add(capR);
tankGroup.position.x = -0.65;
sat.add(tankGroup);

// 3. Feed Line & Optional Pressure Regulator
const pipeMat = new THREE.MeshStandardMaterial({{ color: 0x94a3b8, metalness: 0.6, roughness: 0.3 }});
const pipe = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 1.15, 16), pipeMat);
pipe.rotation.z = Math.PI / 2;
pipe.position.x = 1.05;
sat.add(pipe);

const regMat = new THREE.MeshStandardMaterial({{
  color: DATA.use_regulator ? 0x38bdf8 : 0x475569, metalness: 0.4, roughness: 0.4
}});
const regBlock = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.42, 0.42), regMat);
regBlock.position.x = 0.92;
sat.add(regBlock);

// 4. Resistojet Heater Coil
const heaterMat = new THREE.MeshStandardMaterial({{
  color: 0x64748b, emissive: 0x000000, emissiveIntensity: 0.0, metalness: 0.5, roughness: 0.3
}});
const heaterGroup = new THREE.Group();
for (let i = 0; i < 4; i++) {{
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.035, 12, 24), heaterMat);
  ring.rotation.y = Math.PI / 2;
  ring.position.x = 1.32 + i * 0.11;
  heaterGroup.add(ring);
}}
sat.add(heaterGroup);

// 5. Converging-Diverging Bell Nozzle (LatheGeometry)
const nozzlePts = [
  new THREE.Vector2(0.24, 0.0),
  new THREE.Vector2(0.18, 0.16),
  new THREE.Vector2(0.09, 0.32),  // throat
  new THREE.Vector2(0.20, 0.58),
  new THREE.Vector2(0.36, 0.92),  // exit
];
const nozzleGeo = new THREE.LatheGeometry(nozzlePts, 32);
const nozzleMat = new THREE.MeshStandardMaterial({{
  color: 0x38bdf8, metalness: 0.55, roughness: 0.25, side: THREE.DoubleSide
}});
const nozzle = new THREE.Mesh(nozzleGeo, nozzleMat);
nozzle.rotation.z = -Math.PI / 2;
nozzle.position.x = 1.72;
sat.add(nozzle);

// 6. Dynamic Frost / Ice Buildup Collar at Nozzle Throat
const iceMat = new THREE.MeshStandardMaterial({{
  color: 0xe0f2fe, emissive: 0x38bdf8, emissiveIntensity: 0.35,
  transparent: true, opacity: 0.0, roughness: 0.15
}});
const iceRing = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.06, 12, 24), iceMat);
iceRing.rotation.y = Math.PI / 2;
iceRing.position.x = 2.04;
sat.add(iceRing);

// 7. Reactive Exhaust Plume
const plumeGeo = new THREE.ConeGeometry(0.34, 1.8, 24, 1, true);
plumeGeo.translate(0, -0.9, 0);
const plumeMat = new THREE.MeshBasicMaterial({{
  color: 0xfb923c, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false
}});
const plume = new THREE.Mesh(plumeGeo, plumeMat);
plume.rotation.z = Math.PI / 2;
plume.position.x = 2.64;
sat.add(plume);

// --- Lightweight Orbit Camera (drag + wheel, zero external dependency) ---
let yaw = 0.55, pitch = 0.32, dist = 7.2;
let dragging = false, px = 0, py = 0;

function updateCamera() {{
  camera.position.set(
    dist * Math.cos(pitch) * Math.sin(yaw),
    dist * Math.sin(pitch),
    dist * Math.cos(pitch) * Math.cos(yaw)
  );
  camera.lookAt(0.4, 0, 0);
}}
updateCamera();

renderer.domElement.addEventListener("pointerdown", e => {{ dragging = true; px = e.clientX; py = e.clientY; }});
window.addEventListener("pointerup", () => {{ dragging = false; }});
window.addEventListener("pointermove", e => {{
  if (!dragging) return;
  yaw -= (e.clientX - px) * 0.008;
  pitch = Math.max(-1.3, Math.min(1.3, pitch + (e.clientY - py) * 0.008));
  px = e.clientX; py = e.clientY;
  updateCamera();
}});
renderer.domElement.addEventListener("wheel", e => {{
  e.preventDefault();
  dist = Math.max(3.8, Math.min(13.0, dist + e.deltaY * 0.005));
  updateCamera();
}}, {{ passive: false }});

// --- Playback & Thermal State Binding ---
const scrubber = document.getElementById("scrubber");
const playBtn = document.getElementById("playBtn");
scrubber.max = DATA.t.length - 1;
let frame = 0, playing = true, lastTick = 0;

playBtn.onclick = () => {{
  playing = !playing;
  playBtn.textContent = playing ? "⏸ Pause" : "▶ Play";
}};
scrubber.oninput = () => {{
  frame = parseInt(scrubber.value, 10);
  applyFrame(frame);
}};

function applyFrame(i) {{
  const Tt = DATA.T_tank[i];
  const Tth = DATA.T_throat[i];
  const Fk = DATA.F[i];
  const iceVal = DATA.ice[i];
  const openPct = Math.max(0, (1.0 - iceVal) * 100.0);

  // Tank & Pipe color
  const cTank = tempToColor(Tt);
  tankMat.color.copy(cTank);
  pipeMat.color.copy(cTank);

  // Heater glow
  if (DATA.use_heater && Fk > 0.02) {{
    const glow = Math.min(1.0, DATA.Q_heater / 60.0);
    heaterMat.color.setHex(0xf97316);
    heaterMat.emissive.setHex(0xea580c);
    heaterMat.emissiveIntensity = 0.4 + 1.4 * glow;
  }} else {{
    heaterMat.color.setHex(0x64748b);
    heaterMat.emissive.setHex(0x000000);
    heaterMat.emissiveIntensity = 0.0;
  }}

  // Nozzle color + frost/ice buildup
  nozzleMat.color.copy(tempToColor(Tth));
  if (iceVal > 0.01) {{
    iceMat.opacity = Math.min(0.92, 0.2 + iceVal * 0.85);
    const s = 0.65 + iceVal * 1.15;
    iceRing.scale.set(s, s, s);
  }} else {{
    iceMat.opacity = 0.0;
  }}

  // Exhaust plume scaling
  if (Fk > 0.02) {{
    const frac = Math.min(1.0, Fk / DATA.F_max);
    plume.visible = true;
    plume.scale.set(0.6 + 0.5 * frac, 0.35 + 1.15 * frac, 0.6 + 0.5 * frac);
    plumeMat.color.setHex(DATA.use_heater ? 0xfb923c : 0x38bdf8);
    plumeMat.opacity = 0.25 + 0.45 * frac;
  }} else {{
    plume.visible = false;
  }}

  // Update HUD
  document.getElementById("h_time").textContent = `t        = ${{DATA.t[i].toFixed(1)}} s`;
  document.getElementById("h_ttank").textContent = `T_tank   = ${{Tt.toFixed(1)}} K`;
  document.getElementById("h_tthr").textContent = `T_throat = ${{Tth.toFixed(1)}} K`;
  document.getElementById("h_open").textContent = `Throat   = ${{openPct.toFixed(1)}}% open`;
  document.getElementById("h_f").textContent = `Thrust   = ${{Fk.toFixed(2)}} N`;

  const badge = document.getElementById("badge");
  if (Tth < DATA.T_freeze || iceVal > 0.05) {{
    badge.className = "freeze";
    badge.textContent = iceVal > 0.25 ? "❄ NOZZLE PLUGGING" : "❄ FREEZE RISK";
  }} else {{
    badge.className = "ok";
    badge.textContent = "NOMINAL FLOW";
  }}
}}

applyFrame(0);

function animate(ts) {{
  requestAnimationFrame(animate);
  if (playing && ts - lastTick > 55) {{
    frame = (frame + 1) % DATA.t.length;
    scrubber.value = frame;
    applyFrame(frame);
    lastTick = ts;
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