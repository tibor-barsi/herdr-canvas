// Comparing model versions in canvas-scene (SCN-18). ``versions`` in the scene file lists
// them, oldest first. The owner steps through each version alone and each one compared with
// the version before it; the choice is kept in ``state.versions``. The parts are entries of
// the scene like all others: scene.js loads them, here they are chosen, matched and painted.
import { h } from "./base.js";
import { extensionOf, readManifest } from "./scene-load.js";
import { EDGE_ANGLE } from "./scene-look.js";

// The owner's colours for changes: green is new, blue changed, red removed.
const KINDS = {
  added: {word: "new", paint: {colour: "#2fa84f"}},
  changed: {word: "changed", paint: {colour: "#2f7de1"}},
  removed: {word: "removed", paint: {colour: "#d63c3c", opacity: 0.35}},
  same: {word: "unchanged", paint: {colour: "#8c96a5", opacity: 0.2}},
};
const POSITION_STEP = 1e-5; // vertices are compared to this share of the largest coordinate

// Everything that can be shown: each version alone, before it its comparison.
function stepsOf(versions) {
  return versions.flatMap(({name}, i) => (
    i ? [{name, before: versions[i - 1].name}, {name, before: null}] : [{name, before: null}]));
}

// The step the owner has chosen; without one, or when it is gone, the last version.
function chosenStep(versions, chosen) {
  const steps = stepsOf(versions);
  return steps.find((s) => chosen && s.name === chosen.name && s.before === chosen.before)
    || steps.at(-1);
}

async function readParts({src, parts}, partsProblem) {
  if (parts) return parts;
  if (extensionOf(src) !== ".json") {
    return [{src, name: "model", split: [".step", ".stp"].includes(extensionOf(src))}];
  }
  const listed = (await readManifest(src)).parts;
  const problem = partsProblem(listed);
  if (problem) throw new Error(`manifest ${src}: ${problem}`);
  return listed;
}

/** Read the part lists that the chosen step needs into ``scene.lists`` and ``scene.parts``. */
export async function readVersions(scene, chosen, partsProblem) {
  const step = chosenStep(scene.versions, chosen);
  const lists = scene.lists = scene.lists || [];
  const missing = (name) => !lists.some((list) => list.version === name);
  for (const version of scene.versions) {
    const {name} = version;
    if ((name !== step.name && name !== step.before) || !missing(name)) continue;
    let parts;
    try {
      parts = await readParts(version, partsProblem);
    } catch (error) {
      throw new Error(`version "${name}": ${error.message}`);
    }
    if (missing(name)) lists.push({version: name, parts});
  }
  scene.parts = lists.flatMap((list) => list.parts);
}

// The meshes of a part, each with the matrix to where its file puts it.
function meshesOf(THREE, part) {
  const toFile = part.home.clone().multiply(part.object.matrixWorld.clone().invert());
  const meshes = [];
  part.object.traverse((node) => {
    if (!node.isMesh || node.userData.helper) return;
    meshes.push([node, new THREE.Matrix4().multiplyMatrices(toFile, node.matrixWorld)]);
  });
  return meshes;
}

const corners = (part) => [...part.homeBox.min.toArray(), ...part.homeBox.max.toArray()];
const stepOf = (part) => (Math.max(...corners(part).map(Math.abs)) || 1) * POSITION_STEP;
// Dimensions are round numbers: shifted, they stay away from where the rounding flips.
const rounded = (value, step) => Math.round(value / step + 0.2371);

// Number of vertices and a hash of their rounded positions; the sum makes the order of the
// vertices irrelevant.
function fingerprint(THREE, part, step) {
  let count = 0;
  let sum = 0;
  const mix = (hash, value) => {
    const mixed = Math.imul(hash ^ rounded(value, step), 0x9e3779b1);
    return mixed ^ (mixed >>> 15);
  };
  const p = new THREE.Vector3();
  for (const [mesh, place] of meshesOf(THREE, part)) {
    const {position} = mesh.geometry.attributes;
    count += position.count;
    for (let i = 0; i < position.count; i++) {
      p.fromBufferAttribute(position, i).applyMatrix4(place);
      sum = (sum + mix(mix(mix(1, p.x), p.y), p.z)) | 0;
    }
  }
  return `${count} ${sum}`;
}

function sameShape(THREE, a, b) {
  const step = stepOf(b);
  const own = corners(b);
  if (corners(a).some((value, i) => Math.abs(value - own[i]) > step)) return false;
  return fingerprint(THREE, a, step) === fingerprint(THREE, b, step);
}

// The edges of ``old`` that ``part`` no longer has, as coordinates of their end points.
function lostEdges(THREE, old, part) {
  const step = stepOf(part);
  const edgesOf = (one) => {
    const edges = new Map(); // rounded end points, in either order -> coordinates
    for (const [mesh, place] of meshesOf(THREE, one)) {
      const {array} = new THREE.EdgesGeometry(mesh.geometry, EDGE_ANGLE).applyMatrix4(place).attributes.position;
      for (let i = 0; i < array.length; i += 6) {
        const ends = [array.slice(i, i + 3), array.slice(i + 3, i + 6)];
        edges.set(ends.map((end) => Array.from(end, (v) => rounded(v, step)).join()).sort().join(), ends);
      }
    }
    return edges;
  };
  const kept = edgesOf(part);
  return [...edgesOf(old)].flatMap(([key, ends]) => (kept.has(key) ? [] : ends.flatMap((end) => [...end])));
}

export class SceneVersions {
  static id = "versions";
  static keys = {versions: "array"};

  static problem({versions}, partsProblem) {
    if (!versions) return null;
    if (versions.length < 2) return '"versions" must list at least two versions';
    const names = new Set();
    for (const [index, version] of versions.entries()) {
      const {name, src, parts} = version || {};
      if (typeof name !== "string" || !name) return `version ${index + 1} needs a "name"`;
      if (names.has(name)) return `version ${index + 1}: the name "${name}" is used twice`;
      names.add(name);
      if ((typeof src === "string") === (parts !== undefined)) {
        return `version "${name}" needs "src" (a scene or part file) or "parts"`;
      }
      const problem = parts === undefined && extensionOf(src) === ".json"
        ? null : partsProblem(parts || [{src}]);
      if (problem) return `version "${name}": ${problem}`;
    }
    return null;
  }

  constructor(view) {
    this.view = view;
    this.problem = null; // why the version asked for last is not on screen
    this.kinds = new Map(); // part -> its key in KINDS, during a comparison
    this.pairs = new Map(); // changed part -> what it was in the version before
    this.shapes = new WeakMap(); // object of a part -> {old, same}: the last comparison
    this.prints = new WeakMap(); // object of a part -> its fingerprint among all parts
    this.outlines = new Map(); // changed part -> {old, now, lines}, the objects compared
    this.buttons = h("span", {class: "version-steps"});
    this.legend = h("span", {class: "version-legend", role: "status"});
    this.element = h("div", {class: "versions", role: "group", "aria-label": "Model versions", hidden: true},
      this.buttons, this.legend);
    view.tools.view.parentNode.append(this.element);
  }

  get versions() {
    return (this.view.config && this.view.config.versions) || [];
  }

  /** The step on screen, or null in a scene without versions. */
  get step() {
    return this.versions.length ? chosenStep(this.versions, this.view.state.versions) : null;
  }

  get label() {
    return this.step ? this.labelOf(this.step) : "";
  }

  labelOf({name, before}) {
    return before === null ? name : `${before} → ${name}`;
  }

  // The parts of ``version`` among the entries of the scene.
  partsOf(version) {
    return this.view.entries.filter((entry) => entry.cfg.version === version)
      .flatMap((entry) => entry.parts);
  }

  /** The parts that the list and the view show: those of the version, then the removed ones. */
  onScreen(all) {
    const {step} = this;
    if (!step) return all;
    const shown = this.partsOf(step.name);
    if (step.before === null) return shown;
    const older = this.partsOf(step.before);
    if (older.some((part) => this.kinds.has(part))) {
      return [...shown, ...older.filter((part) => this.kinds.get(part) === "removed")];
    }
    const ids = new Set(shown.map((part) => part.id));
    return [...shown, ...older.filter((part) => !ids.has(part.id))];
  }

  key(name, argument) {
    if (name !== "versions" || !this.step) return false;
    const labels = stepsOf(this.versions).map((step) => this.labelOf(step));
    const next = labels.indexOf(this.label) + (argument === "next" ? 1 : -1);
    this.show(stepsOf(this.versions).at(next % labels.length));
    return true;
  }

  async show(step) {
    const {view} = this;
    const {state, config} = view;
    const before = state.versions;
    view.autoFit = false; // the camera stays, also one that was never moved
    view.cameraChanged();
    state.versions = step;
    this.problem = null;
    try {
      await view.loadVersions(config);
    } catch (error) {
      if (state.versions === step) state.versions = before;
      this.problem = error.message;
      window.agentCanvas.report("error", {
        source: "block", message: `canvas-scene: ${error.message}`, line: null,
        canvas_id: view.getAttribute("data-canvas-id"),
      });
    }
    if (view.config === config && view.renderer) view.reconcile(config);
  }

  // A comparison needs the shape of every part, also of those that start hidden.
  configure() {
    const {step, view} = this;
    if (!step || step.before === null) return;
    for (const entry of view.entries) {
      if ([step.name, step.before].includes(entry.cfg.version) && !entry.promise) view.startLoad(entry);
    }
  }

  partsChanged() {
    const {step, view} = this;
    this.element.hidden = !step;
    if (!step) return;
    const alone = step.before === null;
    const parts = alone ? [] : [...this.partsOf(step.before), ...this.partsOf(step.name)];
    const failed = parts.find((part) => part.status === "error");
    const waiting = parts.some((part) => part.status !== "ready");
    this.kinds = alone || failed || waiting ? new Map() : this.compare(step);
    const shown = new Set(view.parts);
    for (const part of view.entries.flatMap((entry) => entry.parts)) {
      const kind = this.kinds.get(part);
      view.setPaint("versions", part, shown.has(part) ? (kind ? KINDS[kind].paint : null) : {hidden: true});
    }
    view.syncList(); // the list shows the colours of the comparison
    this.syncOutlines(step);
    this.syncButtons(step);
    if (this.problem) this.syncLegend([[null, this.problem]]);
    else if (failed) this.syncLegend([[null, `Not compared: ${failed.name} of ${failed.entry.cfg.version} could not be loaded`]]);
    else if (waiting) this.syncLegend([[null, `Loading ${step.before}…`]]);
    else this.syncLegend(alone ? [] : this.counts());
  }

  // First by name; then an equal shape in the same place under another name, because an
  // export may number the parts anew; what is left counts as changed, new or removed.
  compare(step) {
    const older = new Set(this.partsOf(step.before));
    for (const old of older) old.id = old.ownId = old.ownId ?? old.id;
    const names = new Map([...older].map((old) => [old.id, old]));
    const kinds = new Map();
    const settle = (part, old) => {
      older.delete(old);
      kinds.set(part, "same");
      kinds.set(old, "same");
    };
    const parts = this.partsOf(step.name);
    for (const part of parts) {
      const old = names.get(part.id);
      if (old && this.isSame(old, part)) settle(part, old);
    }
    const open = parts.filter((part) => !kinds.has(part));
    const grid = Math.max(1e-9, ...parts.map((part) => stepOf(part)));
    const prints = new Map([...older].map((old) => [this.printOf(old, grid), old]));
    for (const part of open) {
      const old = prints.get(this.printOf(part, grid));
      if (old && older.has(old)) settle(part, old);
    }
    this.pairs = new Map();
    for (const part of open) {
      if (kinds.has(part)) continue;
      const old = names.get(part.id);
      const known = old && older.delete(old);
      kinds.set(part, known ? "changed" : "added");
      if (!known) continue;
      this.pairs.set(part, old);
      kinds.set(old, "changed");
    }
    const ids = new Set(parts.map((part) => part.id));
    for (const old of older) {
      kinds.set(old, "removed");
      if (ids.has(old.id)) old.id += `|${step.before}`; // its name is taken by another part
    }
    return kinds;
  }

  printOf(part, grid) {
    let known = this.prints.get(part.object);
    if (!known || known.grid !== grid) {
      known = {grid, print: fingerprint(this.view.THREE, part, grid)};
      this.prints.set(part.object, known);
    }
    return known.print;
  }

  isSame(old, part) {
    let known = this.shapes.get(part.object);
    if (!known || known.old !== old.object) {
      known = {old: old.object, same: sameShape(this.view.THREE, old, part)};
      this.shapes.set(part.object, known);
    }
    return known.same;
  }

  counts() {
    const now = new Set(this.partsOf(this.step.name));
    const count = (kind) => [...this.kinds]
      .filter(([part, k]) => k === kind && (kind === "removed" || now.has(part))).length;
    return Object.keys(KINDS).map((kind) => [kind, `${count(kind)} ${KINDS[kind].word}`]);
  }

  syncButtons(step) {
    const steps = stepsOf(this.versions);
    const labels = steps.map((s) => this.labelOf(s));
    if (JSON.stringify(labels) !== this.built) {
      this.built = JSON.stringify(labels);
      this.buttons.replaceChildren(...labels.map((label, i) => h("button", {
        type: "button", onclick: () => this.show(steps[i]),
        title: steps[i].before === null ? `Show ${label}` : `What changed from ${steps[i].before} to ${steps[i].name}`,
      }, label)));
    }
    [...this.buttons.children].forEach((button, i) => {
      button.setAttribute("aria-pressed", String(labels[i] === this.labelOf(step)));
    });
  }

  syncLegend(rows) {
    if (JSON.stringify(rows) === this.shownRows) return;
    this.shownRows = JSON.stringify(rows);
    this.legend.replaceChildren(...rows.map(([kind, text]) => h("span", {
      class: kind ? "version-kind" : null, style: kind ? `--kind: ${KINDS[kind].paint.colour}` : null,
    }, text)));
  }

  // Of the old shape of each changed part, the edges that differ, over the new shape.
  syncOutlines(step) {
    const {THREE, overlay} = this.view;
    const now = new Set(this.partsOf(step.name));
    for (const [part, {old, now}] of [...this.outlines]) {
      if (this.kinds.get(part) !== "changed" || this.pairs.get(part).object !== old
        || part.object !== now) this.dropOutline(part);
    }
    for (const [part, kind] of this.kinds) {
      if (kind !== "changed" || !now.has(part) || this.outlines.has(part)) continue;
      const old = this.pairs.get(part);
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position",
        new THREE.Float32BufferAttribute(lostEdges(THREE, old, part), 3));
      const material = (extra) => new THREE.LineBasicMaterial(
        {color: KINDS.removed.paint.colour, transparent: true, ...extra});
      // In plain sight they are clear; behind or inside other parts they shine through.
      const lines = new THREE.LineSegments(geometry, material({}));
      const hidden = new THREE.LineSegments(geometry, material({opacity: 0.2, depthTest: false}));
      // Old edges often lie in a face of the new shape: drawn a trace nearer, they win.
      lines.material.onBeforeCompile = (shader) => {
        shader.vertexShader = shader.vertexShader.replace("#include <project_vertex>",
          "#include <project_vertex>\ngl_Position.z -= 1e-5 * gl_Position.w;");
      };
      lines.matrixAutoUpdate = false;
      lines.add(hidden);
      overlay.add(lines);
      this.outlines.set(part, {old: old.object, now: part.object, lines});
    }
  }

  dropOutline(part) {
    const {lines} = this.outlines.get(part);
    this.view.overlay.remove(lines);
    lines.geometry.dispose();
    for (const line of [lines, ...lines.children]) line.material.dispose();
    this.outlines.delete(part);
  }

  // The old edges go with the new part when it is moved or hidden.
  frame() {
    for (const [part, {lines}] of this.outlines) {
      lines.visible = this.view.isShown(part);
      lines.matrix.copy(part.moved);
      lines.matrixWorldNeedsUpdate = true;
    }
  }

  dispose() {
    for (const part of [...this.outlines.keys()]) this.dropOutline(part);
    this.element.remove();
  }
}
