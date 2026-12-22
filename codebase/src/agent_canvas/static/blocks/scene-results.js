// Calculated results in colour on a part of canvas-scene (SCN-20). A result file brings
// its own surface mesh and one value per vertex; the view only shows them. The mesh is
// drawn unlit, through a one-dimensional texture of the colour map, so that each pixel has
// exactly the colour that the scale gives to the value interpolated there.
import { h } from "./base.js";
import { disposeObject } from "./scene-load.js";
import { isNamed } from "./scene-names.js";

// Samples of the viridis map: perceptually even, readable with colour blindness.
const VIRIDIS = [
  "#440154", "#472d7b", "#3b528b", "#2c728e", "#21918c", "#28ae80", "#5ec962", "#addc30", "#fde725",
];
const NO_VALUE = "#9aa0a6";
const OTHERS = {colour: "#8a8f98", opacity: 0.2};
const TEXELS = 256;
const EDGE_ANGLE = 28;
const SHAPE_SHARE = 0.05; // the largest exaggerated displacement, as a share of the model size

const finite = (v) => typeof v === "number" && Number.isFinite(v);
const triple = (v) => Array.isArray(v) && v.length === 3 && v.every(finite);
const object = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const number = (v, digits = 3) => String(Number(v.toPrecision(digits)));

// ``value`` with as few digits as keep it on its own side of ``limit``.
function beside(value, limit) {
  let digits = 3;
  while (limit !== undefined && digits < 15
    && Math.sign(Number(value.toPrecision(digits)) - limit) !== Math.sign(value - limit)) digits += 1;
  return number(value, digits);
}

// The ends of the scale and between them about four round values.
function ticks(low, high) {
  if (high <= low) return [low];
  const power = 10 ** Math.floor(Math.log10((high - low) / 6));
  const steps = [1, 2, 2.5, 5, 10, 20].map((f) => f * power);
  const inside = (step) => {
    const found = [];
    for (let i = Math.ceil(low / step); i * step <= high; i++) found.push(Number((i * step).toPrecision(12)));
    return found;
  };
  const best = steps.map(inside).sort((a, b) => Math.abs(a.length - 6) - Math.abs(b.length - 6))[0];
  const room = (high - low) * 0.07;
  return [low, ...best.filter((v) => v - low > room && high - v > room), high];
}

// The nearest 1, 2 or 5 times a power of ten, but never below the true shape.
function roundFactor(value) {
  const power = 10 ** Math.floor(Math.log10(value));
  const nearest = [1, 2, 5, 10].map((f) => f * power)
    .sort((a, b) => Math.abs(Math.log(a / value)) - Math.abs(Math.log(b / value)))[0];
  return Math.max(1, nearest);
}

/** The checked content of a result file for one field; throws the problem text. */
function readResult(json, field) {
  if (!object(json)) throw new Error("the file must hold a JSON object");
  let {units, values} = json;
  let name = null;
  if (json.fields !== undefined) {
    if (!object(json.fields) || !Object.keys(json.fields).length) throw new Error('"fields" must be an object');
    name = field ?? Object.keys(json.fields)[0];
    if (!object(json.fields[name])) throw new Error(`no field "${name}"`);
    ({units, values} = json.fields[name]);
  } else if (field !== undefined) throw new Error(`no field "${field}": the file has no "fields"`);
  const {vertices, triangles, displacement, note} = json;
  if (typeof units !== "string") throw new Error('"units" must be a text');
  if (!Array.isArray(vertices) || !vertices.length) throw new Error('"vertices" must list points');
  if (!Array.isArray(triangles) || !triangles.length) throw new Error('"triangles" must list triangles');
  const badVertex = vertices.findIndex((v) => !triple(v));
  if (badVertex >= 0) throw new Error(`vertex ${badVertex + 1} is not three finite numbers`);
  const index = (i) => Number.isInteger(i) && i >= 0 && i < vertices.length;
  const badTriangle = triangles.findIndex((t) => !Array.isArray(t) || t.length !== 3 || !t.every(index));
  if (badTriangle >= 0) {
    throw new Error(`triangle ${badTriangle + 1} does not name three of the ${vertices.length} vertices`);
  }
  if (!Array.isArray(values) || values.length !== vertices.length) {
    throw new Error(`${Array.isArray(values) ? values.length : "no"} values for ${vertices.length} vertices`);
  }
  const badValue = values.findIndex((v) => v !== null && !finite(v));
  if (badValue >= 0) throw new Error(`value ${badValue + 1} is not a finite number or null`);
  if (displacement !== undefined && (!Array.isArray(displacement)
      || displacement.length !== vertices.length || !displacement.every(triple))) {
    throw new Error(`"displacement" must hold three finite numbers for each of the ${vertices.length} vertices`);
  }
  // Only vertices of a triangle are on the surface: no other one can be the largest.
  const used = [...new Set(triangles.flat())];
  const known = used.filter((i) => values[i] !== null);
  if (!known.length) throw new Error("no vertex of the surface has a value");
  const top = known.reduce((a, b) => (values[b] > values[a] ? b : a));
  return {
    units, field: name, vertices, triangles, values, displacement, note: typeof note === "string" ? note : "",
    top, largest: values[top], smallest: known.reduce((a, i) => Math.min(a, values[i]), Infinity),
    missing: used.length - known.length,
    moved: displacement ? used.reduce((a, i) => Math.max(a, Math.hypot(...displacement[i])), 0) : 0,
  };
}

function mapTexture(THREE) {
  const canvas = document.createElement("canvas");
  canvas.width = TEXELS;
  canvas.height = 2;
  const context = canvas.getContext("2d");
  const gradient = context.createLinearGradient(0.5, 0, TEXELS - 0.5, 0);
  VIRIDIS.forEach((colour, i) => gradient.addColorStop(i / (VIRIDIS.length - 1), colour));
  context.fillStyle = gradient;
  context.fillRect(0, 0, TEXELS, 1);
  context.fillStyle = NO_VALUE;
  context.fillRect(0, 1, TEXELS, 1);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.flipY = false; // row 0, the map, is v = 0.25
  texture.generateMipmaps = false;
  texture.minFilter = texture.magFilter = THREE.LinearFilter;
  return texture;
}

export class SceneResults {
  static id = "results";
  static keys = {results: "array"};

  static problem(scene) {
    const names = new Set();
    for (const [index, entry] of (scene.results || []).entries()) {
      const at = `result ${index + 1}`;
      if (!object(entry)) return `${at} must be an object`;
      for (const key of ["name", "src"]) {
        if (typeof entry[key] !== "string" || !entry[key]) return `${at}: "${key}" is required`;
      }
      for (const key of ["part", "field"]) {
        if (entry[key] !== undefined && typeof entry[key] !== "string") return `${at}: "${key}" must be a text`;
      }
      for (const key of ["min", "max", "limit"]) {
        if (entry[key] !== undefined && !finite(entry[key])) return `${at}: "${key}" must be a number`;
      }
      if (!/\.json$/i.test(entry.src)) return `${at}: src "${entry.src}" must be a .json file`;
      if (entry.min >= entry.max) return `${at}: "min" must be below "max"`;
      if (entry.name === "none") return `${at}: "none" is the name for no result`;
      if (names.has(entry.name)) return `${at}: the name "${entry.name}" is used twice`;
      names.add(entry.name);
    }
    return null;
  }

  constructor(view) {
    this.view = view;
    this.defs = [];
    this.files = new Map(); // src and field -> {data} or {problem}; empty while loading
    this.shown = null;
    this.probe = null; // {point (of the result mesh), value}
    this.reported = new Set();
    this.select = h("select", {"aria-label": "Result", onchange: () => this.choose(this.select.value || null)});
    this.exaggerate = h("button", {
      type: "button", "aria-pressed": "false", title: "Draw the displacement larger than it is",
      onclick: () => this.toggleExaggerate(),
    }, "Exaggerate");
    this.controls = h("span", {class: "group result-tools"},
      h("span", {class: "with-label"}, h("span", {class: "group-label"}, "Results"), this.select),
      this.exaggerate);
    this.card = h("div", {class: "result-card", role: "group", "aria-label": "Colour scale", hidden: true});
    this.marker = h("div", {class: "result-max", hidden: true}, h("span", {class: "dot"}), h("span"));
    this.tip = h("div", {class: "result-tip", role: "status", hidden: true});
    view.viewer.append(this.card, this.marker, this.tip);
    this.pointer = null; // where the pointer rests on the view
    this.onMove = (event) => {
      this.pointer = [event.clientX, event.clientY];
      if (!event.buttons) this.probeAt(...this.pointer);
    };
    this.onLeave = () => {
      this.pointer = null;
      this.setProbe(null);
    };
    view.canvas.addEventListener("pointermove", this.onMove);
    view.canvas.addEventListener("pointerleave", this.onLeave);
    this.onFile = (event) => this.fileChanged(event.detail.path);
    document.addEventListener("agentcanvas:file-changed", this.onFile);
  }

  get choice() {
    return this.view.state.results || {};
  }

  // The chosen entry of the config: the first one until the owner picks another or none.
  get chosen() {
    const {name} = this.choice;
    if (name === null) return null;
    return this.defs.find((def) => def.name === name) || this.defs[0] || null;
  }

  // Enter at the centre cross reads a value while a result is shown.
  get probing() {
    return Boolean(this.shown);
  }

  choose(name) {
    this.view.state.results = {...this.choice, name};
    this.setProbe(null);
    this.update();
    this.view.draw();
  }

  toggleExaggerate() {
    if (!this.shown?.data.moved) return;
    this.view.state.results = {...this.choice, exaggerate: !this.choice.exaggerate};
    this.setProbe(null);
    this.update();
    this.view.draw();
  }

  key(name) {
    if (name === "results" && this.defs.length) {
      const order = [...this.defs.map((def) => def.name), null];
      this.choose(order[(order.indexOf(this.chosen?.name ?? null) + 1) % order.length]);
      return true;
    }
    if (name !== "results.exaggerate") return false;
    this.toggleExaggerate();
    return true;
  }

  capture() {
    if (!this.defs.length) return {};
    return {result: this.chosen?.name ?? "none", exaggerate: Boolean(this.choice.exaggerate)};
  }

  restore({result, exaggerate}) {
    if (result === undefined && exaggerate === undefined) return;
    const name = result === undefined ? this.choice.name : result === "none" ? null : result;
    this.view.state.results = {name, exaggerate: exaggerate ?? this.choice.exaggerate};
    this.setProbe(null);
    this.update();
  }

  configure(scene) {
    this.defs = scene.results || [];
    this.select.replaceChildren(
      ...this.defs.map((def) => h("option", {value: def.name}, def.name)), h("option", {value: ""}, "none"));
    if (!this.defs.length) this.controls.remove(); // only a scene with results has the control
    else if (!this.controls.isConnected) this.view.tools.view.prepend(this.controls);
    this.update();
  }

  partsChanged() {
    this.update();
  }

  load(def) {
    const key = JSON.stringify([def.src, def.field]);
    let file = this.files.get(key);
    if (file) return file;
    file = {src: def.src};
    this.files.set(key, file);
    const {view} = this;
    view.loading += 1;
    view.viewer.classList.remove("ready");
    this.fetch(def).then((data) => { file.data = data; }, (error) => { file.problem = error.message; })
      .then(() => {
        view.loading -= 1;
        if (!view.renderer) return;
        view.partsChanged();
        if (view.loading) return;
        view.viewer.classList.add("ready");
        view._notifyIdle();
      });
    return file;
  }

  async fetch(def) {
    const response = await fetch(new URL(def.src, document.baseURI), {cache: "no-store"});
    if (!response.ok) throw new Error(`could not read ${def.src} (${response.status})`);
    let json;
    try {
      json = await response.json();
    } catch (error) {
      throw new Error(`${def.src} is not valid JSON (NaN and Infinity are not JSON; write null for no value)`);
    }
    return readResult(json, def.field);
  }

  fileChanged(path) {
    if (typeof path !== "string") return;
    let found = false;
    for (const [key, file] of this.files) {
      const resolved = decodeURIComponent(new URL(file.src, document.baseURI).pathname);
      if (resolved.endsWith("/" + path)) found = this.files.delete(key);
    }
    if (found) this.update();
  }

  report(def, problem) {
    const text = `canvas-scene: result "${def.name}": ${problem}`;
    if (this.reported.has(text)) return;
    this.reported.add(text);
    window.agentCanvas.report("error", {
      source: "block", message: text, line: null,
      canvas_id: this.view.getAttribute("data-canvas-id") || null,
    });
  }

  // Bring mesh, paint of the parts, controls and scale in line with the choice.
  update() {
    const def = this.chosen;
    this.select.value = def ? def.name : "";
    const file = def && this.load(def);
    let problem = file?.problem;
    const data = file?.data;
    if (data) {
      const low = def.min ?? data.smallest;
      const high = def.max ?? data.largest;
      if (low > high) problem = `"min" ${low} is above "max" or the largest value ${high}`;
    }
    const again = !problem && !data && def && this.shown?.def.name === def.name;
    if (again) return; // a rewritten file: the old result stays until the new one is read
    if (problem || !data) {
      this.clear();
      this.card.hidden = !problem;
      if (problem) {
        this.report(def, problem);
        this.card.replaceChildren(h("p", {class: "result-problem"}, `${def.name}: ${problem}`));
      }
    } else {
      this.show(def, data);
    }
    this.exaggerate.hidden = !this.shown?.data.moved;
    this.exaggerate.setAttribute("aria-pressed", String(Boolean(this.choice.exaggerate)));
  }

  show(def, data) {
    const {view} = this;
    const low = def.min ?? data.smallest;
    const high = def.max ?? data.largest;
    const key = JSON.stringify([def, low, high]);
    if (this.shown?.data !== data || this.shown.key !== key) {
      this.clear();
      this.shown = this.build(data, low, high);
      Object.assign(this.shown, {key, def});
    }
    const targets = def.part === undefined ? [] : view.parts.filter((part) => isNamed([def.part], part));
    for (const part of view.parts) {
      view.setPaint("results", part, targets.includes(part) ? {hidden: true} : OTHERS);
    }
    view.syncSection(); // see-through parts lose their cut faces
    this.shown.targets = targets;
    const unknown = def.part !== undefined && !targets.length && !view.loading
      ? `no part called "${def.part}" in this scene` : null;
    if (unknown) this.report(def, unknown);
    this.deform(this.choice.exaggerate && data.moved ? this.factor(data) : null);
    this.writeCard(def, data, low, high, unknown);
    if (this.pointer && !this.probe) this.probeAt(...this.pointer);
  }

  // In the full view the scale stands under the bars that reach over it.
  placeCard() {
    const {view} = this;
    if (this.card.hidden) return;
    if (!view.isFull) {
      this.card.style.top = this.card.style.maxHeight = "";
      return;
    }
    view.feature("tabs").place();
    const base = view.viewer.getBoundingClientRect();
    const right = this.card.offsetLeft + this.card.offsetWidth + 8;
    const bars = [...view.viewWrapper.querySelectorAll(".bar-view, .view-tabs, .viewer > .enlarge")]
      .map((node) => node.getBoundingClientRect())
      .filter((r) => r.width && r.left - base.left < right);
    const top = Math.max(12, ...bars.map((r) => r.bottom - base.top + 8));
    this.card.style.top = `${top}px`;
    this.card.style.maxHeight = `${view.viewer.clientHeight - top - 110}px`;
  }

  build(data, low, high) {
    const {THREE} = this.view;
    const corners = data.triangles.length * 3;
    const base = new Float32Array(corners * 3);
    const uv = new Float32Array(corners * 2);
    data.triangles.forEach((triangle, t) => {
      const grey = triangle.some((i) => data.values[i] === null);
      triangle.forEach((i, c) => {
        const at = t * 3 + c;
        base.set(data.vertices[i], at * 3);
        const share = grey ? 0 : high > low ? (data.values[i] - low) / (high - low) : 0.5;
        uv[at * 2] = (0.5 + share * (TEXELS - 1)) / TEXELS;
        uv[at * 2 + 1] = grey ? 0.75 : 0.25;
      });
    });
    const box = new THREE.Box3().setFromArray(base);
    const topAt = data.triangles.findIndex((t) => t.includes(data.top));
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(base.slice(), 3));
    geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      map: mapTexture(THREE), side: THREE.DoubleSide, toneMapped: false,
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
    }));
    const lines = (opacity) => new THREE.LineSegments(
      new THREE.BufferGeometry(), new THREE.LineBasicMaterial({transparent: true, opacity}));
    const edges = lines(0.6);
    const outline = lines(0.8);
    outline.geometry = new THREE.EdgesGeometry(geometry, EDGE_ANGLE);
    const group = new THREE.Group();
    group.matrixAutoUpdate = false;
    group.add(mesh, edges, outline);
    this.view.overlay.add(group);
    return {
      data, base, box, group, mesh, edges, outline, factor: undefined,
      top: topAt * 3 + data.triangles[topAt].indexOf(data.top), // the corner of the largest value
    };
  }

  // The factor follows the size of the model as the file has it, not of a moved one.
  factor(data) {
    const {THREE} = this.view;
    const box = this.shown.box.clone();
    for (const part of this.view.parts) if (part.homeBox) box.union(part.homeBox);
    return roundFactor((SHAPE_SHARE * box.getSize(new THREE.Vector3()).length()) / data.moved);
  }

  // Draw the true shape (``factor`` null) or the displaced one.
  deform(factor) {
    const {shown, view} = this;
    const {THREE} = view;
    const {geometry} = shown.mesh;
    if (shown.factor !== factor) {
      shown.factor = factor;
      const position = geometry.attributes.position;
      position.array.set(shown.base);
      if (factor !== null) {
        shown.data.triangles.flat().forEach((i, at) => {
          shown.data.displacement[i].forEach((d, axis) => { position.array[at * 3 + axis] += factor * d; });
        });
      }
      position.needsUpdate = true;
      geometry.computeBoundingSphere();
      geometry.computeBoundingBox();
      shown.edges.geometry.dispose();
      shown.edges.geometry = new THREE.EdgesGeometry(geometry, EDGE_ANGLE);
    }
    shown.outline.visible = factor !== null;
    const line = view.isDark ? "#e6edf3" : "#1f2328";
    shown.outline.material.color.set(line);
    shown.edges.material.color.set("#14171c");
  }

  writeCard(def, data, low, high, unknown) {
    const unit = data.units ? ` ${data.units}` : "";
    const span = high - low;
    const bar = h("div", {class: "result-bar"});
    bar.style.background = span > 0 ? `linear-gradient(to top, ${VIRIDIS.join(", ")})` : VIRIDIS[4];
    const labels = ticks(low, high).map((value) => {
      const label = h("span", {class: "result-tick"}, number(value));
      label.style.bottom = `${span > 0 ? ((value - low) / span) * 100 : 50}%`;
      return label;
    });
    const line = (text, extra) => h("p", {class: extra}, text);
    const hidden = this.shown.targets.length && !this.shown.targets.some((part) => this.view.isShown(part));
    const lines = [
      h("div", {class: "result-title"}, `${def.name}${data.units ? ` (${data.units})` : ""}`),
      data.field && data.field !== def.name ? line(data.field) : null,
      data.largest > high ? line(`▲ up to ${number(data.largest)}`) : null,
      h("div", {class: "result-scale"}, bar, ...labels),
      data.smallest < low ? line(`▼ down to ${number(data.smallest)}`) : null,
      line(`largest ${beside(data.largest, def.limit)}${unit}`
        + (def.limit === undefined ? "" : `, limit ${def.limit}${unit}`), "result-largest"),
      data.smallest < 0 ? line(`smallest ${number(data.smallest)}${unit}`) : null,
      data.missing ? line(`${data.missing} point${data.missing > 1 ? "s have" : " has"} no value (grey)`) : null,
      this.shown.factor !== null ? line(`deformation x${this.shown.factor}`, "result-factor") : null,
      hidden ? line(`${def.part} is hidden`) : null,
      unknown ? line(unknown, "result-problem") : null,
      data.note ? line(data.note, "result-note") : null,
    ];
    this.card.replaceChildren(...lines.filter(Boolean));
    this.card.hidden = false;
    this.marker.lastChild.textContent = `${beside(data.largest, def.limit)}${unit}`;
  }

  // The value of the surface at a pixel of the window, or nothing.
  probeAt(x, y) {
    if (!this.shown) return;
    const {view, shown} = this;
    const {THREE} = view;
    const rect = view.canvas.getBoundingClientRect();
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(new THREE.Vector2(
      ((x - rect.left) / rect.width) * 2 - 1, -((y - rect.top) / rect.height) * 2 + 1), view.camera);
    const cutting = view.cutOn.value > 0.5;
    const hit = shown.group.visible && raycaster.intersectObject(shown.mesh, false)
      .find((found) => !cutting || view.plane.distanceToPoint(found.point) >= 0);
    if (!hit) {
      this.setProbe(null);
      return;
    }
    const at = hit.faceIndex * 3;
    const position = shown.mesh.geometry.attributes.position;
    const [a, b, c] = [0, 1, 2].map((i) => new THREE.Vector3().fromBufferAttribute(position, at + i));
    const local = shown.mesh.worldToLocal(hit.point.clone());
    const weights = THREE.Triangle.getBarycoord(local, a, b, c, new THREE.Vector3()).toArray();
    const values = shown.data.triangles[hit.faceIndex].map((i) => shown.data.values[i]);
    const value = values.includes(null) ? null : values.reduce((sum, v, i) => sum + v * weights[i], 0);
    this.setProbe({point: local, value});
  }

  setProbe(probe) {
    this.probe = probe;
    if (probe) {
      const unit = this.shown.data.units ? ` ${this.shown.data.units}` : "";
      this.tip.textContent = probe.value === null ? "no value" : `${number(probe.value, 4)}${unit}`;
    }
    this.place();
  }

  // Enter at the centre cross, and a click with no tool.
  click(picked, event) {
    this.probeAt(event.clientX, event.clientY);
    return true;
  }

  // Put an overlay element on a point of the result mesh; hidden where it is cut away.
  put(element, local) {
    const {view} = this;
    const point = local && this.shown.mesh.localToWorld(local.clone());
    const cut = point && view.cutOn.value > 0.5 && view.plane.distanceToPoint(point) < 0;
    const p = point && point.clone().project(view.camera);
    element.hidden = !point || cut || !this.shown.group.visible
      || Math.abs(p.x) > 1 || Math.abs(p.y) > 1 || p.z > 1;
    if (element.hidden) return;
    element.style.left = `${((p.x + 1) / 2) * view.viewer.clientWidth}px`;
    element.style.top = `${((1 - p.y) / 2) * view.viewer.clientHeight}px`;
  }

  place() {
    const {shown} = this;
    if (!shown) {
      this.marker.hidden = this.tip.hidden = true;
      return;
    }
    this.put(this.marker, new this.view.THREE.Vector3().fromBufferAttribute(
      shown.mesh.geometry.attributes.position, shown.top));
    this.put(this.tip, this.probe && this.probe.point);
  }

  // Follow the part that the result replaces: where it is moved, and whether it is shown.
  frame() {
    const {shown, view} = this;
    if (shown) {
      const {targets = []} = shown;
      shown.group.matrix.identity();
      if (targets[0]?.moved) shown.group.matrix.copy(targets[0].moved);
      shown.group.visible = !targets.length || targets.some((part) => view.isShown(part));
      shown.group.updateMatrixWorld(true);
      const edges = view.feature("look")?.on("edges");
      shown.edges.visible = Boolean(edges);
    }
    this.placeCard();
    this.place();
  }

  // Take the result off the model and give the parts back their own look.
  clear() {
    if (!this.shown) return;
    for (const part of this.view.parts) this.view.setPaint("results", part, null);
    this.drop();
    this.view.syncSection();
  }

  drop() {
    this.view.overlay.remove(this.shown.group);
    disposeObject(this.shown.group);
    this.shown = this.probe = null;
    this.marker.hidden = this.tip.hidden = true;
  }

  dispose() {
    if (this.shown) this.drop();
    this.view.canvas.removeEventListener("pointermove", this.onMove);
    this.view.canvas.removeEventListener("pointerleave", this.onLeave);
    document.removeEventListener("agentcanvas:file-changed", this.onFile);
    for (const element of [this.controls, this.card, this.marker, this.tip]) element.remove();
  }
}
