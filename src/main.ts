import { BODIES, FIXED_DT } from "./data/constants";
import { SITES, findPad, parseSelection, selectionQuery, type Selection, type SiteId } from "./game/sites";
import { enginePerformance } from "./physics/mass";
import { kinematics } from "./physics/kinematics";
import { scoreLanding } from "./physics/landing";
import { stepVehicle } from "./physics/integrator";
import { Autopilot } from "./physics/autopilot";
import { deg } from "./physics/math";
import { ZERO_CONTROL, type Control, type State } from "./physics/state";
import { makeScenario, type Scenario } from "./sim/scenario";
import { createWorld, type CamMode, type WorldView } from "./render/world";

const app = document.querySelector<HTMLElement>("#app");
if (!app) throw new Error("missing app");

app.innerHTML = `
  <div id="view"></div>
  <section id="setup" class="panel">
    <p class="kicker">Terminal descent</p>
    <h1>Starship landing</h1>
    <p class="lede">Fly a stainless ship or a Super Heavy booster onto a pad, or into the chopsticks on an Earth catch tower.</p>
    <label for="vehicle">Vehicle</label>
    <select id="vehicle">
      <option value="ship">Starship upper stage</option>
      <option value="booster">Super Heavy booster</option>
    </select>
    <label for="site">Location</label>
    <select id="site"></select>
    <label for="pad">Pad</label>
    <select id="pad"></select>
    <label for="dest">Destination</label>
    <select id="dest">
      <option value="earth">Earth return</option>
      <option value="moon">Moon</option>
      <option value="mars">Mars</option>
    </select>
    <label class="toggle"><input id="autopilot" type="checkbox" checked /> Autopilot</label>
    <div class="row">
      <button id="launch" class="btn grow" type="button">Launch</button>
      <button id="random" class="btn ghost" type="button">Randomize</button>
    </div>
    <p id="fictional" class="note" hidden></p>
    <p id="pad-status" class="brief"></p>
    <p id="brief" class="brief"></p>
    <details class="controls-help">
      <summary>Manual controls</summary>
      <ul>
        <li><kbd>Shift</kbd>/<kbd>F</kbd> throttle up · <kbd>Ctrl</kbd>/<kbd>V</kbd> down · <kbd>X</kbd> cut engines</li>
        <li><kbd>W</kbd>/<kbd>S</kbd> pitch · <kbd>A</kbd>/<kbd>D</kbd> yaw · <kbd>Q</kbd>/<kbd>E</kbd> roll (gimbal + RCS)</li>
        <li><kbd>T</kbd> toggle autopilot · <kbd>C</kbd> camera · <kbd>P</kbd> pause · <kbd>R</kbd> restart · <kbd>Esc</kbd> setup</li>
      </ul>
    </details>
    <div class="links">
      <button id="open-credits" type="button">Credits</button>
    </div>
  </section>
  <div id="hud" hidden>
    <div id="mission" class="hud-card">
      <h2 id="mission-title"></h2>
      <p id="mission-sub"></p>
      <div id="mission-badge" class="badge" hidden>Fictional</div>
    </div>
    <div id="phase" class="hud-card"><span id="phase-label">Coast</span></div>
    <div id="help" class="hud-card">
      <div><kbd>Shift</kbd>/<kbd>F</kbd> throttle up · <kbd>Ctrl</kbd>/<kbd>V</kbd> down · <kbd>X</kbd> cut</div>
      <div><kbd>W</kbd>/<kbd>S</kbd> pitch · <kbd>A</kbd>/<kbd>D</kbd> yaw · <kbd>Q</kbd>/<kbd>E</kbd> roll</div>
      <div><kbd>T</kbd> autopilot · <kbd>C</kbd> camera · <kbd>P</kbd> pause · <kbd>R</kbd> restart · <kbd>Esc</kbd> setup</div>
    </div>
    <div id="readout" class="hud-card">
      <div class="readout-item"><span>ALT m</span><strong id="hud-alt">0</strong></div>
      <div class="readout-item"><span>VSI m/s</span><strong id="hud-vy">0</strong></div>
      <div class="readout-item"><span>HSPD m/s</span><strong id="hud-vh">0</strong></div>
      <div class="readout-item"><span>TILT °</span><strong id="hud-tilt">0</strong></div>
      <div class="readout-item"><span>PROP</span><strong id="hud-prop">100%</strong><div class="bar"><i id="prop-bar"></i></div></div>
      <div class="readout-item"><span>THR</span><strong id="hud-thr">0%</strong><div class="bar"><i id="thr-bar"></i></div></div>
      <div class="readout-item"><span>T/W</span><strong id="hud-tw">0.00</strong><div id="hud-eng" style="color:var(--muted);font-size:12px">0 eng</div></div>
    </div>
  </div>
  <section id="result" class="panel" hidden>
    <p class="kicker" id="result-kicker">Outcome</p>
    <h2 id="result-title">Landed</h2>
    <p class="score" id="result-score">0</p>
    <p class="reasons" id="result-reasons"></p>
    <div class="row">
      <button id="retry" class="btn" type="button">Fly again</button>
      <button id="result-setup" class="btn ghost" type="button">Setup</button>
    </div>
  </section>
  <section id="credits" class="panel" hidden>
    <p class="kicker">Sources</p>
    <h2>Credits</h2>
    <figure>
      <img src="/images/spacex-starship-stack.jpg" alt="Starship stacked on Super Heavy at Starbase" />
      <figcaption>Starship and Super Heavy stack. Official SpaceX Photos, CC BY-NC 2.0.</figcaption>
    </figure>
    <ul>
      <li><a href="https://www.flickr.com/photos/spacex/51370391101/" target="_blank" rel="noreferrer">Flickr photo 51370391101</a> — Official SpaceX Photos, CC BY-NC 2.0. Non-commercial use.</li>
      <li><a href="https://svs.gsfc.nasa.gov/2915/" target="_blank" rel="noreferrer">Blue Marble</a> — NASA SVS, public domain. Earth globe and color reference.</li>
      <li><a href="https://svs.gsfc.nasa.gov/4720/" target="_blank" rel="noreferrer">CGI Moon Kit / LRO color</a> — NASA SVS, public domain. Lunar surface and the Moon in the Earth sky.</li>
      <li><a href="https://astrogeology.usgs.gov/search/map/mars_viking_colorized_global_mosaic_232m" target="_blank" rel="noreferrer">Mars Viking Colorized Global Mosaic (MDIM 2.1)</a> — USGS Astrogeology / NASA, public domain. Mars ground, cropped over Isidis Planitia.</li>
      <li>Pad, tower and tank-farm positions: © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>, ODbL.</li>
      <li>Gravity and atmosphere: <a href="https://nssdc.gsfc.nasa.gov/planetary/factsheet/" target="_blank" rel="noreferrer">NASA planetary fact sheets</a>. Vehicle figures: <a href="https://www.spacex.com/vehicles/starship/" target="_blank" rel="noreferrer">SpaceX Starship page</a> and Wikipedia (sources are in src/data/constants.ts).</li>
    </ul>
    <p>Dry masses, landing and catch tolerances, and schematic positions are game assumptions. The Illinois site is fictional.</p>
    <p>No SpaceX video is hosted here. Official films stay on SpaceX and NASA sites, for example <a href="https://www.youtube.com/watch?v=hI9HQfCAw64" target="_blank" rel="noreferrer">Starship Flight 5</a> and the <a href="https://www.spacex.com/launches/starship-flight-5" target="_blank" rel="noreferrer">Flight 5 mission page</a>.</p>
    <p>Vehicle geometry in the sim is procedural. It is not a SpaceX model.</p>
    <button id="close-credits" class="btn" type="button">Close</button>
  </section>
`;

const view = must("#view");
const setupEl = must("#setup");
const hudEl = must("#hud");
const resultEl = must("#result");
const creditsEl = must("#credits");
const vehicleSel = must<HTMLSelectElement>("#vehicle");
const siteSel = must<HTMLSelectElement>("#site");
const padSel = must<HTMLSelectElement>("#pad");
const destSel = must<HTMLSelectElement>("#dest");
const autoBox = must<HTMLInputElement>("#autopilot");
const fictionalEl = must("#fictional");
const briefEl = must("#brief");
const padStatusEl = must("#pad-status");

for (const site of Object.values(SITES)) {
  const opt = document.createElement("option");
  opt.value = site.id;
  opt.textContent = site.fictional ? `${site.name} (fictional)` : site.name;
  siteSel.append(opt);
}

let world: WorldView | null = null;
let scenario: Scenario | null = null;
let state: State | null = null;
let pilot: Autopilot | null = null;
let mode: "setup" | "fly" | "done" = "setup";
let autopilotOn = true;
let paused = false;
let cam: CamMode = "cinematic";
let hold = 0;
let simTime = 0;
let phase = "ready";
let manualThrottle = 0;
let lastControl: Control = { ...ZERO_CONTROL };
const keys = new Set<string>();

function must<T extends Element = HTMLElement>(sel: string): T {
  const node = app!.querySelector<T>(sel);
  if (!node) throw new Error(sel);
  return node;
}

function currentSelection(): Selection {
  return {
    vehicle: vehicleSel.value === "booster" ? "booster" : "ship",
    site: siteSel.value as SiteId,
    pad: padSel.value,
    dest: destSel.value === "moon" || destSel.value === "mars" ? destSel.value : "earth",
    autopilot: autoBox.checked,
  };
}

function fillPads() {
  const site = SITES[siteSel.value as SiteId];
  const previous = padSel.value;
  padSel.replaceChildren();
  for (const pad of site.pads) {
    const opt = document.createElement("option");
    opt.value = pad.id;
    opt.textContent = pad.name + (pad.shipCatch ? " (booster + ship catch)" : pad.tower ? " (booster catch)" : " (no tower)");
    padSel.append(opt);
  }
  if (site.pads.some((pad) => pad.id === previous)) padSel.value = previous;
  fictionalEl.hidden = !site.fictional;
  fictionalEl.textContent = site.fictional ? `Fictional. ${site.fictionalNote}` : "";
  refreshBrief();
}

function refreshBrief() {
  try {
    const next = makeScenario(currentSelection());
    briefEl.textContent = next.briefing;
    const site = SITES[siteSel.value as SiteId];
    const pad = findPad(site, padSel.value);
    if (pad) {
      const where = pad.lat !== null && pad.lon !== null ? `${pad.lat.toFixed(4)}°, ${pad.lon.toFixed(4)}° · ` : "";
      padStatusEl.textContent = `${where}${pad.status}${next.bodyId !== "earth" ? " · Off Earth the pad layout is reused as the landing zone." : ""}`;
    }
    if (mode === "setup") mountPreview(next);
  } catch {
    briefEl.textContent = "";
  }
}

function mountPreview(next: Scenario) {
  world?.dispose();
  world = createWorld(view, next);
  world.resize();
  const parked = parkedState(next);
  world.setFlight(parked, 0, 0, 0);
  world.setCamera("orbit", 0.016, true);
}

function parkedState(next: Scenario): State {
  const half = next.vehicle.height / 2;
  const baseY = next.catch ? next.targetBaseAlt : 0;
  return {
    px: next.targetX,
    py: baseY + half,
    pz: next.targetZ,
    vx: 0,
    vy: 0,
    vz: 0,
    qw: 1,
    qx: 0,
    qy: 0,
    qz: 0,
    wx: 0,
    wy: 0,
    wz: 0,
    propellant: next.initialPropellant,
  };
}

function launch(sel: Selection) {
  scenario = makeScenario(sel);
  state = { ...scenario.initial };
  pilot = new Autopilot({
    body: BODIES[scenario.bodyId],
    vehicle: scenario.vehicle,
    targetX: scenario.targetX,
    targetZ: scenario.targetZ,
    targetBaseAlt: scenario.targetBaseAlt,
    catch: scenario.catch,
  });
  autopilotOn = sel.autopilot;
  manualThrottle = 0;
  lastControl = { ...ZERO_CONTROL };
  hold = 0;
  simTime = 0;
  paused = false;
  phase = autopilotOn ? "autopilot" : "manual";
  cam = autopilotOn ? "cinematic" : "chase";
  mode = "fly";
  setupEl.hidden = true;
  resultEl.hidden = true;
  hudEl.hidden = false;
  must("#mission-title").textContent = `${scenario.vehicle.name} · ${BODIES[scenario.bodyId].name}`;
  must("#mission-sub").textContent = `${scenario.bodyId === "earth" ? "" : "Landing zone laid out like "}${scenario.siteName} · ${scenario.padName}${scenario.catch ? " · chopstick catch" : " · pad landing"}`;
  const badge = must("#mission-badge");
  badge.hidden = !scenario.fictional;
  world?.dispose();
  world = createWorld(view, scenario);
  world.resize();
  const url = selectionQuery(sel);
  history.replaceState(null, "", url);
}

function finishFlight(outcome: string, sampleAlt: number, crashed: boolean) {
  if (!scenario || !state || mode === "done") return;
  mode = "done";
  const kin = kinematics(state, scenario.vehicle.height);
  const sample = {
    verticalSpeed: kin.bvy,
    horizontalSpeed: Math.hypot(kin.bvx, kin.bvz),
    tiltDeg: deg(kin.tiltRad),
    positionError: Math.hypot(kin.baseX - scenario.targetX, kin.baseZ - scenario.targetZ),
    baseAltitude: Math.max(scenario.catch ? sampleAlt : 0, scenario.catch ? sampleAlt : 0),
    crashed,
  };
  if (!scenario.catch) sample.baseAltitude = Math.max(0, kin.baseY);
  const scored = scoreLanding(sample, scenario.tolerances);
  const success = scored.success && outcome !== "missed the chopsticks" && outcome !== "timed out";
  must("#result-title").textContent = success
    ? scenario.catch
      ? "Caught"
      : "Landed"
    : outcome === "missed the chopsticks"
      ? "Missed the chopsticks"
      : "Failed";
  must("#result-title").className = success ? "good" : "bad";
  must("#result-score").textContent = String(scored.score);
  must("#result-reasons").textContent = success
    ? "Inside the vertical speed, horizontal speed, tilt, and position window."
    : scored.reasons.join(", ") || outcome;
  resultEl.hidden = false;
  if (scenario.catch && success) world?.setCaught(true);
}

function manualControl(dt: number): Control {
  if (!scenario) return { ...ZERO_CONTROL };
  const up = keys.has("shift") || keys.has("f");
  const down = keys.has("control") || keys.has("v");
  if (keys.has("x")) manualThrottle = 0;
  else if (keys.has(" ")) manualThrottle = 1;
  else manualThrottle = clamp01(manualThrottle + ((up ? 1 : 0) - (down ? 1 : 0)) * 0.55 * dt);
  const pitch = (keys.has("s") ? 1 : 0) - (keys.has("w") ? 1 : 0);
  const yaw = (keys.has("d") ? 1 : 0) - (keys.has("a") ? 1 : 0);
  const roll = (keys.has("e") ? 1 : 0) - (keys.has("q") ? 1 : 0);
  const vehicle = scenario.vehicle;
  const cap = Math.min(vehicle.maxLandingEngines, vehicle.id === "booster" ? 5 : 3);
  const engines = manualThrottle >= vehicle.minThrottle ? cap : 0;
  const torque = vehicle.rcsTorque * 0.4;
  return {
    engines,
    throttle: engines ? Math.max(manualThrottle, vehicle.minThrottle) : 0,
    gimbalX: pitch * 0.1,
    gimbalZ: yaw * 0.1,
    rcsX: pitch * torque,
    rcsY: roll * torque,
    rcsZ: yaw * torque,
  };
}

function clamp01(v: number) {
  return Math.max(0, Math.min(1, v));
}

function stepGame(dt: number) {
  if (!scenario || !state || !pilot || mode !== "fly" || paused) return;
  let guard = 0;
  let acc = dt;
  while (acc > 0 && guard < 60 && mode === "fly") {
    const slice = Math.min(FIXED_DT, acc);
    const cmd = autopilotOn ? pilot.act(state) : { control: manualControl(slice), phase: "manual" };
    phase = cmd.phase;
    lastControl = cmd.control;
    state = stepVehicle(state, cmd.control, { body: BODIES[scenario.bodyId], vehicle: scenario.vehicle }, slice);
    simTime += slice;
    acc -= slice;
    guard += 1;
    const kin = kinematics(state, scenario.vehicle.height);
    if (scenario.catch) {
      const sample = {
        verticalSpeed: kin.bvy,
        horizontalSpeed: Math.hypot(kin.bvx, kin.bvz),
        tiltDeg: deg(kin.tiltRad),
        positionError: Math.hypot(kin.baseX - scenario.targetX, kin.baseZ - scenario.targetZ),
        baseAltitude: kin.baseY,
        crashed: false,
      };
      if (scoreLanding(sample, scenario.tolerances).success) hold += slice;
      else hold = 0;
      if (hold >= 0.45) finishFlight("catch", kin.baseY, false);
      else if (kin.baseY < scenario.targetBaseAlt - 25) finishFlight("missed the chopsticks", kin.baseY, true);
    } else if (kin.baseY <= 0.15 && kin.bvy <= 0.6) {
      finishFlight(kin.bvy < -8 ? "hard impact" : "touchdown", 0, kin.bvy < -8);
    }
  }
}

function updateHud() {
  if (!scenario || !state) return;
  const kin = kinematics(state, scenario.vehicle.height);
  const mass = scenario.vehicle.dryMass + state.propellant;
  const perf = enginePerformance(scenario.vehicle.engine, BODIES[scenario.bodyId], Math.max(0, kin.baseY));
  const throttle = lastControl.throttle >= scenario.vehicle.minThrottle ? lastControl.throttle : 0;
  const thrust = lastControl.engines * throttle * perf.thrust;
  const tw = thrust / Math.max(1, mass * BODIES[scenario.bodyId].g);
  const propPct = (100 * state.propellant) / Math.max(1, scenario.initialPropellant);
  must("#hud-alt").textContent = kin.baseY.toFixed(0);
  must("#hud-vy").textContent = kin.bvy.toFixed(1);
  must("#hud-vh").textContent = Math.hypot(kin.bvx, kin.bvz).toFixed(1);
  must("#hud-tilt").textContent = deg(kin.tiltRad).toFixed(1);
  must("#hud-prop").textContent = `${propPct.toFixed(0)}%`;
  must("#hud-thr").textContent = `${(throttle * 100).toFixed(0)}%`;
  must("#hud-tw").textContent = tw.toFixed(2);
  must("#hud-eng").textContent = `${lastControl.engines} eng`;
  must<HTMLElement>("#prop-bar").style.width = `${Math.max(0, Math.min(100, propPct))}%`;
  must<HTMLElement>("#thr-bar").style.width = `${throttle * 100}%`;
  const label = paused ? "Paused" : autopilotOn ? phase : "manual";
  must("#phase-label").textContent = label;
}

let last = performance.now();
function frame(now: number) {
  const dt = Math.min(0.5, (now - last) / 1000);
  last = now;
  if (mode === "fly" || mode === "done") stepGame(dt);
  if (world && state && scenario && mode !== "setup") {
    world.setFlight(state, lastControl.engines, lastControl.throttle, simTime);
    world.setCamera(cam, dt, false);
    updateHud();
  } else if (world && mode === "setup") {
    const preview = makeScenario(currentSelection());
    world.setFlight(parkedState(preview), 0, 0, now / 1000);
    world.setCamera("orbit", dt, true);
  }
  requestAnimationFrame(frame);
}

window.addEventListener("resize", () => world?.resize());
window.addEventListener("keydown", (event) => {
  keys.add(event.key.toLowerCase());
  if ([" ", "arrowup", "arrowdown"].includes(event.key.toLowerCase())) event.preventDefault();
  if (event.key === "Escape") {
    mode = "setup";
    hudEl.hidden = true;
    resultEl.hidden = true;
    setupEl.hidden = false;
    refreshBrief();
  } else if (event.key.toLowerCase() === "c" && mode !== "setup") {
    cam = cam === "cinematic" ? "chase" : cam === "chase" ? "tower" : cam === "tower" ? "orbit" : "cinematic";
  } else if (event.key.toLowerCase() === "t" && mode === "fly") {
    autopilotOn = !autopilotOn;
  } else if (event.key.toLowerCase() === "p" && mode === "fly") {
    paused = !paused;
  } else if (event.key.toLowerCase() === "r" && scenario) {
    launch(scenario.selection);
  }
});
window.addEventListener("keyup", (event) => keys.delete(event.key.toLowerCase()));

must("#launch").addEventListener("click", () => launch(currentSelection()));
must("#random").addEventListener("click", () => {
  const sites = Object.values(SITES);
  const site = sites[Math.floor(Math.random() * sites.length)];
  vehicleSel.value = Math.random() > 0.5 ? "booster" : "ship";
  siteSel.value = site.id;
  fillPads();
  const pad = site.pads[Math.floor(Math.random() * site.pads.length)];
  padSel.value = pad.id;
  destSel.value = ["earth", "moon", "mars"][Math.floor(Math.random() * 3)];
  autoBox.checked = Math.random() > 0.35;
  refreshBrief();
});
must("#open-credits").addEventListener("click", () => {
  creditsEl.hidden = false;
});
must("#close-credits").addEventListener("click", () => {
  creditsEl.hidden = true;
});
must("#retry").addEventListener("click", () => {
  if (scenario) launch(scenario.selection);
});
must("#result-setup").addEventListener("click", () => {
  mode = "setup";
  hudEl.hidden = true;
  resultEl.hidden = true;
  setupEl.hidden = false;
  refreshBrief();
});
vehicleSel.addEventListener("change", refreshBrief);
siteSel.addEventListener("change", () => {
  fillPads();
});
padSel.addEventListener("change", refreshBrief);
destSel.addEventListener("change", refreshBrief);
autoBox.addEventListener("change", refreshBrief);

fillPads();

const params = new URLSearchParams(location.search);
const parsed = parseSelection(params);
if (parsed.complete && parsed.vehicle && parsed.site && parsed.pad && parsed.dest) {
  vehicleSel.value = parsed.vehicle;
  siteSel.value = parsed.site;
  fillPads();
  if (findPad(SITES[parsed.site], parsed.pad)) padSel.value = parsed.pad;
  destSel.value = parsed.dest;
  autoBox.checked = Boolean(parsed.autopilot);
  launch(currentSelection());
} else {
  refreshBrief();
}

requestAnimationFrame(frame);
