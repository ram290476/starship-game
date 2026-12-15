import * as THREE from 'three';
import type { BodyId, SiteId, VehicleId } from '../types';
import { BOOSTER, STARSHIP, PLUME_LENGTH_M } from '../physics/constants';
import { SITES } from '../data/locations';

export interface SceneBundle {
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  renderer: THREE.WebGLRenderer;
  vehicle: THREE.Group;
  plume: THREE.Mesh;
  updateVehicle: (pose: {
    x: number;
    y: number;
    z: number;
    pitch: number;
    roll: number;
    throttle: number;
  }) => void;
  resize: () => void;
}

function stainlessMaterial(): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    color: 0xb8c4ce,
    metalness: 0.85,
    roughness: 0.35,
  });
}

function buildStarshipMesh(): THREE.Group {
  const g = new THREE.Group();
  const mat = stainlessMaterial();
  const body = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 4.5, 45, 24), mat);
  body.position.y = 22.5;
  g.add(body);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(4.5, 12, 24), mat);
  nose.position.y = 51;
  g.add(nose);
  const flapMat = new THREE.MeshStandardMaterial({ color: 0x333333, metalness: 0.6, roughness: 0.5 });
  for (const side of [-1, 1]) {
    const flap = new THREE.Mesh(new THREE.BoxGeometry(0.3, 8, 5), flapMat);
    flap.position.set(side * 5, 15, 0);
    g.add(flap);
  }
  const engine = new THREE.Mesh(new THREE.CylinderGeometry(2.5, 3.5, 4, 16), mat);
  engine.position.y = 2;
  g.add(engine);
  return g;
}

function buildBoosterMesh(): THREE.Group {
  const g = new THREE.Group();
  const mat = stainlessMaterial();
  const body = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 4.5, 65, 24), mat);
  body.position.y = 32.5;
  g.add(body);
  const grid = new THREE.Mesh(new THREE.CylinderGeometry(5, 5, 1.5, 4), mat);
  grid.position.y = 3;
  grid.rotation.y = Math.PI / 4;
  g.add(grid);
  return g;
}

function skyForBody(body: BodyId, scene: THREE.Scene): void {
  const colors: Record<BodyId, number> = {
    earth: 0x87ceeb,
    moon: 0x080810,
    mars: 0xc46c3a,
  };
  scene.background = new THREE.Color(colors[body]);
  scene.fog = body === 'moon' ? null : new THREE.Fog(colors[body], 400, 8000);

  const light = new THREE.DirectionalLight(0xffffff, body === 'moon' ? 1.4 : 1.1);
  light.position.set(200, 400, 100);
  scene.add(light);
  scene.add(new THREE.AmbientLight(0x404050, body === 'moon' ? 0.25 : 0.45));
  if (body === 'moon') {
    const moon = new THREE.Mesh(
      new THREE.SphereGeometry(80, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0xdddddd }),
    );
    moon.position.set(-300, 500, -400);
    scene.add(moon);
  }
}

function terrainForBody(body: BodyId): THREE.Mesh {
  const geo = new THREE.PlaneGeometry(4000, 4000, 64, 64);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const h =
      body === 'moon'
        ? Math.sin(x * 0.02) * Math.cos(y * 0.02) * 8
        : body === 'mars'
          ? Math.sin(x * 0.008) * 15 + Math.random() * 2
          : Math.sin(x * 0.005) * 6 + Math.cos(y * 0.007) * 4;
    pos.setZ(i, h);
  }
  geo.computeVertexNormals();
  const color = body === 'moon' ? 0x888888 : body === 'mars' ? 0xa0522d : 0x3d6b35;
  const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.95, metalness: 0.05 });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.rotation.x = -Math.PI / 2;
  return mesh;
}

function addStarbaseDetails(scene: THREE.Group): void {
  const tankMat = new THREE.MeshStandardMaterial({ color: 0xcccccc, metalness: 0.5, roughness: 0.6 });
  for (let i = 0; i < 6; i++) {
    const tank = new THREE.Mesh(new THREE.CylinderGeometry(6, 6, 18, 12), tankMat);
    tank.position.set(-200 + i * 28, 9, -250);
    scene.add(tank);
  }
  const towerMat = new THREE.MeshStandardMaterial({ color: 0xffaa00, metalness: 0.7, roughness: 0.4 });
  const leg1 = new THREE.Mesh(new THREE.BoxGeometry(3, 120, 3), towerMat);
  leg1.position.set(-8, 60, 8);
  const leg2 = leg1.clone();
  leg2.position.set(8, 60, -8);
  const chopL = new THREE.Mesh(new THREE.BoxGeometry(25, 2, 3), towerMat);
  chopL.position.set(0, 90, 12);
  const chopR = chopL.clone();
  chopR.position.z = -12;
  scene.add(leg1, leg2, chopL, chopR);
  const build = new THREE.Mesh(
    new THREE.BoxGeometry(80, 25, 50),
    new THREE.MeshStandardMaterial({ color: 0x555555 }),
  );
  build.position.set(150, 12.5, 200);
  scene.add(build);
}

export function createScene(
  canvas: HTMLCanvasElement,
  body: BodyId,
  site: SiteId,
  vehicle: VehicleId,
): SceneBundle {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  const scene = new THREE.Scene();
  skyForBody(body, scene);

  const terrain = terrainForBody(body);
  terrain.receiveShadow = true;
  scene.add(terrain);

  const siteRoot = new THREE.Group();
  if (site === 'starbase') {
    addStarbaseDetails(siteRoot);
  } else if (site === 'illinois') {
    const label = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 10),
      new THREE.MeshBasicMaterial({ color: 0xff3333 }),
    );
    label.rotation.x = -Math.PI / 2;
    label.position.set(0, 1, -200);
    siteRoot.add(label);
  }
  scene.add(siteRoot);

  const pad = SITES[site].pads[0];
  const padMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(25, 25, 1, 32),
    new THREE.MeshStandardMaterial({ color: 0x444444 }),
  );
  padMesh.position.set(pad.x, 0.5, pad.z);
  scene.add(padMesh);

  const vehicleGroup = vehicle === 'booster' ? buildBoosterMesh() : buildStarshipMesh();
  scene.add(vehicleGroup);

  const plumeMat = new THREE.MeshBasicMaterial({
    color: 0xffaa44,
    transparent: true,
    opacity: 0.75,
  });
  const plume = new THREE.Mesh(new THREE.ConeGeometry(3, PLUME_LENGTH_M, 12), plumeMat);
  plume.rotation.x = Math.PI;
  plume.visible = false;
  vehicleGroup.add(plume);

  const camera = new THREE.PerspectiveCamera(55, 1, 1, 20000);
  camera.position.set(-80, 60, 120);

  const len = vehicle === 'booster' ? BOOSTER.lengthM : STARSHIP.lengthM;

  function updateVehicle(pose: {
    x: number;
    y: number;
    z: number;
    pitch: number;
    roll: number;
    throttle: number;
  }) {
    vehicleGroup.position.set(pose.x, pose.y, pose.z);
    vehicleGroup.rotation.order = 'YXZ';
    vehicleGroup.rotation.y = Math.atan2(pose.x, pose.z);
    vehicleGroup.rotation.x = pose.pitch;
    vehicleGroup.rotation.z = pose.roll;
    plume.visible = pose.throttle > 0.35;
    plume.scale.set(1 + pose.throttle * 0.5, 0.5 + pose.throttle * 1.2, 1 + pose.throttle * 0.5);
    plume.position.y = 1;

    camera.position.lerp(
      new THREE.Vector3(pose.x - 90, pose.y + 50 + len * 0.3, pose.z + 130),
      0.08,
    );
    camera.lookAt(pose.x, pose.y + len * 0.4, pose.z);
  }

  function resize() {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }

  resize();

  const origRender = () => renderer.render(scene, camera);
  const bundle: SceneBundle = {
    scene,
    camera,
    renderer,
    vehicle: vehicleGroup,
    plume,
    updateVehicle,
    resize,
  };
  void origRender;
  return bundle;
}

export function renderFrame(bundle: SceneBundle): void {
  bundle.renderer.render(bundle.scene, bundle.camera);
}