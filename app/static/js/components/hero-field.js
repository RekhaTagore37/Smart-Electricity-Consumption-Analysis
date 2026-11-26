// three.js "energy field": a grid of points rippling like a load curve.
// Pauses offscreen, caps pixel ratio, renders a single static frame for reduced motion.
import * as THREE from "../../vendor/three.module.min.js";
import { color } from "../charts.js";
import { prefersReducedMotion } from "../motion.js";

export function mountHeroField(container) {
  if (!container) return;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  } catch {
    return; // WebGL unavailable — the CSS grid background remains
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
  container.appendChild(renderer.domElement);
  renderer.domElement.setAttribute("aria-hidden", "true");

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.set(0, 4.2, 9);
  camera.lookAt(0, 0, 0);

  const COLS = 90, ROWS = 46, SPACING = 0.2;
  const count = COLS * ROWS;
  const positions = new Float32Array(count * 3);
  const base = new Float32Array(count * 2);
  for (let i = 0; i < COLS; i++) {
    for (let j = 0; j < ROWS; j++) {
      const k = i * ROWS + j;
      base[k * 2] = (i - COLS / 2) * SPACING;
      base[k * 2 + 1] = (j - ROWS / 2) * SPACING;
      positions[k * 3] = base[k * 2];
      positions[k * 3 + 2] = base[k * 2 + 1];
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));

  const material = new THREE.PointsMaterial({ size: 0.035, transparent: true, opacity: 0.85, color: new THREE.Color(color("primary")) });
  const points = new THREE.Points(geometry, material);
  scene.add(points);

  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
  window.addEventListener("pointermove", (e) => {
    pointer.tx = (e.clientX / window.innerWidth - 0.5) * 0.6;
    pointer.ty = (e.clientY / window.innerHeight - 0.5) * 0.3;
  }, { passive: true });

  const resize = () => {
    const { clientWidth: w, clientHeight: h } = container;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(h, 1);
    camera.updateProjectionMatrix();
  };
  new ResizeObserver(resize).observe(container);
  resize();

  const update = (t) => {
    const pos = geometry.attributes.position.array;
    for (let k = 0; k < count; k++) {
      const x = base[k * 2], z = base[k * 2 + 1];
      // superposed daily + seasonal-like oscillations, echoing IMF components
      pos[k * 3 + 1] = Math.sin(x * 0.9 + t * 0.6) * 0.32 + Math.sin(z * 1.4 + t * 0.9) * 0.16 + Math.sin((x + z) * 2.2 + t * 1.3) * 0.05;
    }
    geometry.attributes.position.needsUpdate = true;
    pointer.x += (pointer.tx - pointer.x) * 0.05;
    pointer.y += (pointer.ty - pointer.y) * 0.05;
    points.rotation.y = pointer.x * 0.5;
    points.rotation.x = pointer.y * 0.3;
    renderer.render(scene, camera);
  };

  window.addEventListener("themechange", () => {
    material.color = new THREE.Color(color("primary"));
    if (prefersReducedMotion()) update(0);
  });

  if (prefersReducedMotion()) return update(0);

  let visible = true;
  new IntersectionObserver(([entry]) => (visible = entry.isIntersecting)).observe(container);
  const clock = new THREE.Clock();
  gsap.ticker.add(() => { if (visible && !document.hidden) update(clock.getElapsedTime()); });
}
