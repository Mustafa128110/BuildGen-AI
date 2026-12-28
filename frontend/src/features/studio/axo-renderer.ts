import {
  Box3, DirectionalLight, HemisphereLight, OrthographicCamera, Scene, TOUCH, Vector3, WebGLRenderer,
  type Group,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { buildStudioScene, disposeStudioScene } from "./scene-builder";
import type { StudioPlanSnapshot } from "./contracts";

export function createAxoRenderer(host: HTMLDivElement, onZoom: (zoom: number) => void, onLost: () => void) {
  const canvas = document.createElement("canvas");
  canvas.className = "block w-full h-full touch-none";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "3D plan model");
  const context = canvas.getContext("webgl2", { alpha: true, antialias: true });
  if (!context) throw new Error("WebGL 2 is unavailable.");
  const renderer = new WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  host.append(canvas);

  const scene = new Scene();
  const key = new DirectionalLight(0xfff3de, 2);
  key.position.set(5, 10, 6);
  scene.add(key, new HemisphereLight(0xfcfbff, 0xa48a75, 1.65));
  const camera = new OrthographicCamera();
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.touches.TWO = TOUCH.DOLLY_PAN;
  controls.minZoom = 0.25;
  controls.maxZoom = 8;
  controls.minPolarAngle = 0.05;
  controls.maxPolarAngle = Math.PI - 0.05;
  let model: Group | undefined;
  let source: StudioPlanSnapshot["geometry"] | undefined;
  let fitRadius = 1;
  let lost = false;

  function render() {
    if (lost || !model || !host.clientWidth || !host.clientHeight) return;
    renderer.render(scene, camera);
  }

  function resize() {
    const { clientWidth: width, clientHeight: height } = host;
    if (lost || width === 0 || height === 0) return;
    const aspect = width / height;
    const vertical = fitRadius / Math.min(1, aspect);
    camera.left = -vertical * aspect;
    camera.right = vertical * aspect;
    camera.bottom = -vertical;
    camera.top = vertical;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    render();
  }

  function changed() {
    onZoom(Math.round(camera.zoom * 100));
    render();
  }

  function reset() {
    if (!model || lost) return;
    const bounds = new Box3().setFromObject(model, true);
    const center = bounds.getCenter(new Vector3());
    fitRadius = Math.max(0.01, bounds.getSize(new Vector3()).length() * 0.6);
    camera.zoom = 1;
    camera.near = fitRadius * 0.01;
    camera.far = fitRadius * 12;
    controls.target.copy(center);
    camera.position.copy(center).addScaledVector(new Vector3(1, 0.8, 1).normalize(), fitRadius * 3);
    controls.update();
    resize();
    onZoom(100);
  }

  function setSnapshot(snapshot: StudioPlanSnapshot) {
    if (lost || snapshot.geometry === source) return;
    const next = buildStudioScene(snapshot);
    const first = !model;
    if (model) {
      scene.remove(model);
      disposeStudioScene(model);
    }
    source = snapshot.geometry;
    model = next;
    scene.add(model);
    if (first) reset();
    else render();
  }

  function loseContext(event: Event) {
    event.preventDefault();
    lost = true;
    controls.enabled = false;
    onLost();
  }

  const observer = new ResizeObserver(resize);
  observer.observe(host);
  controls.addEventListener("change", changed);
  canvas.addEventListener("webglcontextlost", loseContext);
  return {
    setSnapshot,
    reset,
    zoomBy(percent: number) {
      if (lost) return;
      camera.zoom = Math.min(controls.maxZoom, Math.max(controls.minZoom, camera.zoom + percent / 100));
      camera.updateProjectionMatrix();
      changed();
    },
    dispose() {
      observer.disconnect();
      controls.dispose();
      canvas.removeEventListener("webglcontextlost", loseContext);
      if (model) disposeStudioScene(model);
      renderer.dispose();
      if (!lost) renderer.forceContextLoss();
      canvas.remove();
    },
  };
}
