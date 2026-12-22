// The exploded view of canvas-scene (SCN-14). How far it is pulled apart (0 to 1) is kept
// in ``state.explode``.
import { h } from "./base.js";
import { kindOf } from "./scene-names.js";
import { ScenePanel } from "./scene-panel.js";

const CENTRED = 0.01; // share of the model diagonal below which a part counts as central
const SPREAD = 1.5; // spacing of central parts, in heights of the tallest of them

const isVector = (v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);

function explodeProblem({explode, split}) {
  if (explode === undefined || isVector(explode)) return null;
  const byName = split && explode !== null && typeof explode === "object" && !Array.isArray(explode);
  if (byName && Object.values(explode).every(isVector)) return null;
  return '"explode" must be [x, y, z], or for a split file {"part name": [x, y, z]}';
}

export class SceneExplode {
  static id = "explode";

  static problem(scene) {
    for (const [index, part] of scene.parts.entries()) {
      const problem = explodeProblem(part);
      if (problem) return `part ${index + 1}: ${problem}`;
    }
    return null;
  }

  constructor(view) {
    this.view = view;
    this.panel = new ScenePanel(view, "explode", "Explode");
    this.slider = h("input", {
      type: "range", min: "0", max: "100", step: "1", "aria-label": "Explode amount",
    });
    this.slider.addEventListener("input", () => this.set(Number(this.slider.value) / 100));
    this.readout = h("span", {class: "panel-value"});
    this.panel.element.append(h("div", {class: "panel-row"}, this.slider, this.readout));
  }

  get value() {
    return this.view.state.explode || 0;
  }

  set(value) {
    if (!this.view.loading) this.view.autoFit = false; // the camera fits only when asked
    this.view.state.explode = Math.round(Math.min(Math.max(value, 0), 1) * 100) / 100;
    this.apply();
  }

  key(name, argument) {
    if (name !== "explode") return false;
    this.set(this.value + (argument === "more" ? 0.1 : -0.1));
    return true;
  }

  tools() {
    return [{
      id: "explode", slot: "view", label: "Explode", title: "Pull the parts apart",
      action: () => this.panel.toggle(), pressed: () => this.panel.open,
    }];
  }

  configure() {
    this.panel.sync();
  }

  names() {
    return this.view.entries.flatMap(({cfg: {raw}}) => (Array.isArray(raw.explode) ? []
      : Object.keys(raw.explode || {}).map((name) => ['"explode"', name])));
  }

  get explicit() {
    return this.view.entries.some((entry) => entry.cfg.raw.explode !== undefined);
  }

  partsChanged() {
    const button = this.view.viewWrapper.querySelector('[data-scene-tool="explode"]');
    button.hidden = this.view.parts.length < 2 && !this.explicit;
    this.apply();
  }

  // Each part's displacement at 100 %, as a Vector3.
  moves() {
    const {view} = this;
    const {THREE} = view;
    const parts = view.parts.filter((part) => part.homeBox);
    const moves = new Map();
    if (this.explicit) {
      for (const part of parts) {
        const given = part.entry.cfg.raw.explode;
        const by = Array.isArray(given) ? given
          : given?.[part.name] ?? given?.[kindOf(part.name)];
        if (by) moves.set(part, new THREE.Vector3(...by));
      }
      return moves;
    }
    const box = new THREE.Box3();
    for (const part of parts) if (view.isShown(part)) box.union(part.homeBox);
    if (box.isEmpty()) return moves;
    const centre = box.getCenter(new THREE.Vector3());
    const diagonal = box.getSize(new THREE.Vector3()).length();
    const central = [];
    for (const part of parts) {
      const away = part.homeBox.getCenter(new THREE.Vector3()).sub(centre);
      if (away.length() > diagonal * CENTRED) moves.set(part, away);
      else if (view.isShown(part)) central.push(part);
    }
    if (central.length < 2) return moves;
    const up = view.up;
    const middle = (part) => Math.round((part.homeBox.min[up] + part.homeBox.max[up]) * 1e3 / diagonal);
    central.sort((a, b) => middle(a) - middle(b)); // ties keep the order of the list
    const height = Math.max(...central.map((part) => part.homeBox.max[up] - part.homeBox.min[up]));
    const spacing = Math.max(height * SPREAD, diagonal * 0.1);
    central.forEach((part, index) => {
      const away = new THREE.Vector3();
      away[up] = (index - (central.length - 1) / 2) * spacing;
      moves.set(part, away);
    });
    return moves;
  }

  apply() {
    const {view, value} = this;
    this.slider.value = String(Math.round(value * 100));
    this.readout.textContent = `${Math.round(value * 100)} %`;
    const moves = value ? this.moves() : new Map();
    let changed = false;
    for (const part of view.parts) {
      const away = moves.get(part);
      if (!away && !part.offsets.has("explode")) continue;
      view.setOffset("explode", part, away
        ? new view.THREE.Matrix4().makeTranslation(...away.toArray().map((v) => v * value)) : null);
      changed = true;
    }
    if (!changed) return;
    view.partsMoved();
    view.feature("look").applyGrid(); // the floor goes down with the lowest part
    view.draw();
  }

  capture() {
    return {explode: this.value};
  }

  restore(saved) {
    this.view.state.explode = saved.explode || 0;
    this.apply();
  }

  dispose() {
    this.panel.element.remove();
  }
}
