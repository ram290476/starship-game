import type { LandingResult, ScenarioConfig } from '../types';
import { DESTINATIONS, SITES } from '../data/locations';

export type Screen = 'setup' | 'playing' | 'result' | 'credits';

export function mountUi(root: HTMLElement): {
  showSetup: (cfg: ScenarioConfig, onStart: (c: ScenarioConfig) => void) => void;
  showHud: (hud: Record<string, string>, autopilot: boolean) => void;
  showResult: (r: LandingResult, onRetry: () => void) => void;
  showCredits: (onBack: () => void) => void;
  hideOverlays: () => void;
} {
  root.innerHTML = '';

  const overlay = document.createElement('div');
  overlay.className = 'overlay';
  const hud = document.createElement('div');
  hud.className = 'hud hidden';
  root.append(overlay, hud);

  function showSetup(cfg: ScenarioConfig, onStart: (c: ScenarioConfig) => void) {
    overlay.classList.remove('hidden');
    hud.classList.add('hidden');
    const working = { ...cfg };
    overlay.innerHTML = `
      <div class="panel">
        <h1>Starship Landing Simulator</h1>
        <p class="subtitle">Candidate B — Three.js + fixed-step physics</p>
        <form id="setup-form">
          <label>Vehicle
            <select name="vehicle">
              <option value="starship" ${working.vehicle === 'starship' ? 'selected' : ''}>Starship</option>
              <option value="booster" ${working.vehicle === 'booster' ? 'selected' : ''}>Super Heavy</option>
            </select>
          </label>
          <label>Launch site
            <select name="site">
              ${(Object.keys(SITES) as (keyof typeof SITES)[])
                .map(
                  (id) =>
                    `<option value="${id}" ${working.site === id ? 'selected' : ''}>${SITES[id].name}${SITES[id].fictional ? ' (Fictional)' : ''}</option>`,
                )
                .join('')}
            </select>
          </label>
          <label>Pad <select name="pad" id="pad-select"></select></label>
          <label>Destination
            <select name="destination">
              ${DESTINATIONS.map(
                (d) =>
                  `<option value="${d.id}" ${working.destination === d.id ? 'selected' : ''}>${d.label}</option>`,
              ).join('')}
            </select>
          </label>
          <label class="checkbox"><input type="checkbox" name="autopilot" ${working.autopilot ? 'checked' : ''}/> Autopilot</label>
          <div class="btn-row">
            <button type="submit">Launch scenario</button>
            <button type="button" id="btn-random">Randomize</button>
            <button type="button" id="btn-credits">Credits</button>
          </div>
        </form>
        <details class="controls-help">
          <summary>Manual controls</summary>
          <ul>
            <li><kbd>W</kbd>/<kbd>S</kbd> — throttle up/down</li>
            <li><kbd>A</kbd>/<kbd>D</kbd> — gimbal</li>
            <li><kbd>Q</kbd>/<kbd>E</kbd> — RCS pitch</li>
            <li><kbd>Z</kbd>/<kbd>C</kbd> — RCS roll</li>
            <li><kbd>P</kbd> — toggle autopilot</li>
            <li><kbd>Esc</kbd> — pause / setup</li>
          </ul>
        </details>
      </div>
    `;

    const form = overlay.querySelector('#setup-form') as HTMLFormElement;
    const padSelect = overlay.querySelector('#pad-select') as HTMLSelectElement;

    function refillPads(siteId: string) {
      const site = SITES[siteId as keyof typeof SITES];
      padSelect.innerHTML = site.pads
        .map((p) => `<option value="${p.id}">${p.label}${p.hasTowerCatch ? ' (tower catch)' : ''}</option>`)
        .join('');
      padSelect.value = working.pad;
    }
    refillPads(working.site);
    const siteSelect = form.elements.namedItem('site') as HTMLSelectElement;
    siteSelect.addEventListener('change', () => refillPads(siteSelect.value));

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const next: ScenarioConfig = {
        vehicle: fd.get('vehicle') as ScenarioConfig['vehicle'],
        site: fd.get('site') as ScenarioConfig['site'],
        pad: fd.get('pad') as string,
        destination: fd.get('destination') as ScenarioConfig['destination'],
        autopilot: fd.has('autopilot'),
      };
      onStart(next);
    });
    overlay.querySelector('#btn-random')?.addEventListener('click', () => {
      import('../game/params').then(({ randomScenario }) => onStart(randomScenario()));
    });
    overlay.querySelector('#btn-credits')?.addEventListener('click', () => {
      document.dispatchEvent(new CustomEvent('ui:credits'));
    });
  }

  function showHud(values: Record<string, string>, autopilot: boolean) {
    overlay.classList.add('hidden');
    hud.classList.remove('hidden');
    hud.innerHTML = `
      <div class="hud-row">
        <span>ALT ${values.alt}</span>
        <span>Vv ${values.vVert}</span>
        <span>Vh ${values.vHoriz}</span>
        <span>Tilt ${values.tilt}</span>
        <span>Prop ${values.prop}</span>
        <span>THR ${values.throttle}</span>
        <span>T/W ${values.tw}</span>
        <span class="mode">${autopilot ? 'AUTOPILOT' : 'MANUAL'}</span>
      </div>
    `;
  }

  function showResult(r: LandingResult, onRetry: () => void) {
    overlay.classList.remove('hidden');
    overlay.innerHTML = `
      <div class="panel result ${r.success ? 'success' : 'fail'}">
        <h2>${r.success ? 'Landing success' : 'Landing failed'}</h2>
        <p>Score: <strong>${r.score}</strong></p>
        <ul>${r.reasons.map((x) => `<li>${x}</li>`).join('')}</ul>
        <button id="retry">Back to setup</button>
      </div>
    `;
    overlay.querySelector('#retry')?.addEventListener('click', onRetry);
  }

  function showCredits(onBack: () => void) {
    overlay.classList.remove('hidden');
    overlay.innerHTML = `
      <div class="panel credits">
        <h2>Credits &amp; attribution</h2>
        <p>NASA planetary fact sheets (public domain) — gravity and body facts.</p>
        <p>SpaceX official Flickr (CC BY-NC 2.0) — reference imagery; not redistributed in-repo beyond attribution links. See ASSETS.md.</p>
        <p>Vehicle mesh: procedural low-poly stainless geometry (game art).</p>
        <p>Illinois site labeled <strong>Fictional</strong>; public 10-pad plans refer to Starbase Louisiana, not Illinois.</p>
        <p>SpaceX reference video (link only): <a href="https://www.youtube.com/@SpaceX" target="_blank" rel="noopener">YouTube @SpaceX</a></p>
        <button id="back-credits">Back</button>
      </div>
    `;
    overlay.querySelector('#back-credits')?.addEventListener('click', onBack);
  }

  function hideOverlays() {
    overlay.classList.add('hidden');
  }

  return { showSetup, showHud, showResult, showCredits, hideOverlays };
}