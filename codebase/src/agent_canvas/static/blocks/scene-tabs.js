// Prepared views of canvas-scene as tabs (SCN-12). A tab sets the camera, the parts, the
// section and each feature's share at once. The first view is applied when the page opens;
// after that only a click or a key applies one, and the highlight goes as soon as the
// owner changes the camera, a part or the section.
import { checkSchema, h } from "./base.js";
import { isPoint, nameProblem } from "./scene-labels.js";
import { isNamed } from "./scene-names.js";

const MOVE_MS = 300;

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

function viewProblem(scene, view) {
  if (!isObject(view)) return "must be an object";
  const problem = checkSchema(view, {
    name: "string!", distance: "number", hide: "array", see_through: "array", section: "object",
    explode: "number", labels: "boolean", perspective: "boolean", joints: "object",
    result: "string", exaggerate: "boolean",
  });
  if (problem) return problem.replace("config key", "key");
  if (view.from !== undefined && !(isPoint(view.from) && view.from.some(Boolean))) {
    return '"from" must be three numbers, not all zero';
  }
  if (view.target !== undefined && !isPoint(view.target)) return '"target" must be three numbers';
  if (view.distance <= 0) return '"distance" must be above 0';
  if (view.explode < 0 || view.explode > 1) return '"explode" must be between 0 and 1';
  const results = (scene.results || []).map((result) => result?.name);
  if (view.result !== undefined && ![...results, "none"].includes(view.result)) {
    return `no result is called "${view.result}"`;
  }
  if (view.section) {
    const bad = checkSchema(view.section, {axis: "x|y|z!", value: "number!", flip: "boolean"});
    if (bad) return `section: ${bad.replace("config key", "key")}`;
  }
  return nameProblem(scene, [...(view.hide || []), ...(view.see_through || [])]);
}

export class SceneTabs {
  static id = "tabs";
  static keys = {views: "array"};

  static problem(scene) {
    const names = new Set();
    for (const [index, view] of (scene.views || []).entries()) {
      const problem = viewProblem(scene, view);
      if (problem) return `view ${index + 1}: ${problem}`;
      if (names.has(view.name)) return `two views are called "${view.name}"`;
      names.add(view.name);
    }
    return null;
  }

  constructor(view) {
    this.view = view;
    this.views = [];
    this.pending = null; // the view to apply again once every part has loaded
    this.moving = null; // the running camera movement
    this.bar = h("div", {class: "view-tabs", role: "group", "aria-label": "Prepared views"});
    view.viewer.append(this.bar);
    view.controls.addEventListener("start", () => {
      this.pending = null;
      this.stop();
    });
  }

  configure(scene) {
    this.views = scene.views || [];
    this.bar.replaceChildren(...this.views.map((item, index) => h("button", {
      type: "button", "aria-pressed": "false", onclick: () => this.apply(index, true),
    }, item.name)));
    this.bar.hidden = !this.views.length;
    // ``state.tabs`` is only missing when the page has just opened.
    if (!this.view.state.tabs) {
      this.view.state.tabs = {name: this.views[0]?.name, active: Boolean(this.views.length)};
      this.pending = this.views.length ? 0 : null;
    }
    this.sync();
    this.place();
  }

  partsChanged() {
    if (this.view.loading || !this.views[this.pending]) return;
    this.apply(this.pending, false);
  }

  key(name, argument) {
    if (name !== "tab") return false;
    const count = this.views.length;
    if (!count) return true;
    const step = argument === "next" ? 1 : -1;
    let index = this.views.findIndex((item) => item.name === this.view.state.tabs.name);
    if (index < 0) index = step > 0 ? -1 : 0;
    this.apply((index + step + count) % count, true);
    return true;
  }

  names() {
    return this.views.flatMap((item) => [...(item.hide || []), ...(item.see_through || [])]
      .map((name) => [`view "${item.name}"`, name]));
  }

  apply(index, animate) {
    const {view} = this;
    const item = this.views[index];
    this.stop();
    this.pending = null;
    view.state.tabs = {name: item.name, active: true};
    for (const part of view.parts) {
      view.state.parts[part.id] = {
        ...view.state.parts[part.id],
        visible: isNamed(item.hide, part) ? false : undefined, opacity: undefined,
      };
      view.applyPart(part);
    }
    for (const entry of view.entries) view.loadIfWanted(entry);
    view.toggleSeeThrough(view.parts.filter((part) => isNamed(item.see_through, part)
      && view.setting(part, "opacity") >= 1).map((part) => part.id));
    view.state.section = {axis: null, value: null, flip: false, ...item.section};
    for (const feature of view.features) {
      if (feature !== this && feature.restore) feature.restore({explode: 0, joints: {}, ...item});
    }
    view.partsChanged();
    this.moveCamera(item, animate && !matchMedia("(prefers-reduced-motion: reduce)").matches);
    if (view.loading) this.pending = index;
    this.sync();
  }

  moveCamera(item, animate) {
    const {view} = this;
    const {THREE} = view;
    const {target} = view.controls;
    const box = view.visibleBox() || view.boxOf(view.parts);
    if (!box) return;
    const start = this.pose();
    const direction = item.from ? new THREE.Vector3(...item.from).normalize()
      : view.direction("iso");
    // Straight along the up axis the picture could turn either way: lean as "top" does.
    if (Math.abs(direction[view.up]) > 0.9999) {
      if (view.up === "z") direction.y -= 0.001;
      else direction.z += 0.001;
      direction.normalize();
    }
    view.autoFit = false;
    view.placeCamera(box, direction);
    const distance = item.distance ?? view.lens.position.distanceTo(target);
    if (item.target) target.fromArray(item.target);
    view.lens.position.copy(target).addScaledVector(direction, distance);
    const end = {position: view.lens.position.clone(), target: target.clone(), zoom: 1};
    if (!animate) {
      this.setPose(end);
      this.settle();
      return;
    }
    const from = start.position.clone().sub(start.target);
    const to = end.position.clone().sub(end.target);
    const turn = new THREE.Quaternion().setFromUnitVectors(
      from.clone().normalize(), to.clone().normalize());
    const begun = performance.now();
    const step = () => {
      const t = Math.min((performance.now() - begun) / MOVE_MS, 1);
      const ease = t * t * (3 - 2 * t);
      const middle = start.target.clone().lerp(end.target, ease);
      const arm = from.clone().normalize()
        .applyQuaternion(new THREE.Quaternion().slerp(turn, ease))
        .multiplyScalar(THREE.MathUtils.lerp(from.length(), to.length(), ease));
      this.setPose({
        position: middle.clone().add(arm), target: middle,
        zoom: THREE.MathUtils.lerp(start.zoom, end.zoom, ease),
      });
      if (t < 1) {
        this.moving = requestAnimationFrame(step);
        return;
      }
      this.moving = null;
      this.setPose(end);
      this.settle();
    };
    this.moving = requestAnimationFrame(step);
    this.setPose(start);
  }

  pose() {
    const {camera, controls} = this.view;
    return {position: camera.position.clone(), target: controls.target.clone(), zoom: camera.zoom};
  }

  setPose({position, target, zoom}) {
    const {view} = this;
    view.camera.position.copy(position);
    view.controls.target.copy(target);
    view.camera.zoom = zoom;
    view.shapeCamera();
    view.controls.update();
    view.cameraChanged();
  }

  stop() {
    cancelAnimationFrame(this.moving);
    this.moving = null;
  }

  // What the highlighted view looks like now, to notice the owner's changes.
  look() {
    const {state} = this.view;
    const parts = Object.entries(state.parts)
      .filter(([, s]) => s.visible !== undefined || s.opacity !== undefined)
      .map(([id, s]) => [id, s.visible, s.opacity]);
    const {position, target, zoom} = this.pose();
    return {
      camera: [...position.toArray(), ...target.toArray(), zoom * (this.view.diagonal || 1)],
      rest: JSON.stringify([parts, state.section]),
    };
  }

  settle() {
    this.view.state.tabs.look = this.look();
  }

  frame() {
    this.place();
    const tabs = this.view.state.tabs;
    if (!tabs?.active || !tabs.look || this.moving || this.pending !== null) return;
    const now = this.look();
    const near = (this.view.diagonal || 1) * 1e-4;
    if (now.rest === tabs.look.rest
      && now.camera.every((v, i) => Math.abs(v - tabs.look.camera[i]) < near)) return;
    tabs.active = false;
    this.sync();
  }

  sync() {
    const tabs = this.view.state.tabs;
    [...this.bar.children].forEach((button, index) => {
      button.setAttribute("aria-pressed",
        String(tabs.active && this.views[index].name === tabs.name));
    });
  }

  // Left of the view bar when there is room for a few tabs, else in a row under it.
  place() {
    const {view} = this;
    if (!view.viewWrapper || !view.isFull || this.bar.hidden) return;
    const left = view.full ? 12 : 52; // an enlarged small view has its back button first
    const viewBar = view.viewWrapper.querySelector(".bar-view").getBoundingClientRect();
    const base = view.viewer.getBoundingClientRect();
    const beside = viewBar.left - base.left - left - 8;
    const under = beside < 240;
    Object.assign(this.bar.style, {
      left: `${left}px`,
      top: under ? `${viewBar.bottom - base.top + 8}px` : "12px",
      maxWidth: `${under ? view.viewer.clientWidth - view.covered - left - 12 : beside}px`,
    });
  }

  dispose() {
    this.stop();
    this.bar.remove();
  }
}
