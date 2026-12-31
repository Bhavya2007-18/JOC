import {
  AdditiveBlending, BufferGeometry, Color, Float32BufferAttribute, Group, IcosahedronGeometry, InstancedMesh, LineBasicMaterial,
  LineSegments, Mesh, MeshStandardMaterial, NormalBlending, Vector3,
} from 'three';
import { createStage, ease, frameRight, readColor } from './stage';

const LIMIT = 600;
const PULSES = 18;
const GOLDEN = Math.PI * (3 - Math.sqrt(5));

/** This PC in the middle, one thread per open connection. State: `count`, `flagged` [{ id }], `checks`. */
export function createScene(host) {
  let state = { count: 0, flagged: [], checks: 0 };
  let colors = {};
  let points = [];
  let flags = [];
  let sweep = 2; // -1 to 1 while a check passes over the sphere
  let distanceNow = 26;
  const stage = createStage(host, { draw, recolor });
  const { scene, camera, rim, size } = stage;
  const globe = new Group();
  scene.add(globe);

  const hub = new Mesh(new IcosahedronGeometry(0.42, 1), new MeshStandardMaterial({ roughness: 0.25, metalness: 0.2, flatShading: true }));
  const dots = new InstancedMesh(new IcosahedronGeometry(0.036, 1), new MeshStandardMaterial({ roughness: 0.5 }), LIMIT);
  const pulses = new InstancedMesh(new IcosahedronGeometry(0.045, 1), new MeshStandardMaterial({ roughness: 0.4 }), PULSES);
  const marks = new InstancedMesh(new IcosahedronGeometry(0.13, 2), new MeshStandardMaterial({ roughness: 0.3 }), 12);
  [dots, pulses, marks].forEach((mesh) => {
    mesh.frustumCulled = false;
    mesh.setColorAt(0, new Color());
  });
  const threads = new LineSegments(new BufferGeometry(), new LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.55, depthWrite: false }));
  threads.frustumCulled = false;
  globe.add(hub, threads, dots, pulses, marks);
  const spot = new Vector3();
  const color = new Color();

  function put(mesh, index, position, scale) {
    const m = mesh.instanceMatrix.array;
    const at = index * 16;
    m[at] = scale;
    m[at + 5] = scale;
    m[at + 10] = scale;
    m[at + 12] = position.x;
    m[at + 13] = position.y;
    m[at + 14] = position.z;
    m[at + 15] = 1;
  }

  function recolor() {
    colors = { dot: readColor('--block-2'), cool: readColor('--cool'), hot: readColor('--hot'), line: readColor('--block-1'), panel: readColor('--panel') };
    rim.color.copy(state.flagged.length ? colors.hot : colors.cool);
    hub.material.color.copy(colors.cool);
    threads.material.blending = document.documentElement.dataset.theme === 'light' ? NormalBlending : AdditiveBlending;
    for (let i = 0; i < PULSES; i += 1) pulses.setColorAt(i, colors.cool);
    for (let i = 0; i < 12; i += 1) marks.setColorAt(i, colors.hot);
    pulses.instanceColor.needsUpdate = true;
    marks.instanceColor.needsUpdate = true;
    build();
  }

  function build() {
    const count = Math.min(LIMIT, state.count);
    points = Array.from({ length: count }, (_, i) => {
      const y = 1 - (2 * (i + 0.5)) / count;
      const radius = Math.sqrt(1 - y * y);
      const reach = 2.05 + ((i * 7919) % 100) / 180;
      return new Vector3(Math.cos(i * GOLDEN) * radius, y, Math.sin(i * GOLDEN) * radius).multiplyScalar(reach);
    });
    // Unfamiliar apps sit on the side that faces the viewer first.
    flags = state.flagged.slice(0, 12).map((item, i) => ({
      id: item.id,
      at: new Vector3(Math.sin(0.3 + i * 0.9), 0.55 - (i % 4) * 0.42, Math.cos(0.3 + i * 0.9)).normalize().multiplyScalar(2.75),
    }));
    const position = [];
    const tint = [];
    [...points.map((end) => [end, colors.line]), ...flags.map(({ at }) => [at, colors.hot])].forEach(([end, shade]) => {
      position.push(0, 0, 0, end.x, end.y, end.z);
      const from = threads.material.blending === AdditiveBlending ? [0, 0, 0] : colors.panel.toArray();
      tint.push(...from, shade.r, shade.g, shade.b);
    });
    threads.geometry.setAttribute('position', new Float32BufferAttribute(position, 3));
    threads.geometry.setAttribute('color', new Float32BufferAttribute(tint, 3));
    dots.count = points.length;
    marks.count = flags.length;
    pulses.count = points.length ? PULSES : 0;
  }

  function draw({ time, dt, pointer }) {
    if (sweep < 1.6) sweep += Math.min(dt, 1) * 1.3;
    points.forEach((at, i) => {
      const glow = Math.max(0, 1 - Math.abs(at.y / 2.6 + sweep) * 5);
      put(dots, i, at, 1 + glow * 1.6);
      dots.setColorAt(i, color.copy(colors.dot).lerp(colors.cool, glow));
    });
    for (let i = 0; i < pulses.count; i += 1) {
      const trip = time * 0.32 + i / PULSES;
      const path = points[(Math.floor(trip) * 53 + i * 131) % points.length];
      const along = trip % 1;
      put(pulses, i, spot.copy(path).multiplyScalar(i % 2 ? along : 1 - along), Math.sin(along * Math.PI));
    }
    flags.forEach(({ at }, i) => put(marks, i, at, 1 + Math.sin(time * 2.4 + i) * 0.16));
    [dots, pulses, marks].forEach((mesh) => { mesh.instanceMatrix.needsUpdate = true; });
    dots.instanceColor.needsUpdate = true;
    hub.rotation.set(time * 0.2, time * 0.3, 0);
    globe.rotation.y = Math.sin(time * 0.12) * 0.5 + pointer.x * 0.25;
    globe.rotation.x = 0.16 + pointer.y * 0.12;

    const distance = frameRight(camera, size, 6.6, 6.2);
    distanceNow += (distance - distanceNow) * ease(2.4, dt);
    camera.position.set(0, 0, distanceNow);
    camera.lookAt(0, 0, 0);
    camera.updateMatrixWorld();
    globe.updateMatrixWorld();
    flags.forEach(({ id, at }) => {
      const element = host.querySelector(`[data-label="${CSS.escape(id)}"]`);
      if (!element) return;
      spot.copy(at).applyMatrix4(globe.matrixWorld);
      const behind = spot.z < -0.4;
      spot.project(camera);
      element.style.transform = `translate(${((spot.x + 1) / 2) * size.width}px, ${((1 - spot.y) / 2) * size.height - 16}px) translate(-50%, -100%)`;
      element.style.opacity = behind ? 0.25 : 1;
    });
    return sweep < 1.6 || Math.abs(distance - distanceNow) > 0.05;
  }

  recolor();
  return {
    update(next) {
      if (next.checks > state.checks && state.checks > 0) sweep = -1.3;
      const rebuild = next.count !== state.count || next.flagged?.map((item) => item.id).join() !== state.flagged.map((item) => item.id).join();
      state = { ...state, ...next };
      if (rebuild) recolor();
      stage.wake();
    },
    dispose: stage.dispose,
  };
}
