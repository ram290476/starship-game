import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import {
  CHOPSTICK_ALTITUDE_M,
  type BodyId,
} from "../data/constants";
import type { Pad, Site } from "../game/sites";
import { SITES } from "../game/sites";
import { kinematics } from "../physics/kinematics";
import type { State } from "../physics/state";
import type { Scenario } from "../sim/scenario";

export type CamMode = "cinematic" | "chase" | "tower" | "orbit";

export interface WorldView {
  renderer: THREE.WebGLRenderer;
  setFlight(state: State, engines: number, throttle: number, time: number): void;
  setCamera(mode: CamMode, dt: number, orbit?: boolean): void;
  setCaught(caught: boolean): void;
  resize(): void;
  dispose(): void;
}

export function createWorld(host: HTMLElement, scenario: Scenario): WorldView {
  const body = scenario.bodyId;
  const site = SITES[scenario.selection.site];
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  renderer.setSize(host.clientWidth || window.innerWidth, host.clientHeight || window.innerHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = body === "moon" ? 1.2 : body === "mars" ? 1.05 : 1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  host.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const env = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = env;

  const sky = skyColor(body);
  scene.background = new THREE.Color(sky.zenith);
  if (body !== "moon") scene.fog = new THREE.FogExp2(sky.fog, body === "mars" ? 0.00022 : 0.00016);

  const camera = new THREE.PerspectiveCamera(48, 1, 0.3, 20000);
  camera.position.set(80, 40, 80);

  const hemi = new THREE.HemisphereLight(sky.skyLight, sky.groundLight, body === "moon" ? 0.18 : 0.55);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(sky.sun, body === "moon" ? 3.4 : 3.1);
  sun.position.set(180, 260, 80);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.near = 10;
  sun.shadow.camera.far = 900;
  sun.shadow.camera.left = -180;
  sun.shadow.camera.right = 180;
  sun.shadow.camera.top = 180;
  sun.shadow.camera.bottom = -180;
  sun.shadow.bias = -0.0004;
  scene.add(sun);
  scene.add(sun.target);

  const textures = loadTextures();
  if (body !== "moon") scene.add(buildSkyDome(body));
  scene.add(buildTerrain(body, site, textures));
  if (body === "earth" && site.coast) scene.add(buildWater(site.shorelineX));
  scene.add(buildSkyBody(body, textures));
  if (body === "moon") scene.add(buildStars());

  const pads = sceneGroup();
  const arms: THREE.Group[] = [];
  buildSiteScenery(pads, site, body, arms);
  scene.add(pads);

  const vehicle = scenario.vehicle.id === "ship" ? buildShip(env) : buildBooster(env);
  scene.add(vehicle);
  const plumes = buildPlumes(scenario.vehicle.id === "ship" ? 3 : 7);
  for (const plume of plumes) vehicle.add(plume);

  const plumeLight = new THREE.PointLight(0xff7a3c, 0, 80, 2);
  vehicle.add(plumeLight);

  let caught = false;
  let orbitAngle = 0.4;
  const camTarget = new THREE.Vector3();
  const camDesired = new THREE.Vector3();

  const length = scenario.vehicle.height;

  function resize() {
    const w = host.clientWidth || window.innerWidth;
    const h = host.clientHeight || window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
  }

  function placeVehicle(state: State) {
    const kin = kinematics(state, length);
    vehicle.position.set(kin.baseX, Math.max(kin.baseY, scenario.catch ? -50 : 0), kin.baseZ);
    vehicle.quaternion.set(state.qx, state.qy, state.qz, state.qw);
    return kin;
  }

  return {
    renderer,
    resize,
    setCaught(next) {
      caught = next;
    },
    setFlight(state, engines, throttle, time) {
      const kin = placeVehicle(state);
      const lit = engines > 0 && throttle > 0.05;
      plumes.forEach((plume, i) => {
        const on = lit && i < Math.max(1, Math.min(plumes.length, engines));
        plume.visible = on;
        if (!on) return;
        const lenScale = 8 + throttle * (18 + engines * 3);
        plume.scale.set(0.7 + throttle * 0.5, lenScale, 0.7 + throttle * 0.5);
        const mat = plume.material as THREE.ShaderMaterial;
        mat.uniforms.uPower.value = 0.45 + throttle * 0.7;
        mat.uniforms.uTime.value = time;
      });
      plumeLight.intensity = lit ? 8 + throttle * 30 : 0;
      plumeLight.position.set(0, -4 - throttle * 10, 0);

      const open = caught ? 0.05 : 0.7;
      for (const arm of arms) {
        arm.rotation.y += (open * (arm.userData.sign as number) - arm.rotation.y) * 0.08;
      }

      sun.position.set(kin.baseX + 160, kin.baseY + 240, kin.baseZ + 60);
      sun.target.position.set(kin.baseX, Math.max(kin.baseY, 0), kin.baseZ);
      camTarget.set(kin.baseX, kin.baseY + length * 0.42, kin.baseZ);
    },
    setCamera(mode, dt, orbit) {
      const focus = camTarget;
      if (mode === "orbit" || orbit) {
        orbitAngle += dt * 0.18;
        const r = 78 + scenario.vehicle.height * 0.25;
        camDesired.set(focus.x + Math.cos(orbitAngle) * r, focus.y + 18, focus.z + Math.sin(orbitAngle) * r);
      } else if (mode === "tower") {
        camDesired.set(focus.x + 70, 78, focus.z + 46);
      } else if (mode === "chase") {
        const back = new THREE.Vector3(0, 0, 1).applyQuaternion(vehicle.quaternion);
        camDesired.set(focus.x + back.x * 55 + 12, focus.y + 16, focus.z + back.z * 55 + 12);
      } else {
        const alt = Math.max(0, focus.y - length * 0.42);
        if (alt < 640) {
          // Frame both the vehicle and the pad: aim halfway up and back off with altitude.
          const lookY = THREE.MathUtils.clamp((alt + length) * 0.5, 36, 360);
          camTarget.set(scenario.targetX, lookY, scenario.targetZ);
          const back = 150 + (alt + length) * 1.1;
          camDesired.set(scenario.targetX + 78, lookY * 0.42 + 12, scenario.targetZ + back);
        } else {
          camDesired.set(focus.x + 48, focus.y + 16, focus.z + 64);
        }
      }
      const k = 1 - Math.exp(-dt * 2.4);
      camera.position.lerp(camDesired, k);
      camera.lookAt(focus);
      renderer.render(scene, camera);
    },
    dispose() {
      renderer.dispose();
      pmrem.dispose();
      env.dispose();
      renderer.domElement.remove();
    },
  };
}

function sceneGroup(): THREE.Group {
  return new THREE.Group();
}

function skyColor(body: BodyId) {
  if (body === "moon") return { zenith: 0x000000, fog: 0x000000, skyLight: 0xcfd6e6, groundLight: 0x2a241c, sun: 0xffffff };
  if (body === "mars") return { zenith: 0xc56a45, fog: 0xc47858, skyLight: 0xf0b090, groundLight: 0x7a3a28, sun: 0xffd0ae };
  return { zenith: 0x8eb4d4, fog: 0xa9c3d4, skyLight: 0xc5def8, groundLight: 0xc2a37a, sun: 0xfff1d6 };
}

function loadTextures() {
  const loader = new THREE.TextureLoader();
  const tex = (url: string, wrap = false) => {
    const t = loader.load(url);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    if (wrap) {
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
    }
    return t;
  };
  return {
    earth: tex("/textures/earth.jpg"),
    moon: tex("/textures/moon.jpg", true),
    mars: tex("/textures/mars.jpg", true),
  };
}

function buildTerrain(body: BodyId, site: Site, textures: { earth: THREE.Texture; moon: THREE.Texture; mars: THREE.Texture }) {
  const geo = new THREE.PlaneGeometry(8400, 8400, 96, 96);
  geo.rotateX(-Math.PI / 2);
  const pos = geo.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < pos.count; i += 1) {
    const x = pos.getX(i);
    const z = pos.getZ(i);
    let h = 0;
    if (body === "moon") h = ridge(x, z, 18, 0.004) + ridge(x, z, 4, 0.02);
    else if (body === "mars") h = ridge(x, z, 10, 0.003) + ridge(x, z, 2.2, 0.012);
    else h = ridge(x, z, 3.5, 0.0025) + ridge(x, z, 0.8, 0.01);
    if (body === "earth" && site.coast && x > site.shorelineX - 40) h = Math.min(h, (site.shorelineX - x) * 0.02);
    pos.setY(i, h);
  }
  geo.computeVertexNormals();
  let map: THREE.Texture;
  let color = 0xffffff;
  if (body === "moon") {
    textures.moon.repeat.set(6, 6);
    map = textures.moon;
    color = 0xd5d2cc;
  } else if (body === "mars") {
    // USGS Viking MDIM 2.1 crop (not tileable), so mirror it to hide seams.
    textures.mars.wrapS = textures.mars.wrapT = THREE.MirroredRepeatWrapping;
    textures.mars.repeat.set(5, 5);
    map = textures.mars;
    color = 0xe7b09a;
  } else {
    map = earthDetail(site.coast);
    color = 0xffffff;
  }
  const mat = new THREE.MeshStandardMaterial({ map, color, roughness: 0.92, metalness: 0.02 });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.receiveShadow = true;
  return mesh;
}

function buildSkyDome(body: BodyId) {
  const top = new THREE.Color(body === "mars" ? 0x9a4632 : 0x6ea4cc);
  const horizon = new THREE.Color(body === "mars" ? 0xefb08a : 0xe7f1f8);
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    uniforms: { uTop: { value: top }, uHorizon: { value: horizon } },
    vertexShader: `
      varying vec3 vPos;
      void main() {
        vPos = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 vPos;
      uniform vec3 uTop;
      uniform vec3 uHorizon;
      void main() {
        float h = normalize(vPos).y;
        float t = smoothstep(-0.08, 0.55, h);
        gl_FragColor = vec4(mix(uHorizon, uTop, t), 1.0);
      }
    `,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(9000, 28, 18), mat);
  mesh.frustumCulled = false;
  return mesh;
}

function ridge(x: number, z: number, amp: number, freq: number) {
  return amp * Math.sin(x * freq) * Math.cos(z * freq * 0.8) + amp * 0.35 * Math.sin((x + z) * freq * 1.7);
}

function earthDetail(coast: boolean) {
  const c = document.createElement("canvas");
  c.width = 1024;
  c.height = 1024;
  const g = c.getContext("2d");
  if (!g) return new THREE.CanvasTexture(c);
  g.fillStyle = coast ? "#d2b98a" : "#7f8a62";
  g.fillRect(0, 0, 1024, 1024);
  for (let i = 0; i < 420; i += 1) {
    const x = Math.random() * 1024;
    const y = Math.random() * 1024;
    const r = 8 + Math.random() * 36;
    g.fillStyle = Math.random() > 0.55 ? "rgba(92,104,62,0.28)" : "rgba(196,168,112,0.35)";
    g.beginPath();
    g.ellipse(x, y, r, r * (0.45 + Math.random() * 0.5), Math.random() * Math.PI, 0, Math.PI * 2);
    g.fill();
  }
  for (let i = 0; i < 5000; i += 1) {
    g.fillStyle = Math.random() > 0.5 ? "rgba(80,60,30,0.18)" : "rgba(255,248,230,0.08)";
    g.fillRect(Math.random() * 1024, Math.random() * 1024, 2, 2);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(14, 14);
  tex.anisotropy = 8;
  return tex;
}

function buildWater(shorelineX: number) {
  const geo = new THREE.PlaneGeometry(4600, 8600);
  const mat = new THREE.MeshPhysicalMaterial({
    color: 0x1c6e86,
    roughness: 0.08,
    metalness: 0.1,
    transmission: 0.25,
    transparent: true,
    opacity: 0.82,
    clearcoat: 1,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(shorelineX + 2300, -0.35, 0);
  return mesh;
}

function buildSkyBody(body: BodyId, textures: { earth: THREE.Texture; moon: THREE.Texture; mars: THREE.Texture }) {
  const group = new THREE.Group();
  if (body === "earth") {
    const moon = new THREE.Mesh(
      new THREE.SphereGeometry(120, 48, 32),
      new THREE.MeshStandardMaterial({ map: textures.moon, roughness: 1, metalness: 0 }),
    );
    moon.position.set(-1600, 2400, -2800);
    group.add(moon);
  } else if (body === "moon") {
    const earth = new THREE.Mesh(
      new THREE.SphereGeometry(70, 48, 32),
      new THREE.MeshStandardMaterial({ map: textures.earth, roughness: 1, metalness: 0, emissive: 0x223344, emissiveIntensity: 0.15 }),
    );
    earth.position.set(700, 480, -1100);
    group.add(earth);
  } else {
    const sunDisc = new THREE.Mesh(
      new THREE.SphereGeometry(18, 24, 16),
      new THREE.MeshBasicMaterial({ color: 0xffe2c4 }),
    );
    sunDisc.position.set(1100, 700, -900);
    group.add(sunDisc);
  }
  return group;
}

function buildStars() {
  const geo = new THREE.BufferGeometry();
  const pts = new Float32Array(1800 * 3);
  for (let i = 0; i < 1800; i += 1) {
    const r = 4000 + Math.random() * 2000;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    pts[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    pts[i * 3 + 1] = Math.abs(r * Math.cos(phi)) * 0.65 + 200;
    pts[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
  }
  geo.setAttribute("position", new THREE.BufferAttribute(pts, 3));
  return new THREE.Points(geo, new THREE.PointsMaterial({ color: 0xffffff, size: 2.2, sizeAttenuation: true }));
}

function buildSiteScenery(root: THREE.Group, site: Site, body: BodyId, arms: THREE.Group[]) {
  const concrete = new THREE.MeshStandardMaterial({ color: 0x9a968e, roughness: 0.86, metalness: 0.04 });
  const paint = new THREE.MeshStandardMaterial({ color: 0xf2f2f0, roughness: 0.5 });
  const showTowers = body === "earth";
  for (const pad of site.pads) {
    const deck = new THREE.Mesh(new THREE.CylinderGeometry(34, 36, 1.2, 40), concrete);
    deck.position.set(pad.x, 0.6, pad.z);
    deck.receiveShadow = true;
    deck.castShadow = true;
    root.add(deck);
    const ring = new THREE.Mesh(new THREE.RingGeometry(22, 24.5, 40), paint);
    ring.rotation.x = -Math.PI / 2;
    ring.position.set(pad.x, 1.25, pad.z);
    root.add(ring);
    if (showTowers && pad.tower) {
      root.add(buildTower(pad, arms));
    }
  }
  if (body === "earth" && site.tankFarm) {
    root.add(buildTankFarm(site.tankFarm.x, site.tankFarm.z));
  }
  if (body === "earth" && site.buildSite) {
    root.add(buildFactory(site.buildSite.x, site.buildSite.z));
  }
  if (site.fictional && body === "earth") {
    root.add(fictionalSign());
  }
}

function buildTower(pad: Pad, arms: THREE.Group[]) {
  const g = new THREE.Group();
  const TOWER_HEIGHT_M = pad.towerHeight;
  g.position.set(pad.towerX, 0, pad.towerZ);
  // Local -X faces the launch mount, so the chopsticks swing over the pad.
  const dx = pad.x - pad.towerX;
  const dz = pad.z - pad.towerZ;
  const mountDist = Math.hypot(dx, dz) || 26;
  g.rotation.y = Math.atan2(dz, -dx);
  const steel = new THREE.MeshStandardMaterial({ color: 0xb7bcc2, roughness: 0.46, metalness: 0.85 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x6d737a, roughness: 0.5, metalness: 0.7 });
  const cols: Array<[number, number]> = [
    [-6, -6],
    [6, -6],
    [-6, 6],
    [6, 6],
  ];
  for (const [cx, cz] of cols) {
    const col = new THREE.Mesh(new THREE.BoxGeometry(2.2, TOWER_HEIGHT_M, 2.2), steel);
    col.position.set(cx, TOWER_HEIGHT_M / 2, cz);
    col.castShadow = true;
    g.add(col);
  }
  for (let y = 12; y < TOWER_HEIGHT_M; y += 12) {
    for (const horizontal of [true, false]) {
      const beam = new THREE.Mesh(new THREE.BoxGeometry(horizontal ? 14 : 2.2, 0.6, horizontal ? 2.2 : 14), dark);
      beam.position.set(0, y, 0);
      g.add(beam);
    }
  }
  const mount = new THREE.Mesh(new THREE.CylinderGeometry(16, 18, 6, 6), dark);
  mount.position.set(-mountDist, 3, 0);
  g.add(mount);

  const armY = CHOPSTICK_ALTITUDE_M;
  for (const sign of [-1, 1]) {
    const pivot = new THREE.Group();
    pivot.position.set(-4, armY, sign * 7);
    pivot.userData.sign = sign;
    const arm = new THREE.Mesh(new THREE.BoxGeometry(36, 3.4, 4.6), steel);
    arm.position.set(-16, 0, 0);
    arm.castShadow = true;
    pivot.add(arm);
    const rail = new THREE.Mesh(new THREE.BoxGeometry(28, 0.4, 1.2), dark);
    rail.position.set(-14, 1.4, 0);
    pivot.add(rail);
    pivot.rotation.y = sign * 0.7;
    g.add(pivot);
    arms.push(pivot);
  }
  return g;
}

function buildTankFarm(x: number, z: number) {
  const g = new THREE.Group();
  const shell = new THREE.MeshStandardMaterial({ color: 0xe7e4dc, roughness: 0.4, metalness: 0.55 });
  const band = new THREE.MeshStandardMaterial({ color: 0xc45a32, roughness: 0.5, metalness: 0.3 });
  for (let i = 0; i < 8; i += 1) {
    const h = 18 + (i % 3) * 6;
    const tank = new THREE.Mesh(new THREE.CylinderGeometry(6.5, 6.5, h, 20), shell);
    tank.position.set(x - 27 + (i % 4) * 18, h / 2, z - 10 + Math.floor(i / 4) * 20);
    tank.castShadow = true;
    g.add(tank);
    const stripe = new THREE.Mesh(new THREE.CylinderGeometry(6.7, 6.7, 1.2, 20), band);
    stripe.position.set(tank.position.x, h * 0.7, tank.position.z);
    g.add(stripe);
  }
  return g;
}

function buildFactory(x: number, z: number) {
  const g = new THREE.Group();
  const wall = new THREE.MeshStandardMaterial({ color: 0xd9d5cc, roughness: 0.72, metalness: 0.2 });
  const bay = (w: number, h: number, d: number, px: number, pz: number) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), wall);
    m.position.set(x + px, h / 2, z + pz);
    m.castShadow = true;
    m.receiveShadow = true;
    g.add(m);
  };
  bay(70, 90, 50, 0, 0);
  bay(120, 40, 80, 110, 20);
  bay(46, 110, 40, -70, 30);
  return g;
}

function fictionalSign() {
  const c = document.createElement("canvas");
  c.width = 1024;
  c.height = 256;
  const g = c.getContext("2d");
  if (g) {
    g.fillStyle = "#1a120c";
    g.fillRect(0, 0, 1024, 256);
    g.strokeStyle = "#e2b15a";
    g.lineWidth = 10;
    g.strokeRect(12, 12, 1000, 232);
    g.fillStyle = "#f0d7a4";
    g.font = "700 92px sans-serif";
    g.textAlign = "center";
    g.fillText("FICTIONAL SITE", 512, 155);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(90, 22),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true }),
  );
  mesh.position.set(0, 28, -220);
  return mesh;
}

function tileRoughness() {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 512;
  const g = c.getContext("2d");
  if (!g) return new THREE.CanvasTexture(c);
  g.fillStyle = "#b8b8b8";
  g.fillRect(0, 0, 256, 512);
  g.strokeStyle = "#9a9a9a";
  g.lineWidth = 2;
  for (let y = 0; y <= 512; y += 32) {
    g.beginPath();
    g.moveTo(0, y);
    g.lineTo(256, y);
    g.stroke();
  }
  for (let x = 0; x <= 256; x += 32) {
    g.beginPath();
    g.moveTo(x, 0);
    g.lineTo(x, 512);
    g.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 4);
  return tex;
}

function buildShip(env: THREE.Texture) {
  const g = new THREE.Group();
  const rough = tileRoughness();
  const skin = new THREE.MeshPhysicalMaterial({
    color: 0xd7dbdf,
    metalness: 1,
    roughness: 0.22,
    roughnessMap: rough,
    clearcoat: 0.8,
    clearcoatRoughness: 0.28,
    envMap: env,
    envMapIntensity: 1.45,
  });
  const heat = new THREE.MeshStandardMaterial({ color: 0x16181b, roughness: 0.88, metalness: 0.05 });
  const flapMat = new THREE.MeshPhysicalMaterial({
    color: 0xc5c9cd,
    metalness: 1,
    roughness: 0.4,
    clearcoat: 0.3,
    envMap: env,
  });
  const body = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 4.5, 34, 32), skin);
  body.position.y = 19;
  body.castShadow = true;
  g.add(body);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(4.5, 16, 32), skin);
  nose.position.y = 44;
  nose.castShadow = true;
  g.add(nose);
  const skirt = new THREE.Mesh(new THREE.CylinderGeometry(4.7, 4.9, 5, 32), skin);
  skirt.position.y = 2.6;
  g.add(skirt);
  const shield = new THREE.Mesh(new THREE.CylinderGeometry(4.62, 4.62, 30, 32, 1, true, Math.PI * 0.15, Math.PI * 0.7), heat);
  shield.position.y = 22;
  g.add(shield);
  addFlap(g, flapMat, 4.8, 7.5, 0.35, 0, 40, 5.2);
  addFlap(g, flapMat, 4.8, 7.5, 0.35, 0, 40, -5.2);
  addFlap(g, flapMat, 6.5, 10, 0.4, 0, 11, 6.2);
  addFlap(g, flapMat, 6.5, 10, 0.4, 0, 11, -6.2);
  const race = new THREE.Mesh(new THREE.BoxGeometry(0.35, 28, 0.55), heat);
  race.position.set(4.7, 26, 0);
  g.add(race);
  addEngines(g, [
    [1.3, 0],
    [-0.7, 1.2],
    [-0.7, -1.2],
  ], 1.05, 2.3);
  addEngines(g, [
    [3.1, 0],
    [-1.6, 2.7],
    [-1.6, -2.7],
  ], 1.45, 3.1);
  return g;
}

function buildBooster(env: THREE.Texture) {
  const g = new THREE.Group();
  const skin = new THREE.MeshPhysicalMaterial({
    color: 0xd5d9dd,
    metalness: 1,
    roughness: 0.3,
    roughnessMap: tileRoughness(),
    clearcoat: 0.5,
    clearcoatRoughness: 0.4,
    envMap: env,
    envMapIntensity: 1.1,
  });
  const dark = new THREE.MeshStandardMaterial({ color: 0x2a2d31, roughness: 0.6, metalness: 0.4 });
  const body = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 4.5, 68, 28), skin);
  body.position.y = 36;
  body.castShadow = true;
  g.add(body);
  const cap = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 4.5, 3, 28), dark);
  cap.position.y = 70.2;
  g.add(cap);
  for (let i = 0; i < 4; i += 1) {
    const fin = new THREE.Mesh(new THREE.BoxGeometry(7.5, 3.2, 0.45), dark);
    const a = (i / 4) * Math.PI * 2;
    fin.position.set(Math.cos(a) * 7.2, 66, Math.sin(a) * 7.2);
    fin.lookAt(0, 66, 0);
    fin.castShadow = true;
    g.add(fin);
  }
  const pins = [
    [4.9, 68, 0],
    [-4.9, 68, 0],
  ];
  for (const [x, y, z] of pins) {
    const pin = new THREE.Mesh(new THREE.BoxGeometry(1.4, 1.1, 2.2), dark);
    pin.position.set(x, y, z);
    g.add(pin);
  }
  const spots: Array<[number, number]> = [];
  ring(spots, 3, 1.15);
  ring(spots, 10, 2.55);
  ring(spots, 20, 3.95);
  addEngines(g, spots, 0.72, 1.7);
  return g;
}

function ring(out: Array<[number, number]>, n: number, r: number) {
  for (let i = 0; i < n; i += 1) {
    const a = (i / n) * Math.PI * 2;
    out.push([Math.cos(a) * r, Math.sin(a) * r]);
  }
}

function addFlap(g: THREE.Group, mat: THREE.Material, w: number, h: number, t: number, x: number, y: number, z: number) {
  const flap = new THREE.Mesh(new THREE.BoxGeometry(w, h, t), mat);
  flap.position.set(x + Math.sign(z || 1) * 1.5, y, z);
  flap.castShadow = true;
  g.add(flap);
}

function addEngines(g: THREE.Group, spots: Array<[number, number]>, radius: number, length: number) {
  const bell = new THREE.MeshStandardMaterial({ color: 0x8d97a1, metalness: 0.9, roughness: 0.35 });
  const throat = new THREE.MeshStandardMaterial({ color: 0xb56a32, metalness: 0.7, roughness: 0.45, side: THREE.DoubleSide });
  for (const [x, z] of spots) {
    const nozzle = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.45, length, 12, 1, true), bell);
    nozzle.position.set(x, length * 0.35, z);
    g.add(nozzle);
    const cup = new THREE.Mesh(new THREE.CircleGeometry(radius * 0.42, 10), throat);
    cup.rotation.x = Math.PI / 2;
    cup.position.set(x, 0.05, z);
    g.add(cup);
  }
}

function buildPlumes(count: number) {
  const geo = new THREE.CylinderGeometry(0.15, 1, 1, 16, 1, true);
  geo.translate(0, -0.5, 0);
  const meshes: THREE.Mesh[] = [];
  const layout: Array<[number, number]> = [
    [0, 0],
    [1.4, 0],
    [-0.7, 1.2],
    [-0.7, -1.2],
    [2.4, 1.4],
    [2.4, -1.4],
    [-2.2, 0],
  ];
  for (let i = 0; i < count; i += 1) {
    const mat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: { uPower: { value: 1 }, uTime: { value: 0 } },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform float uPower;
        uniform float uTime;
        varying vec2 vUv;
        void main() {
          float spine = exp(-22.0 * pow(vUv.x - 0.5, 2.0));
          float along = pow(1.0 - vUv.y, 1.35);
          float flick = 0.86 + 0.14 * sin(uTime * 47.0 + vUv.y * 24.0);
          vec3 hot = vec3(0.72, 0.9, 1.0);
          vec3 flame = vec3(1.0, 0.42, 0.05);
          vec3 col = mix(hot, flame, smoothstep(0.02, 0.45, vUv.y));
          gl_FragColor = vec4(col * (0.8 + uPower), spine * along * uPower * flick);
        }
      `,
    });
    const mesh = new THREE.Mesh(geo, mat);
    const spot = layout[i] ?? [0, 0];
    mesh.position.set(spot[0], 0.2, spot[1]);
    mesh.visible = false;
    mesh.frustumCulled = false;
    meshes.push(mesh);
  }
  return meshes;
}
