import './style.css';
import { createScene, renderFrame } from './render/scene';
import { LandingSimulator } from './game/simulator';
import { mountUi } from './ui/screens';
import { parseQueryParams, resolveScenario } from './game/params';
import type { ScenarioConfig } from './types';

let sim: LandingSimulator | null = null;
let sceneBundle: ReturnType<typeof createScene> | null = null;
let playing = false;
let config: ScenarioConfig;

const canvas = document.getElementById('game-canvas') as HTMLCanvasElement;
const uiRoot = document.getElementById('ui-root') as HTMLElement;
const ui = mountUi(uiRoot);

function startScenario(cfg: ScenarioConfig) {
  config = cfg;
  playing = true;
  sim = new LandingSimulator(cfg);
  if (sceneBundle) {
    sceneBundle.renderer.dispose();
  }
  sceneBundle = createScene(canvas, cfg.destination, cfg.site, cfg.vehicle);
  const params = new URLSearchParams({
    vehicle: cfg.vehicle,
    site: cfg.site,
    pad: cfg.pad,
    dest: cfg.destination,
    autopilot: cfg.autopilot ? '1' : '0',
  });
  history.replaceState({}, '', `?${params}`);
}

function backToSetup() {
  playing = false;
  sim = null;
  openSetup();
}

function openSetup() {
  const partial = parseQueryParams(window.location.search);
  config = resolveScenario(partial);
  ui.showSetup(config, (c) => {
    startScenario(c);
  });
}

document.addEventListener('ui:credits', () => {
  ui.showCredits(() => openSetup());
});

const keys = new Set<string>();

window.addEventListener('keydown', (e) => {
  keys.add(e.key.toLowerCase());
  if (e.key === 'p' || e.key === 'P') {
    if (sim) {
      config.autopilot = !config.autopilot;
      sim.config.autopilot = config.autopilot;
    }
  }
  if (e.key === 'Escape') {
    backToSetup();
  }
});
window.addEventListener('keyup', (e) => keys.delete(e.key.toLowerCase()));

function applyManualInput() {
  if (!sim || config.autopilot) return;
  const m = sim.manual;
  if (keys.has('w')) m.throttle = Math.min(1, m.throttle + 0.02);
  if (keys.has('s')) m.throttle = Math.max(0, m.throttle - 0.02);
  if (keys.has('a')) m.gimbalPitch -= 0.008;
  if (keys.has('d')) m.gimbalPitch += 0.008;
  if (keys.has('q')) m.rcsPitch = -1;
  else if (keys.has('e')) m.rcsPitch = 1;
  else m.rcsPitch *= 0.9;
  if (keys.has('z')) m.rcsRoll = -1;
  else if (keys.has('c')) m.rcsRoll = 1;
  else m.rcsRoll *= 0.9;
}

function loop() {
  requestAnimationFrame(loop);
  if (playing && sim && sceneBundle) {
    applyManualInput();
    sim.tick();
    const hud = sim.getHud();
    ui.showHud(
      {
        alt: `${hud.alt.toFixed(0)} m`,
        vVert: `${hud.vVert.toFixed(1)} m/s`,
        vHoriz: `${hud.vHoriz.toFixed(1)} m/s`,
        tilt: `${hud.tilt.toFixed(1)}°`,
        prop: `${hud.propPct.toFixed(0)}%`,
        throttle: `${(hud.throttle * 100).toFixed(0)}%`,
        tw: hud.tw.toFixed(2),
      },
      config.autopilot,
    );
    const throttle = hud.throttle;
    sceneBundle.updateVehicle({
      x: sim.state.position.x,
      y: sim.state.position.y,
      z: sim.state.position.z,
      pitch: sim.state.pitch,
      roll: sim.state.roll,
      throttle,
    });
    renderFrame(sceneBundle);
    if (sim.landingResult) {
      playing = false;
      const result = sim.landingResult;
      ui.showResult(result, backToSetup);
      sim = null;
    }
  }
  sceneBundle?.resize();
}

window.addEventListener('resize', () => sceneBundle?.resize());

const autoStart = parseQueryParams(window.location.search);
if (autoStart.vehicle && autoStart.site && autoStart.destination) {
  config = resolveScenario(autoStart);
  startScenario(config);
} else {
  openSetup();
}

loop();