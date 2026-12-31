import {
  CanvasTexture, Color, DynamicDrawUsage, InstancedMesh, Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, Vector3,
} from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { BLOCKS, shareBlocks } from '../lib/story';
import { createStage, ease, frameRight, readColor } from './stage';

const PITCH = 0.34;
const SIDE = 10;
const TOWER_SIDE = 5;
const TOWER_STEP = TOWER_SIDE * PITCH + 0.62;

/** How the camera looks at each arrangement. */
const VIEWS = {
  tank: { yaw: 0.62, pitch: 0.34, width: 5.5, height: 5.6, lookY: 0 },
  close: { yaw: 0.26, pitch: 0.12, width: 4.9, height: 5.2, lookY: -0.15 },
  towers: { yaw: 0.3, pitch: 0.24, width: 12, height: 7.2, lookY: 0 }, // sized to its towers in layout()
  lift: { yaw: 0.95, pitch: 0.26, width: 5.6, height: 6.4, lookY: 0.45 },
};

const hash = (index) => {
  const value = Math.sin(index * 127.1) * 43758.5453;
  return value - Math.floor(value);
};

function shadowTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const context = canvas.getContext('2d');
  const gradient = context.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, 'rgba(0,0,0,0.75)');
  gradient.addColorStop(1, 'rgba(0,0,0,0)');
  context.fillStyle = gradient;
  context.fillRect(0, 0, 128, 128);
  return new CanvasTexture(canvas);
}

/**
 * A thousand blocks: all of the memory, processor or drive. Solid ones are in use,
 * dots are free.
 *
 * State: `groups` [{ id, share }] from the largest app down, `used` (percent),
 * `view` (tank, close, towers, lift), `paint` (level, groups, fix), `hot`,
 * `marked` (blocks that can be won back), `energy` (0-1, processor load),
 * `focus` (group id) and `scanning`.
 */
export function createScene(host) {
  let state = { groups: [], used: 0, view: 'tank', paint: 'level', hot: false, marked: 0, energy: 0, focus: null, scanning: false };
  let colors = {};
  let labels = [];

  const now = new Float32Array(BLOCKS * 4); // x, y, z, size
  const goal = new Float32Array(BLOCKS * 4);
  const tint = new Float32Array(BLOCKS * 3);
  const tintGoal = new Float32Array(BLOCKS * 3);
  const isFree = new Uint8Array(BLOCKS);
  const isMarked = new Uint8Array(BLOCKS);
  const random = Float32Array.from({ length: BLOCKS }, (_, index) => hash(index + 1));

  const stage = createStage(host, { draw, recolor });
  const { scene, camera, rim, size } = stage;
  const material = new MeshStandardMaterial({ roughness: 0.34, metalness: 0.08 });
  const mesh = new InstancedMesh(new RoundedBoxGeometry(0.3, 0.3, 0.3, 1, 0.045), material, BLOCKS);
  mesh.instanceMatrix.setUsage(DynamicDrawUsage);
  mesh.frustumCulled = false;
  mesh.setColorAt(0, new Color());
  const shadow = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial({ map: shadowTexture(), transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = (-SIDE / 2) * PITCH - 0.12;
  scene.add(mesh, shadow);

  const eye = { ...VIEWS.tank, distance: 30 };
  const point = new Vector3();
  const color = new Color();
  const wave = new Color();

  function recolor() {
    colors = {
      base: readColor('--block'), alt: [readColor('--block-1'), readColor('--block-2'), readColor('--block-3')],
      hot: readColor('--hot'), cool: readColor('--cool'), free: readColor('--block-free'),
    };
    rim.color.copy(state.hot ? colors.hot : colors.cool);
    shadow.material.opacity = document.documentElement.dataset.theme === 'light' ? 0.3 : 0.9;
    layout();
  }

  function layout() {
    const { groups, view, paint, hot, marked, focus } = state;
    const counts = shareBlocks(state.used, groups);
    const usedCount = counts.reduce((sum, item) => sum + item.count, 0);
    const towers = view === 'towers';
    // From the ground up: Windows and the rest first, the largest app on top, free space above it.
    const order = [...counts].reverse();
    const columns = [...counts, { id: 'free', count: BLOCKS - usedCount }].filter((item) => item.count > 0);
    const left = ((columns.length - 1) / 2) * TOWER_STEP;
    labels = [];
    if (towers) {
      const tallest = Math.ceil(Math.max(...columns.map((item) => item.count)) / TOWER_SIDE ** 2) * PITCH;
      VIEWS.towers.width = columns.length * TOWER_STEP + 1.4;
      VIEWS.towers.height = tallest + 3;
      VIEWS.towers.lookY = (tallest - SIDE * PITCH) / 2 + 0.35;
      columns.forEach((item, column) => {
        const top = Math.ceil(item.count / TOWER_SIDE ** 2) * PITCH;
        labels.push({ id: item.id, x: column * TOWER_STEP - left, y: (-SIDE / 2) * PITCH + top + 0.34 });
      });
    }

    let index = 0;
    const place = (item, itemIndex) => {
      const column = columns.indexOf(columns.find((entry) => entry.id === item.id));
      for (let j = 0; j < item.count; j += 1, index += 1) {
        const free = item.id === 'free';
        isFree[index] = free ? 1 : 0;
        isMarked[index] = !free && index >= usedCount - marked ? 1 : 0;
        const at = index * 4;
        if (towers) {
          const slot = j % TOWER_SIDE ** 2;
          goal[at] = column * TOWER_STEP - left + ((slot % TOWER_SIDE) - (TOWER_SIDE - 1) / 2) * PITCH;
          goal[at + 1] = (Math.floor(j / TOWER_SIDE ** 2) - SIDE / 2 + 0.5) * PITCH;
          goal[at + 2] = (Math.floor(slot / TOWER_SIDE) - (TOWER_SIDE - 1) / 2) * PITCH;
        } else {
          goal[at] = ((index % SIDE) - (SIDE - 1) / 2) * PITCH;
          goal[at + 1] = (Math.floor(index / SIDE ** 2) - SIDE / 2 + 0.5) * PITCH;
          goal[at + 2] = ((Math.floor(index / SIDE) % SIDE) - (SIDE - 1) / 2) * PITCH;
          if (isMarked[index]) goal[at + 1] += 0.75 + random[index] * 0.95;
        }
        goal[at + 3] = free ? 0.2 : isMarked[index] ? 0.82 : 1;

        if (free) color.copy(colors.free);
        else if (isMarked[index]) color.copy(colors.cool);
        else if (paint === 'groups') {
          const rank = counts.length - 1 - itemIndex;
          color.copy(item.id === 'rest' ? colors.base : rank === 0 ? (hot ? colors.hot : colors.cool) : colors.alt[Math.min(rank - 1, 2)]);
          if (focus && focus !== item.id) color.lerp(colors.base, 0.75);
        } else {
          color.copy(colors.base);
          const level = index / BLOCKS;
          if (paint === 'level') color.lerp(hot ? colors.hot : colors.cool, Math.max(0, Math.min(1, (level - 0.45) / 0.45)) * (hot ? 1 : 0.8));
        }
        if (!free) color.multiplyScalar(0.9 + random[index] * 0.2); // a little life in the surface
        color.toArray(tintGoal, index * 3);
      }
    };
    order.forEach(place);
    place({ id: 'free', count: BLOCKS - index }, -1);
  }

  function draw({ time, dt, pointer }) {
    let furthest = 0;
    const { energy, scanning, view } = state;
    const swell = view === 'towers' ? 0.012 : 0.02 + energy * 0.16;
    const matrix = mesh.instanceMatrix.array;
    const paint = mesh.instanceColor.array;

    for (let i = 0; i < BLOCKS; i += 1) {
      const at = i * 4;
      const step = ease(2.6 + random[i] * 4.4, dt);
      for (let k = 0; k < 4; k += 1) {
        const rest = goal[at + k] - now[at + k];
        now[at + k] += rest * step;
        furthest = Math.max(furthest, Math.abs(rest));
      }
      const x = now[at];
      const z = now[at + 2];
      let y = now[at + 1];
      if (isFree[i]) y += Math.sin(time * 0.5 + random[i] * 40) * 0.09;
      else if (isMarked[i]) y += Math.sin(time * 1.1 + random[i] * 20) * 0.09;
      else {
        const height = Math.max(0, y / (SIDE * PITCH) + 0.5);
        y += Math.sin(time * (1 + energy * 2.2) + x * 1.5 + z * 1.1) * swell * height * height;
      }

      const m = i * 16;
      const scale = now[at + 3];
      matrix[m] = scale;
      matrix[m + 5] = scale;
      matrix[m + 10] = scale;
      matrix[m + 12] = x;
      matrix[m + 13] = y;
      matrix[m + 14] = z;
      matrix[m + 15] = 1;

      const c = i * 3;
      const fade = ease(3.5, dt);
      for (let k = 0; k < 3; k += 1) tint[c + k] += (tintGoal[c + k] - tint[c + k]) * fade;
      if (scanning) {
        const glow = Math.max(0, Math.sin(time * 2.2 - (x + y + z) * 0.9)) ** 6;
        wave.fromArray(tint, c).lerp(colors.cool, glow * 0.9).toArray(paint, c);
      } else {
        paint[c] = tint[c];
        paint[c + 1] = tint[c + 1];
        paint[c + 2] = tint[c + 2];
      }
    }
    mesh.instanceMatrix.needsUpdate = true;
    mesh.instanceColor.needsUpdate = true;

    const aim = VIEWS[view];
    const turn = ease(2.4, dt);
    const distance = frameRight(camera, size, aim.width, aim.height);
    ['yaw', 'pitch', 'lookY'].forEach((key) => { eye[key] += (aim[key] - eye[key]) * turn; });
    eye.distance += (distance - eye.distance) * turn;
    const drift = view === 'towers' ? 0.03 : 0.14;
    const yaw = eye.yaw + Math.sin(time * 0.16) * drift + pointer.x * 0.16;
    const pitch = eye.pitch - pointer.y * 0.07;
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(eye.distance);
    camera.position.y += eye.lookY;
    camera.lookAt(0, eye.lookY, 0);
    const spread = view === 'towers' ? [labels.length * TOWER_STEP + 2, 4.6] : [6.4, 6.4];
    shadow.scale.x += (spread[0] - shadow.scale.x) * turn;
    shadow.scale.y += (spread[1] - shadow.scale.y) * turn;

    camera.updateMatrixWorld();
    labels.forEach(({ id, x, y }) => {
      const element = host.querySelector(`[data-label="${CSS.escape(id)}"]`);
      if (!element) return;
      point.set(x, y, 0).project(camera);
      element.style.transform = `translate(${((point.x + 1) / 2) * size.width}px, ${((1 - point.y) / 2) * size.height}px) translate(-50%, -100%)`;
    });
    return furthest > 0.01 || Math.abs(distance - eye.distance) > 0.05;
  }

  recolor();
  // Start as scattered dots, so the first thing seen is the PC taking shape.
  for (let i = 0; i < BLOCKS; i += 1) {
    now[i * 4] = (random[i] - 0.5) * 9;
    now[i * 4 + 1] = (hash(i + 5000) - 0.5) * 8;
    now[i * 4 + 2] = (hash(i + 9000) - 0.5) * 9;
    now[i * 4 + 3] = 0.05;
    tint.set(tintGoal.subarray(i * 3, i * 3 + 3), i * 3);
  }
  stage.wake();

  return {
    update(next) {
      state = { ...state, ...next };
      recolor();
      stage.wake();
    },
    dispose: stage.dispose,
  };
}
