import { Color, DynamicDrawUsage, InstancedMesh, MeshStandardMaterial } from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { createStage, ease, frameRight, readColor } from './stage';

const PLATES = 12; // per core
const GAP = 1.16;
const RISE = 0.31;

/** One column per processor core. Its plates light up with the load of that core. State: `loads` (percent). */
export function createScene(host) {
  let loads = [];
  let shown = [];
  let columns = 1;
  let mesh = null;
  let colors = {};
  let distanceNow = 40;
  const color = new Color();
  const stage = createStage(host, { draw, recolor });
  const { scene, camera, rim, size } = stage;

  function recolor() {
    colors = { off: readColor('--block'), low: readColor('--cool'), high: readColor('--hot') };
    rim.color.copy(colors.low);
  }

  function build(count) {
    if (mesh) {
      scene.remove(mesh);
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
    columns = Math.ceil(Math.sqrt(count * 1.5));
    mesh = new InstancedMesh(new RoundedBoxGeometry(0.9, 0.2, 0.9, 1, 0.05), new MeshStandardMaterial({ roughness: 0.3, metalness: 0.1 }), count * PLATES);
    mesh.instanceMatrix.setUsage(DynamicDrawUsage);
    mesh.frustumCulled = false;
    mesh.setColorAt(0, color);
    scene.add(mesh);
    shown = new Array(count).fill(0);
  }

  function draw({ time, dt, pointer }) {
    if (!mesh) return false;
    let furthest = 0;
    const rows = Math.ceil(loads.length / columns);
    const matrix = mesh.instanceMatrix.array;
    loads.forEach((load, core) => {
      const rest = load - shown[core];
      shown[core] += rest * ease(rest > 0 ? 7 : 3, dt); // up fast, down slowly, like a level meter
      furthest = Math.max(furthest, Math.abs(rest));
      const lit = (shown[core] / 100) * PLATES;
      const x = ((core % columns) - (columns - 1) / 2) * GAP;
      const z = (Math.floor(core / columns) - (rows - 1) / 2) * GAP;
      for (let plate = 0; plate < PLATES; plate += 1) {
        const on = Math.max(0, Math.min(1, lit - plate));
        const index = core * PLATES + plate;
        const at = index * 16;
        const width = 0.34 + on * 0.62;
        matrix[at] = width;
        matrix[at + 5] = 0.7 + on * 0.3;
        matrix[at + 10] = width;
        matrix[at + 12] = x;
        matrix[at + 13] = (plate - PLATES / 2) * RISE + Math.sin(time * 1.4 + core) * 0.02 * on;
        matrix[at + 14] = z;
        matrix[at + 15] = 1;
        color.copy(colors.low).lerp(colors.high, Math.max(0, (plate / (PLATES - 1) - 0.45) / 0.55));
        wash(index, on);
      }
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.instanceColor.needsUpdate = true;

    const distance = frameRight(camera, size, columns * GAP * 1.4, 9.4);
    distanceNow += (distance - distanceNow) * ease(2.4, dt);
    const yaw = 0.6 + Math.sin(time * 0.14) * 0.16 + pointer.x * 0.16;
    const pitch = 0.46 - pointer.y * 0.07;
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(distanceNow);
    camera.lookAt(0, -0.35, 0);
    return furthest > 0.4 || Math.abs(distance - distanceNow) > 0.05;
  }

  function wash(index, on) {
    const paint = mesh.instanceColor.array;
    paint[index * 3] = colors.off.r + (color.r - colors.off.r) * on;
    paint[index * 3 + 1] = colors.off.g + (color.g - colors.off.g) * on;
    paint[index * 3 + 2] = colors.off.b + (color.b - colors.off.b) * on;
  }

  recolor();
  return {
    update(next) {
      loads = next.loads || [];
      if (loads.length && loads.length !== shown.length) build(loads.length);
      stage.wake();
    },
    dispose: stage.dispose,
  };
}
