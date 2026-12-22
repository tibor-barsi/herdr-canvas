// Moving the joints of a mechanism in canvas-scene (SCN-19). The values the owner set and
// the selected joint are kept in ``state.motion``.
import { h } from "./base.js";
import { isNamed } from "./scene-names.js";
import { ScenePanel } from "./scene-panel.js";

const PERIOD = 4000; // ms for one sweep there and back
const STEP = 0.05; // share of the range that one key press moves

const isVector = (v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
const isText = (v) => typeof v === "string" && v !== "";

function jointProblem(joint, joints) {
  if (joint === null || typeof joint !== "object") return "must be an object";
  if (!isText(joint.name)) return '"name" is required';
  if (joints.find((other) => other?.name === joint.name) !== joint) return "the name is used twice";
  if (!["slide", "rotate"].includes(joint.type)) return '"type" must be "slide" or "rotate"';
  if (!Array.isArray(joint.parts) || !joint.parts.length || !joint.parts.every(isText)) {
    return '"parts" must list part or group names';
  }
  if (!isVector(joint.axis)) return '"axis" must be [x, y, z]';
  if (!joint.axis.some(Boolean)) return '"axis" must not be zero';
  if (joint.origin !== undefined && !isVector(joint.origin)) return '"origin" must be [x, y, z]';
  if (joint.unit !== undefined && typeof joint.unit !== "string") return '"unit" must be a string';
  if (joint.with !== undefined) {
    if (!Number.isFinite(joint.with?.ratio)) return '"with" must be {"joint": name, "ratio": number}';
    const seen = new Set([joint]);
    for (let next = joint; next.with;) {
      const name = next.with.joint;
      next = joints.find((other) => other?.name === name);
      if (!next) return `"with" names the unknown joint "${name}"`;
      if (seen.has(next)) return "joints follow each other in a circle";
      seen.add(next);
    }
    return null;
  }
  if (![joint.min, joint.max].every(Number.isFinite)) return '"min" and "max" must be numbers';
  if (joint.min >= joint.max) return '"min" must be below "max"';
  if (joint.value !== undefined && !Number.isFinite(joint.value)) return '"value" must be a number';
  return null;
}

const clamp = (value, joint) => Math.min(Math.max(value, joint.min), joint.max);

export class SceneMotion {
  static id = "motion";
  static keys = {joints: "array"};

  static problem(scene) {
    for (const joint of scene.joints || []) {
      const problem = jointProblem(joint, scene.joints);
      if (problem) return `joint "${joint?.name ?? ""}": ${problem}`;
    }
    return null;
  }

  constructor(view) {
    this.view = view;
    view.state.motion = view.state.motion || {values: {}, joint: null};
    this.joints = [];
    this.rows = new Map(); // joint name -> {row, slider, readout}
    this.built = "";
    this.playing = null; // the pending animation frame
    this.panel = new ScenePanel(view, "motion", "Motion");
    this.playButton = h("button", {
      type: "button", class: "motion-play", "aria-pressed": "false",
      onclick: () => this.togglePlay(),
    }, "Play");
    this.list = h("div", {class: "motion-joints"});
    this.panel.element.append(this.list, this.playButton);
    this.onHidden = () => this.stop();
    document.addEventListener("agentcanvas:hidden", this.onHidden);
  }

  // The joints that have a slider of their own.
  get driven() {
    return this.joints.filter((joint) => !joint.with);
  }

  get selected() {
    return this.driven.find((joint) => joint.name === this.view.state.motion.joint)
      || this.driven[0];
  }

  value(joint) {
    if (joint.with) {
      const leader = this.joints.find((other) => other.name === joint.with.joint);
      return this.value(leader) * joint.with.ratio;
    }
    return clamp(this.view.state.motion.values[joint.name] ?? joint.value ?? 0, joint);
  }

  tools() {
    return [{
      id: "motion", slot: "view", label: "Motion", title: "Move the joints",
      action: () => this.panel.toggle(), pressed: () => this.panel.open,
    }];
  }

  configure(scene) {
    this.joints = scene.joints || [];
    const built = JSON.stringify([this.joints, this.view.units]);
    if (built !== this.built) {
      this.built = built;
      this.buildRows();
    }
    if (!this.driven.length) this.stop();
    this.view.viewWrapper.querySelector('[data-scene-tool="motion"]').hidden = !this.joints.length;
    if (!this.joints.length && this.view.state.panel === "motion") this.view.state.panel = null;
    this.panel.sync();
  }

  names() {
    return this.joints.flatMap((joint) => joint.parts.map((name) => [`joint "${joint.name}"`, name]));
  }

  buildRows() {
    this.rows.clear();
    this.list.replaceChildren(...this.joints.map((joint) => {
      const readout = h("span", {class: "panel-value"});
      let name = h("span", {class: "joint-name muted"}, joint.name);
      let slider = null;
      if (!joint.with) {
        name = h("button", {
          type: "button", class: "joint-name", onclick: () => this.select(joint.name),
        }, joint.name);
        slider = h("input", {
          type: "range", min: joint.min, max: joint.max, step: "any",
          "aria-label": `Joint ${joint.name}`,
        });
        slider.addEventListener("input", () => {
          this.stop();
          this.set(joint.name, Number(slider.value));
        });
      }
      const row = h("div", {class: "joint-row"}, name, readout, slider);
      this.rows.set(joint.name, {row, slider, readout});
      return row;
    }));
  }

  sync() {
    const selected = this.selected;
    for (const joint of this.joints) {
      const {row, slider, readout} = this.rows.get(joint.name);
      const value = this.value(joint);
      const unit = joint.unit ?? (joint.type === "rotate" ? "°" : this.view.units);
      const shown = Math.abs(value) < 1e-9 ? 0 : Number(value.toPrecision(4));
      readout.textContent = unit ? `${shown} ${unit}` : String(shown);
      if (slider) slider.value = String(value);
      row.classList.toggle("selected", joint === selected);
    }
  }

  matrix(joint) {
    const {THREE} = this.view;
    const axis = new THREE.Vector3(...joint.axis).normalize();
    const value = this.value(joint);
    if (joint.type === "slide") {
      return new THREE.Matrix4().makeTranslation(...axis.multiplyScalar(value).toArray());
    }
    const origin = joint.origin || [0, 0, 0];
    return new THREE.Matrix4().makeTranslation(...origin)
      .multiply(new THREE.Matrix4().makeRotationAxis(axis, (value * Math.PI) / 180))
      .multiply(new THREE.Matrix4().makeTranslation(...origin.map((v) => -v)));
  }

  // Every joint is given in the unmoved model, so a part's matrix is the product of its
  // joints in list order: the later one acts first and the earlier ones carry it.
  apply() {
    const {view} = this;
    const matrices = this.joints.map((joint) => this.matrix(joint));
    let changed = false;
    for (const part of view.parts) {
      let total = null;
      this.joints.forEach((joint, index) => {
        if (!isNamed(joint.parts, part)) return;
        total = total ? total.multiply(matrices[index]) : matrices[index].clone();
      });
      if (!total && !part.offsets.has("motion")) continue;
      view.setOffset("motion", part, total);
      changed = true;
    }
    this.sync();
    if (changed) view.partsMoved();
  }

  partsChanged() {
    this.apply();
  }

  set(name, value) {
    if (!this.view.loading) this.view.autoFit = false; // the camera fits only when asked
    this.view.state.motion.values[name] = value;
    this.view.state.motion.joint = name;
    this.apply();
  }

  select(name) {
    this.view.state.motion.joint = name;
    if (this.playing) this.play();
    this.sync();
  }

  togglePlay() {
    if (this.playing) this.stop();
    else this.play();
  }

  // Sweep the selected joint as a sine, starting from where it is.
  play() {
    this.stop();
    const joint = this.selected;
    if (!joint) return;
    const {name, min, max} = joint;
    const phase = Math.acos(1 - (2 * (this.value(joint) - min)) / (max - min));
    const start = performance.now();
    const step = (now) => {
      const angle = phase + (2 * Math.PI * (now - start)) / PERIOD;
      this.playing = requestAnimationFrame(step);
      this.set(name, min + ((max - min) * (1 - Math.cos(angle))) / 2);
    };
    this.playing = requestAnimationFrame(step);
    this.showPlaying();
  }

  stop() {
    if (!this.playing) return;
    cancelAnimationFrame(this.playing);
    this.playing = null;
    this.showPlaying();
  }

  showPlaying() {
    this.playButton.textContent = this.playing ? "Stop" : "Play";
    this.playButton.setAttribute("aria-pressed", String(Boolean(this.playing)));
  }

  key(name, argument) {
    if (!name.startsWith("motion.") || !this.driven.length) return false;
    const joint = this.selected;
    if (name === "motion.play") this.togglePlay();
    else if (name === "motion.joint") {
      this.select(this.driven[(this.driven.indexOf(joint) + 1) % this.driven.length].name);
    } else {
      this.stop();
      const step = (joint.max - joint.min) * STEP * (name === "motion.more" ? 1 : -1);
      this.set(joint.name, clamp(this.value(joint) + step, joint));
    }
    return true;
  }

  capture() {
    if (!this.joints.length) return {};
    return {joints: Object.fromEntries(this.driven.map((j) => [j.name, this.value(j)]))};
  }

  restore(saved) {
    this.stop();
    this.view.state.motion.values = {...saved.joints};
    this.apply();
  }

  dispose() {
    this.stop();
    document.removeEventListener("agentcanvas:hidden", this.onHidden);
    this.panel.element.remove();
  }
}
