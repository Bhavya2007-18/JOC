import {
  Color, DirectionalLight, NeutralToneMapping, PerspectiveCamera, PMREMGenerator, Scene, WebGLRenderer,
} from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const MOVING_FPS = 60;
const IDLE_FPS = 24;
const REST_AFTER = 30000; // stop drifting when nobody has touched the app for this long

/** Frame-rate independent easing: the share of the way to go in this frame. */
export const ease = (speed, dt) => 1 - Math.exp(-speed * dt);

/** Colours come from the page, so scenes follow the theme and the mode. */
export function readColor(name) {
  return new Color(getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888888');
}

/**
 * Everything the scenes share: renderer, light, camera and a frugal loop.
 *
 * JOC measures this PC, so its own drawing has to stay cheap. It runs at 24 frames
 * a second, at 60 only while something moves to a new place, and not at all while
 * the scene is out of sight, the window is not in use or nobody has touched it for
 * half a minute. New readings still move the scene.
 *
 * `draw({ time, dt, pointer })` returns true while things are still moving.
 */
export function createStage(host, { draw, recolor }) {
  const renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
  renderer.toneMapping = NeutralToneMapping;
  renderer.domElement.setAttribute('aria-hidden', 'true');
  renderer.domElement.style.cssText = 'position:absolute;inset:0;display:block';
  host.prepend(renderer.domElement);

  const scene = new Scene();
  const camera = new PerspectiveCamera(24, 1, 0.1, 200);
  const generator = new PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const environment = generator.fromScene(room, 0.04);
  scene.environment = environment.texture;
  scene.environmentIntensity = 0.55;
  room.dispose();
  generator.dispose();

  const key = new DirectionalLight('#ffffff', 2.4);
  key.position.set(4, 9, 6);
  const rim = new DirectionalLight('#ffffff', 1.5);
  rim.position.set(-7, 2, -5);
  scene.add(key, rim);

  const still = window.matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = { x: 0, y: 0, targetX: 0, targetY: 0 };
  let frame = 0;
  let timer = 0;
  let last = 0;
  let touched = performance.now();
  let time = 0;
  let moving = true;
  let visible = true;

  const render = (now) => {
    frame = 0;
    if (!visible || document.hidden) return;
    const elapsed = Math.min((now - last) / 1000, 0.1);
    last = now;
    if (!still.matches) time += elapsed;
    const dt = still.matches ? Infinity : elapsed;
    pointer.x += (pointer.targetX - pointer.x) * ease(4, dt);
    pointer.y += (pointer.targetY - pointer.y) * ease(4, dt);
    moving = draw({ time, dt, pointer });
    renderer.render(scene, camera);
    if (moving || (!still.matches && document.hasFocus() && now - touched < REST_AFTER)) schedule();
  };
  // A timer in between keeps a fast screen from asking for 240 frames a second.
  function schedule() {
    if (frame || timer) return;
    const wait = 1000 / (moving ? MOVING_FPS : IDLE_FPS) - (performance.now() - last);
    timer = setTimeout(() => {
      timer = 0;
      frame = requestAnimationFrame(render);
    }, Math.max(0, wait - 4));
  }
  const wake = () => {
    moving = true;
    if (timer) {
      clearTimeout(timer);
      timer = 0;
    }
    schedule();
  };
  const onTouch = () => {
    touched = performance.now();
    schedule();
  };

  const onPointer = (event) => {
    if (still.matches) return;
    onTouch();
    pointer.targetX = (event.clientX / window.innerWidth) * 2 - 1;
    pointer.targetY = (event.clientY / window.innerHeight) * 2 - 1;
  };
  const size = { width: 1, height: 1 };
  const sizes = new ResizeObserver(([entry]) => {
    size.width = Math.max(1, entry.contentRect.width);
    size.height = Math.max(1, entry.contentRect.height);
    renderer.setSize(size.width, size.height);
    camera.aspect = size.width / size.height;
    camera.updateProjectionMatrix();
    wake();
  });
  const sight = new IntersectionObserver(([entry]) => {
    // Resting against the edge still counts as intersecting, so ask for a sliver to show.
    visible = entry.intersectionRatio >= 0.01;
    if (visible) wake();
  }, { threshold: [0, 0.01] });
  const theme = new MutationObserver(() => {
    recolor();
    wake();
  });

  sizes.observe(host);
  sight.observe(host);
  theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-mode'] });
  window.addEventListener('pointermove', onPointer, { passive: true });
  window.addEventListener('focus', wake);
  ['keydown', 'wheel', 'pointerdown', 'focus'].forEach((name) => window.addEventListener(name, onTouch, { passive: true }));
  document.addEventListener('visibilitychange', wake);

  return {
    scene, camera, rim, size, wake,
    dispose() {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
      visible = false;
      sizes.disconnect();
      sight.disconnect();
      theme.disconnect();
      window.removeEventListener('pointermove', onPointer);
      window.removeEventListener('focus', wake);
      ['keydown', 'wheel', 'pointerdown', 'focus'].forEach((name) => window.removeEventListener(name, onTouch));
      document.removeEventListener('visibilitychange', wake);
      scene.traverse((object) => {
        object.geometry?.dispose();
        object.material?.map?.dispose();
        object.material?.dispose();
      });
      environment.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}

/** The share of the canvas, from the right, that scenes keep to. Words get the rest. */
const region = 0.52;

/** Put the scene in its part of the canvas and stand back far enough to fit it. */
export function frameRight(camera, size, width, height) {
  const half = Math.tan((camera.fov * Math.PI) / 360);
  camera.setViewOffset(size.width, size.height, -((1 - region) / 2) * size.width, 0, size.width, size.height);
  return Math.max(height / (2 * half), width / (2 * half * camera.aspect * region));
}
