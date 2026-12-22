// canvas-scene: a multi-part 3D viewer (STL, STEP, GLB) with a part list, view
// buttons, a section plane and a mark mode (SCN-01 to SCN-08). Parts load in
// parallel and appear as they arrive; the camera, section and per-part settings
// live in ``this.state`` (the element), so they survive page updates (SCN-06).
import { CanvasBlock, checkSchema, h, latchWheel } from "./base.js";
import { markSprite, round } from "./model.js";
import { FEATURES, featureKeys, featurePartProblem, featureProblem } from "./scene-features.js";
import { PartList } from "./scene-list.js";
import { isNamed, kindOf } from "./scene-names.js";
import {
  fetchBytes, loadSceneLibs, parseFile, disposeObject, enclosed, extensionOf, isClosed, readManifest,
} from "./scene-load.js";
import { paintShapes } from "./scene-paint.js";
import { sceneSheet } from "./scene-style.js";
import { SceneTools } from "./scene-tools.js";
import { readVersions } from "./scene-versions.js";
import { sheet } from "./style.js";

const PART_EXTENSIONS = [".stl", ".step", ".stp", ".glb"];
const HEX = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;
const DEFAULT_HEIGHT = 480;
const CLICK_DISTANCE = 4; // px between press and release that still counts as a click
const FILL = 0.82; // share of the limiting view dimension that the parts fill
const CUT_TRACE = 3e-6; // offset of the drawn section plane from its value, as a share of the model diagonal
const CAP_LIGHTEN = 0.3; // how far the cut faces are lightened towards white
const HATCH_SPACING = 0.35; // hatch line spacing on a cut face, as a share of the part's mean wall
// Distinct, muted colours for parts that have none of their own (light and dark).
const PALETTE = [
  "#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1", "#9c755f",
];
const VIEWS = {
  z: {iso: [1, -1, 0.8], top: [0, -0.001, 1], front: [0, -1, 0], side: [1, 0, 0]},
  y: {iso: [1, 0.8, 1], top: [0, 1, 0.001], front: [0, 0, 1], side: [1, 0, 0]},
};
const AXES = ["x", "y", "z"];
const MOVES = ["motion", "explode"]; // sources of part movements, the first applied first
const FIELD = 40; // vertical field of view of the camera with perspective, degrees
const LONG_LIST = 25; // rows above which the groups of the parts list start folded
const SEE_THROUGH = 0.25; // opacity that the see-through button gives a part or group
const SCENE_KEYS = {
  parts: "array", units: "string", height: "number", up: "z|y", full: "boolean", ...featureKeys(),
};
const ENLARGE_ICON = '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" '
  + 'stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
  + '<path d="M9.5 2.5h4v4 M13.5 2.5 9 7 M6.5 13.5h-4v-4 M2.5 13.5 7 9"/></svg>';

const stem = (src) => {
  const name = decodeURIComponent(new URL(src, document.baseURI).pathname).split("/").pop();
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(0, dot) : name;
};

const lighten = (rgb) => [rgb.r, rgb.g, rgb.b].map((c) => c + (1 - c) * CAP_LIGHTEN);
const noRaycast = () => {};

// A small repeating tile of one diagonal line (white elsewhere), multiplied with the cap colour.
function hatchTexture(THREE) {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const context = canvas.getContext("2d");
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, size, size);
  context.strokeStyle = "#7a7a7a";
  context.lineWidth = 11;
  context.beginPath();
  for (const offset of [-size, 0, size]) { // longer than the tile, so that it repeats without a seam
    context.moveTo(offset - size, 2 * size);
    context.lineTo(offset + 2 * size, -size);
  }
  context.stroke();
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.anisotropy = 8; // clear lines also on a face seen from the side
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/** Problem text for one part entry of the config, or null. */
function partProblem(part) {
  if (part === null || typeof part !== "object" || Array.isArray(part)) {
    return "must be an object";
  }
  const problem = checkSchema(part, {
    src: "string!", name: "string", group: "string", colour: "string",
    opacity: "number", visible: "boolean", split: "boolean", groups: "object",
    ...featureKeys("partKeys"),
  });
  if (problem) return problem.replace("config key", "key");
  const extension = extensionOf(part.src);
  if (!PART_EXTENSIONS.includes(extension)) {
    return `src "${part.src}" must be an .stl, .step, .stp or .glb file`;
  }
  if (part.colour !== undefined && !HEX.test(part.colour)) {
    return `colour "${part.colour}" must be a CSS hex colour such as #2a9d8f`;
  }
  if (part.opacity !== undefined && (part.opacity < 0 || part.opacity > 1)) {
    return `opacity ${part.opacity} must be between 0 and 1`;
  }
  if (part.split && ![".step", ".stp"].includes(extension)) {
    return `split only works for STEP files, not ${part.src}`;
  }
  if (part.groups && !(part.split && Object.values(part.groups).every(
    (names) => Array.isArray(names) && names.every((name) => typeof name === "string")))) {
    return '"groups" must be {"group": ["part name", ...]}, for a split file';
  }
  return null;
}

/** Problem text for a list of part entries, or null. */
function partsProblem(parts) {
  if (!Array.isArray(parts) || !parts.length) return '"parts" must list at least one part';
  for (const [index, part] of parts.entries()) {
    const problem = partProblem(part) || featurePartProblem(part);
    if (problem) return `part ${index + 1}: ${problem}`;
  }
  return null;
}

/** Problem text for a complete scene config (``parts`` or ``versions`` present), or null. */
function sceneProblem(config) {
  if (config.height !== undefined && config.height < 80) return '"height" must be at least 80';
  return (config.versions ? null : partsProblem(config.parts))
    || featureProblem({...config, parts: config.parts || []}, partsProblem);
}

// The part entries with defaults filled in and unique names. ``version`` is the name of
// the model version that lists them (SCN-18); its parts are found again in the other
// versions by group and name. The group of a split file is by default its file name, which
// differs between versions: there the files count by their order.
function normaliseParts(parts, version) {
  const seen = new Map();
  let files = 0;
  return parts.map((raw, index) => {
    let name = raw.name || stem(raw.src);
    const count = (seen.get(name) || 0) + 1;
    seen.set(name, count);
    if (count > 1) name = `${name} (${count})`;
    const match = raw.group || (raw.split ? `file ${files += 1}` : "");
    return {
      src: raw.src, name, group: raw.group || null, colour: raw.colour || null,
      opacity: raw.opacity ?? 1, visible: raw.visible ?? true, split: Boolean(raw.split),
      key: `${raw.src}|${name}|${raw.split ? "split" : ""}`
        + (version === undefined ? "" : `|${match}|${version}`),
      raw, version, match, index,
    };
  });
}

// The id under which a part's settings are kept; the versions of a model share them.
const partId = (cfg, name, own) => (cfg.version === undefined ? own : `${cfg.match}|${name}`);

export class CanvasScene extends CanvasBlock {
  static schema = {...SCENE_KEYS, src: "string"};
  static inPlace = true;

  constructor() {
    super();
    this.entries = [];
    this.loading = 0;
    this.reported = new Set();
    this.disposed = false;
    this.renderer = null;
    this.features = [];
    this.states = this.attachInternals().states;
  }

  connectedCallback() {
    if (this.disposed) {
      // Moved in the DOM: the GPU resources are gone, build the view again.
      this.disposed = false;
      this._config = undefined;
    }
    super.connectedCallback();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this.teardown();
  }

  get renderIdle() {
    return super.renderIdle && this.loading === 0;
  }

  validate(config) {
    if (config.parts === undefined && config.versions === undefined) {
      if (config.src === undefined) return 'config needs "parts" or "src" (a manifest .json file)';
      return extensionOf(config.src) === ".json" ? null : `src "${config.src}" must be a .json manifest`;
    }
    return sceneProblem(config);
  }

  // ---- config and manifest (SCN-01) ------------------------------------------------

  async resolveScene(config) {
    const manifest = config.parts === undefined && config.src !== undefined
      ? await readManifest(config.src) : {};
    const scene = {...manifest, parts: config.parts ?? manifest.parts, lists: null};
    for (const key of Object.keys(SCENE_KEYS)) {
      if (config[key] !== undefined) scene[key] = config[key];
    }
    const problem = checkSchema(scene, SCENE_KEYS) || sceneProblem(scene);
    if (problem) throw new Error(config.parts === undefined ? `manifest ${config.src}: ${problem}` : problem);
    if (scene.versions) await this.loadVersions(scene);
    return scene;
  }

  // Add the part lists of the versions the owner has chosen to ``scene`` (SCN-18).
  loadVersions(scene) {
    return readVersions(scene, this.state.versions, partsProblem);
  }

  // ---- rendering ---------------------------------------------------------------------

  async render(config, wrapper) {
    const generation = this._generation;
    const scene = await this.resolveScene(config);
    const libs = await loadSceneLibs();
    if (generation !== this._generation) return; // a newer config is on its way
    const sameView = this.renderer && wrapper === this.viewWrapper;
    if (sameView && (scene.up || "z") === this.up) {
      this.reconcile(scene);
      return;
    }
    this.teardown();
    this.build(libs, scene, wrapper);
  }

  build(libs, scene, wrapper) {
    const {THREE, OrbitControls} = libs;
    this.THREE = THREE;
    this.libs = libs;
    this.up = scene.up || "z";
    this.viewWrapper = wrapper;
    this.shadowRoot.adoptedStyleSheets = [sheet, sceneSheet];
    const state = this.state;
    if (state.up !== this.up) state.view = null; // a camera for the other axis is wrong
    state.up = this.up;
    state.parts = state.parts || {};
    state.section = state.section || {axis: null, value: null, flip: false};
    state.collapsed = state.collapsed || {};
    this.autoFit = !state.view;
    this.cutOn = {value: 0};
    this.plane = new THREE.Plane();
    this.drawnPlane = this.plane.clone(); // what the picture is cut with, see syncSection
    this.hatch = hatchTexture(THREE);
    this.capSlots = 0; // render order: each part's counters, then its cut face

    this.buildDom(wrapper);
    this.attach(wrapper); // the renderer measures the laid-out viewer
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas, antialias: true, preserveDrawingBuffer: true, stencil: true,
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.scene = new THREE.Scene();
    this.lens = new THREE.PerspectiveCamera(FIELD, 1, 0.1, 1000);
    this.flat = new THREE.OrthographicCamera(-1, 1, 1, -1, -1000, 1000);
    this.camera = this.lens;
    for (const camera of [this.lens, this.flat]) {
      camera.up.set(0, this.up === "z" ? 0 : 1, this.up === "z" ? 1 : 0);
    }
    this.scene.add(this.camera);
    this.overlay = new THREE.Group(); // helpers of the features: never picked, never fitted
    this.scene.add(this.overlay);
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(0.4, 0.6, 1);
    this.camera.add(key);
    const fill = new THREE.DirectionalLight(0xffffff, 0.6);
    fill.position.set(-0.8, -0.3, -0.6);
    this.camera.add(fill);
    latchWheel(this.canvas);
    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controls.addEventListener("start", () => { this.autoFit = false; });
    this.controls.addEventListener("change", () => this.cameraChanged());
    if (state.view) {
      this.camera.position.fromArray(state.view.position);
      this.controls.target.fromArray(state.view.target);
      this.controls.update();
    }
    this.full = Boolean(scene.full);
    this.features = FEATURES.map((Feature) => new Feature(this));
    this.tools.build(this.features.flatMap((feature) => (feature.tools ? feature.tools() : [])));
    this.watchScheme();
    this.watchSize();
    this.bindMarking();
    this.markSprites = [];
    this.restoreMarks();
    this.setMarking(Boolean(state.marking));
    this.resize();
    this.reconcile(scene);
    this.viewer.classList.add("interactive");
  }

  buildDom(wrapper) {
    this.canvas = h("canvas", {tabindex: "0", "aria-label": "3D view"});
    this.cross = h("div", {class: "pick-cross", hidden: true, "aria-hidden": "true"});
    this.status = h("div", {class: "scene-status", role: "status", hidden: true});
    this.enlarge = h("button", {
      type: "button", class: "enlarge", title: "Full view", "aria-label": "Full view",
      onclick: () => this.setEnlarged(!this.state.enlarged),
    });
    this.enlarge.innerHTML = ENLARGE_ICON;
    this.viewer = h("div", {class: "viewer"}, this.canvas, this.cross, this.status, this.enlarge);
    this.tools = new SceneTools();
    this.list = new PartList({
      setVisible: (ids, visible) => this.patchParts(ids, {visible}),
      setOpacity: (ids, opacity) => this.patchParts(ids, {opacity}),
      setColour: (id, colour) => this.patchParts([id], {colour}),
      seeThrough: (ids) => this.toggleSeeThrough(ids),
      fold: () => this.foldList(!this.state.listFolded),
      toggleGroup: (name) => {
        this.state.collapsed[name] = !this.isCollapsed(name);
        this.syncList();
      },
    });
    this.sizeNote = h("span", {class: "size-note muted"});
    this.sideBox = h("div", {class: "scene-side"}, this.list.element);
    wrapper.className = "block scene";
    wrapper.replaceChildren(
      h("div", {class: "scene-main"}, this.viewer, this.buildTools()),
      this.sideBox);
  }

  buildTools() {
    const button = (label, onclick, extra) => h("button", {type: "button", onclick, ...extra}, label);
    const views = ["iso", "top", "front", "side"].map(
      (name) => button(name, () => this.setView(name), {"aria-label": `${name} view`}));
    const view = h("div", {class: "group", role: "group", "aria-label": "View"},
      h("span", {class: "group-label"}, "View"), ...views,
      button("reset", () => this.resetView(), {title: "Back to the initial camera"}),
      button("fit", () => this.fitVisible(), {title: "Fit the visible parts"}));
    this.axisButtons = {};
    const axes = [null, ...AXES].map((axis) => {
      const node = button(axis ? axis.toUpperCase() : "off", () => this.setSectionAxis(axis), {
        "aria-pressed": "false", "aria-label": axis ? `Section plane ${axis.toUpperCase()}` : "Section off",
      });
      this.axisButtons[axis] = node;
      return node;
    });
    this.sectionSlider = h("input", {
      type: "range", min: "0", max: "1000", value: "500", "aria-label": "Section position",
    });
    this.sectionSlider.addEventListener("input", () => this.moveSection());
    this.sectionValue = h("span", {class: "section-value"});
    this.flipButton = button("flip", () => this.flipSection(), {title: "Keep the other side"});
    this.sectionExtra = h("span", {class: "section-extra", hidden: true},
      this.sectionSlider, this.sectionValue, this.flipButton);
    this.sectionBox = h("div", {class: "group", role: "group", "aria-label": "Section plane"},
      h("span", {class: "with-label"}, h("span", {class: "group-label"}, "Section"), axes[0]),
      ...axes.slice(1), this.sectionExtra);
    this.markToggle = button("Mark", () => this.setMarking(!this.state.marking), {
      class: "mark-toggle", "aria-pressed": "false",
    });
    const marks = h("div", {class: "group"}, this.markToggle,
      button("Clear marks", () => this.clearMarks()));
    return h("div", {class: "scene-tools"},
      h("div", {class: "bar bar-view"}, view, this.tools.view, this.sectionBox),
      h("div", {class: "bar bar-use"}, this.tools.use, marks), this.sizeNote);
  }

  // ---- full view (SCN-10) -------------------------------------------------------------

  /** True while the view fills the window: a full page, or a small view enlarged. */
  get isFull() {
    return Boolean(this.full || this.state.enlarged);
  }

  setEnlarged(on) {
    if (this.full) return;
    this.state.enlarged = on;
    this.applyFull();
    this.fitVisible();
  }

  applyFull() {
    const full = this.isFull;
    this.viewWrapper.classList.toggle("full", full);
    this.viewWrapper.classList.toggle("page", this.full);
    if (full) this.states.add("full");
    else this.states.delete("full");
    this.viewWrapper.classList.toggle("list-folded", Boolean(this.state.listFolded));
    this.viewer.style.height = full ? "" : `${this.height}px`;
    this.enlarge.hidden = this.full;
    this.enlarge.setAttribute("aria-pressed", String(full));
    this.enlarge.title = full ? "Back to the page" : "Full view";
    this.tools.open(null);
    this.resize();
    for (const feature of this.features) if (feature.configure) feature.configure(this.config);
    this.syncTools();
    this.draw();
  }

  // The part of the view that bars, tabs, parts list and colour scale leave free, in pixels.
  get free() {
    const {clientWidth: right, clientHeight: bottom} = this.viewer;
    const free = {left: 0, top: 0, right, bottom};
    const base = this.viewer.getBoundingClientRect();
    const box = (selector) => {
      const r = this.viewWrapper.querySelector(selector).getBoundingClientRect();
      return r.width ? {left: r.left - base.left, right: r.right - base.left,
        top: r.top - base.top, bottom: r.bottom - base.top} : null;
    };
    free.left = box(".result-card")?.right ?? 0;
    if (!this.isFull) return right - free.left < 160 ? {...free, left: 0} : free;
    free.top = Math.max(0, ...[".bar-view", ".view-tabs"].map((bar) => box(bar)?.bottom ?? 0));
    free.bottom = box(".bar-use")?.top ?? bottom;
    if (!this.state.listFolded) free.right = box(".scene-side")?.left ?? right;
    // A window too small for that keeps the whole view.
    const small = free.right - free.left < 160 || free.bottom - free.top < 160;
    return small ? {left: 0, top: 0, right, bottom} : free;
  }

  // Pixels from the middle of the view to the middle of its free part.
  get freeMiddle() {
    const {left, top, right, bottom} = this.free;
    return [(left + right - this.viewer.clientWidth) / 2, (top + bottom - this.viewer.clientHeight) / 2];
  }

  foldList(folded) {
    this.state.listFolded = folded;
    this.viewWrapper.classList.toggle("list-folded", folded);
    this.list.setFolded(folded);
    this.shapeCamera();
    this.draw();
  }

  syncTools() {
    this.tools.sync();
  }

  // One click between see-through and the opacity before it, for a part or a whole group.
  toggleSeeThrough(ids) {
    const parts = this.parts.filter((part) => ids.includes(part.id));
    const all = parts.every((part) => this.setting(part, "opacity") < 1);
    this.patchParts(ids, {opacity: all ? 1 : SEE_THROUGH});
  }

  // ---- perspective (SCN-09) -------------------------------------------------------------

  setPerspective(on) {
    const next = on ? this.lens : this.flat;
    if (next === this.camera) return;
    const {target} = this.controls;
    if (on) {
      // The distance at which the lens shows the same height as the flat view did.
      const direction = this.flat.position.clone().sub(target).normalize();
      const height = (this.flat.top - this.flat.bottom) / this.flat.zoom;
      this.lens.position.copy(target).addScaledVector(
        direction, height / 2 / Math.tan((FIELD * Math.PI) / 360));
    } else {
      this.flat.position.copy(this.lens.position);
      this.flat.zoom = 1;
    }
    next.quaternion.copy(this.camera.quaternion);
    this.scene.remove(this.camera);
    next.add(...this.camera.children);
    this.scene.add(next);
    this.camera = next;
    this.controls.object = next;
    this.shapeCamera();
    this.controls.update();
  }

  // Fit the frustum to the view's proportions; the flat one shows, at zoom 1, the height
  // that the lens sees at the orbit target.
  shapeCamera() {
    this.lens.aspect = this.aspect || 1;
    // Move the picture to the middle of the part of the view that stays free.
    const width = this.viewer.clientWidth;
    const height = this.viewer.clientHeight;
    const [x, y] = this.freeMiddle;
    this.shaped = `${x} ${y}`;
    this.viewer.style.setProperty("--free-left", `${this.free.left}px`);
    for (const camera of [this.lens, this.flat]) {
      if ((x || y) && width && height) {
        camera.setViewOffset(width, height, -x, -y, width, height);
      } else camera.clearViewOffset();
    }
    this.lens.updateProjectionMatrix();
    const half = this.flat.position.distanceTo(this.controls.target)
      * Math.tan((FIELD * Math.PI) / 360) || 1;
    Object.assign(this.flat, {
      left: -half * this.lens.aspect, right: half * this.lens.aspect, top: half, bottom: -half,
    });
    this.flat.updateProjectionMatrix();
  }

  // ---- parts and entries ------------------------------------------------------------

  /** All rows of the part list, in config order: of the versions on screen (SCN-18). */
  get parts() {
    const all = this.entries.flatMap((entry) => entry.parts);
    const versions = this.feature("versions");
    return versions ? versions.onScreen(all) : all;
  }

  /** A plain description of every part, for tests and tools. */
  partInfo() {
    return this.parts.map((part) => ({
      id: part.id, name: part.name, group: part.group, status: part.status,
      visible: this.setting(part, "visible"), opacity: this.setting(part, "opacity"),
      colour: this.colourOf(part), error: part.error,
    }));
  }

  makePart(entry, id, name, group) {
    return {
      entry, id, name, group, status: "pending", progress: 0, error: null,
      offsets: new Map(), paints: new Map(), home: null, homeBox: null,
      object: null, materials: [], box: null, native: null, cap: null, counters: [],
    };
  }

  newEntry(cfg) {
    const entry = {cfg, index: cfg.index, parts: [], promise: null};
    entry.parts = [this.placeholder(entry)];
    return entry;
  }

  placeholder(entry) {
    const {cfg} = entry;
    return this.makePart(entry, partId(cfg, cfg.name, cfg.key), cfg.name, cfg.group);
  }

  // Bring the entries in line with ``scene``; loaded parts and settings stay.
  reconcile(scene) {
    const wanted = (scene.lists || [scene]).flatMap(
      ({parts, version}) => normaliseParts(parts, version));
    const old = new Map(this.entries.map((entry) => [entry.cfg.key, entry]));
    this.entries = wanted.map((cfg) => {
      const entry = old.get(cfg.key);
      old.delete(cfg.key);
      if (!entry) return this.newEntry(cfg);
      entry.cfg = cfg;
      entry.index = cfg.index;
      for (const part of entry.parts) {
        part.group = cfg.split ? this.groupOf(cfg, part.name) : cfg.group;
      }
      return entry;
    });
    for (const entry of old.values()) this.removeEntry(entry);
    this.units = scene.units || "";
    this.height = scene.height || DEFAULT_HEIGHT;
    this.config = scene;
    this.full = Boolean(scene.full);
    this.list.element.style.setProperty("--scene-height", `${this.height}px`);
    for (const part of this.parts) this.applyPart(part);
    for (const entry of this.entries) this.loadIfWanted(entry);
    this.applyFull();
    this.list.setFolded(Boolean(this.state.listFolded));
    this.partsChanged();
  }

  loadIfWanted(entry) {
    if (entry.promise) return;
    if (entry.parts.some((part) => this.setting(part, "visible"))) this.startLoad(entry);
  }

  removeEntry(entry) {
    entry.removed = true;
    for (const part of entry.parts) this.removePartObject(part);
  }

  removePartObject(part) {
    if (!part.object) return;
    this.scene.remove(part.object);
    disposeObject(part.object);
    part.object = null;
    part.materials = [];
    part.cap = null;
    part.counters = [];
  }

  // ---- loading (SCN-05) ----------------------------------------------------------------

  startLoad(entry) {
    this.loading += 1;
    for (const part of entry.parts) {
      part.status = "loading";
      part.progress = 0;
      part.error = null;
    }
    entry.promise = this.loadEntry(entry).finally(() => {
      this.loading -= 1;
      this.partsChanged();
      if (this.loading === 0) {
        this.checkNames();
        this.viewer.classList.add("ready");
        this._notifyIdle();
      }
    });
    this.viewer.classList.remove("ready");
    this.partsChanged();
  }

  async loadEntry(entry) {
    const {src, split} = entry.cfg;
    const url = new URL(src, document.baseURI).href;
    try {
      const bytes = await fetchBytes(url, (fraction) => {
        for (const part of entry.parts) part.progress = fraction ?? 0.5;
        this.syncList();
      });
      const solids = await parseFile(this.libs, src, bytes, split);
      if (entry.removed || !this.renderer) {
        for (const solid of solids) disposeObject(solid.object);
        return;
      }
      this.install(entry, solids);
    } catch (error) {
      if (entry.removed) return;
      this.failEntry(entry, error.message || String(error));
    }
  }

  // Once every split file has its parts: tell the agent about names that fit none of them.
  // Not with versions: a name may belong to one that is not loaded.
  checkNames() {
    if (!this.renderer || this.config.versions || this.entries.some((e) => e.cfg.split && e.parts[0].status !== "ready")) return;
    const names = this.features.flatMap((feature) => (feature.names ? feature.names() : []));
    for (const entry of this.entries) {
      for (const [group, list] of Object.entries(entry.cfg.raw.groups || {})) {
        names.push(...list.map((name) => [`group "${group}"`, name]));
      }
    }
    for (const [where, name] of names) {
      if (!this.parts.some((part) => isNamed([name], part))) {
        this.reportOnce(`canvas-scene: ${where}: no part or group is called "${name}"`);
      }
    }
  }

  failEntry(entry, message) {
    for (const part of entry.parts) {
      part.status = "error";
      part.error = message;
    }
    this.reportOnce(`canvas-scene: part "${entry.cfg.name}": ${message}`);
  }

  reportOnce(text) {
    if (this.reported.has(text)) return;
    this.reported.add(text);
    window.agentCanvas.report("error", {
      source: "block", message: text, line: null,
      canvas_id: this.getAttribute("data-canvas-id") || null,
    });
  }

  // Put the parsed solids in the scene, replacing the placeholder row of a split file.
  install(entry, solids) {
    const {cfg} = entry;
    const placeholder = entry.parts[0];
    let parts;
    if (cfg.split) {
        const seen = new Map();
      parts = solids.map((solid, index) => {
        let name = solid.name || `${cfg.name} ${index + 1}`;
        const count = (seen.get(name) || 0) + 1;
        seen.set(name, count);
        if (count > 1) name = `${name} (${count})`;
        return this.makePart(entry, partId(cfg, name, `${cfg.src}#${name}`), name, this.groupOf(cfg, name));
      });
      this.inheritSettings(placeholder, parts);
      entry.parts = parts;
    } else {
      parts = [placeholder];
    }
    parts.forEach((part, index) => this.fill(part, solids[index], entry));
    this.partsChanged();
    if (this.autoFit) this.fitInitial();
    this.draw();
  }

  // The group of a part of a split file: from ``groups``, else ``group`` or the file name.
  groupOf(cfg, name) {
    const own = Object.entries(cfg.raw.groups || {}).find(([, names]) => isNamed(names, {name}));
    return own ? own[0] : cfg.group || stem(cfg.src);
  }

  // A split file was shown through its placeholder row: its children start shown too.
  inheritSettings(placeholder, children) {
    const settings = this.state.parts[placeholder.id];
    if (!settings) return;
    delete this.state.parts[placeholder.id];
    for (const child of children) {
      this.state.parts[child.id] = {...settings, ...this.state.parts[child.id]};
    }
  }

  fill(part, solid, entry) {
    part.object = solid.object;
    part.status = "ready";
    part.progress = 1;
    const materials = new Set();
    solid.object.traverse((node) => {
      if (!node.isMesh) return;
      node.userData.part = part;
      const list = Array.isArray(node.material) ? node.material : [node.material];
      list.forEach((material) => materials.add(material));
    });
    part.materials = [...materials];
    for (const material of part.materials) this.prepareMaterial(material, entry);
    part.native = part.materials.find((m) => m.userData.native)?.color.clone() || null;
    this.scene.add(part.object);
    part.object.updateMatrixWorld(true);
    part.home = part.object.matrix.clone();
    part.homeBox = new this.THREE.Box3().setFromObject(part.object);
    part.box = part.homeBox.clone();
    this.placePart(part);
    this.addCap(part);
    this.applyPart(part);
  }

  // The cut face of a closed part (stencil method): two invisible copies of each
  // closed mesh count per pixel the surfaces behind the plane (back faces up, front
  // faces down); a hatched quad on the plane fills the pixels where the count is not
  // zero, which is where the plane lies inside the part. The stencil is cleared
  // after each quad, so every part is counted on its own.
  addCap(part) {
    const THREE = this.THREE;
    const closed = [];
    part.object.traverse((node) => { if (node.isMesh && isClosed(node.geometry)) closed.push(node); });
    if (!closed.length) return;
    // The mean wall of the part: 2 V / A is the thickness of a plate and 2/3 R of a ball.
    let volume = 0;
    let area = 0;
    for (const node of closed) {
      const found = enclosed(node.geometry);
      const scale = Math.cbrt(Math.abs(node.matrixWorld.determinant()));
      volume += found.volume * scale ** 3;
      area += found.area * scale ** 2;
    }
    const size = part.homeBox.getSize(new THREE.Vector3()).length();
    part.wall = Math.max((2 * volume) / area, size / 500);
    const order = 1 + 2 * this.capSlots++;
    const counter = (side, op) => new THREE.MeshBasicMaterial({
      side, colorWrite: false, depthWrite: false, depthTest: false, stencilWrite: true,
      stencilFunc: THREE.AlwaysStencilFunc, stencilFail: op, stencilZFail: op, stencilZPass: op,
    });
    const back = counter(THREE.BackSide, THREE.IncrementWrapStencilOp);
    const front = counter(THREE.FrontSide, THREE.DecrementWrapStencilOp);
    for (const node of closed) {
      for (const material of [back, front]) {
        const mesh = new THREE.Mesh(node.geometry, material);
        mesh.renderOrder = order;
        mesh.userData.helper = true;
        mesh.raycast = noRaycast;
        node.add(mesh);
        part.counters.push(mesh);
      }
    }
    const material = new THREE.MeshBasicMaterial({
      map: this.hatch.clone(), side: THREE.DoubleSide, stencilWrite: true,
      stencilFunc: THREE.NotEqualStencilFunc, stencilRef: 0,
    });
    // The quad lies on the plane itself: the section plane must not clip it.
    material.onBeforeCompile = (shader) => {
      shader.fragmentShader = shader.fragmentShader.replace("#include <clipping_planes_fragment>", "");
    };
    const cap = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), material);
    cap.renderOrder = order + 1;
    cap.userData.helper = true;
    cap.frustumCulled = false; // its stencil clear must run every frame
    cap.raycast = noRaycast;
    cap.onAfterRender = (renderer) => renderer.clearStencil();
    part.object.add(cap);
    part.cap = cap;
  }

  // Remember the file's own look and show the inside of a cut shell in a flat colour.
  prepareMaterial(material, entry) {
    const THREE = this.THREE;
    material.userData.nativeColour = material.userData.native ? material.color.clone() : null;
    material.userData.nativeOpacity = material.opacity;
    material.userData.nativeTransparent = material.transparent;
    material.userData.cap = {value: new THREE.Vector3(1, 1, 1)};
    const {cap} = material.userData;
    const cutOn = this.cutOn;
    material.onBeforeCompile = (shader) => {
      shader.uniforms.uCutOn = cutOn;
      shader.uniforms.uCap = cap;
      shader.fragmentShader = "uniform float uCutOn;\nuniform vec3 uCap;\n"
        + shader.fragmentShader.replace("#include <dithering_fragment>",
          "#include <dithering_fragment>\n"
          + "if (uCutOn > 0.5 && !gl_FrontFacing) gl_FragColor.rgb = uCap;");
    };
    material.customProgramCacheKey = () => "canvas-scene-cut";
    material.userData.entryIndex = entry.index;
  }

  // ---- part settings (SCN-02) --------------------------------------------------------------

  setting(part, key) {
    const own = this.state.parts[part.id];
    if (own && own[key] !== undefined) return own[key];
    const {cfg} = part.entry;
    return key === "colour" ? cfg.colour : cfg[key];
  }

  colourOf(part) {
    const chosen = this.setting(part, "colour");
    if (chosen) return chosen;
    if (part.native) return `#${part.native.getHexString()}`;
    return this.paletteColour(part);
  }

  // A part without a colour of its own: one per file; in a split file one per kind of
  // part, where names that differ only in a trailing number are the same kind.
  paletteColour(part) {
    const kind = (p) => kindOf(p.name);
    const {entry} = part;
    const kinds = entry.cfg.split ? [...new Set(entry.parts.map(kind))] : [];
    return PALETTE[(entry.index + Math.max(0, kinds.indexOf(kind(part)))) % PALETTE.length];
  }

  patchParts(ids, patch) {
    const wanted = new Set(ids);
    for (const part of this.parts) {
      if (!wanted.has(part.id)) continue;
      this.state.parts[part.id] = {...this.state.parts[part.id], ...patch};
      this.applyPart(part);
      if (patch.visible) this.loadIfWanted(part.entry);
    }
    this.partsChanged();
  }

  // Push visibility, opacity and colour of ``part`` into its three.js objects.
  applyPart(part) {
    if (!part.object) return;
    const THREE = this.THREE;
    part.object.visible = this.setting(part, "visible") && !this.painted(part, "hidden");
    const opacity = Math.min(this.setting(part, "opacity"), this.painted(part, "opacity") ?? 1);
    const chosen = this.painted(part, "colour") || this.setting(part, "colour");
    for (const material of part.materials) {
      const {nativeColour, nativeOpacity, nativeTransparent} = material.userData;
      const override = chosen || (nativeColour ? null : this.paletteColour(part));
      if (override) material.color.set(override);
      else material.color.copy(nativeColour);
      const effective = nativeOpacity * opacity;
      const transparent = effective < 1 || nativeTransparent;
      if (material.transparent !== transparent) material.needsUpdate = true;
      material.opacity = effective;
      material.transparent = transparent;
      material.depthWrite = effective >= 1;
      material.userData.cap.value.set(...lighten(material.color.getRGB({}, THREE.SRGBColorSpace)));
    }
    if (part.cap) {
      const rgb = new THREE.Color(this.painted(part, "colour") || this.colourOf(part))
        .getRGB({}, THREE.SRGBColorSpace);
      part.cap.material.color.setRGB(...lighten(rgb), THREE.SRGBColorSpace);
    }
  }

  isShown(part) {
    return Boolean(part.object) && this.setting(part, "visible");
  }

  // Something about the parts changed: list, size note, section range, picture.
  partsChanged() {
    if (!this.renderer) return;
    this.syncList();
    this.updateClip();
    this.syncSection();
    this.updateSizeNote();
    for (const feature of this.features) if (feature.partsChanged) feature.partsChanged();
    this.draw();
  }

  // A long list with several groups opens with the groups folded.
  isCollapsed(name) {
    return this.state.collapsed[name] ?? (this.parts.length > LONG_LIST
      && new Set(this.parts.map((part) => part.group)).size > 1);
  }

  syncList() {
    if (!this.list) return;
    const groups = [];
    const byName = new Map();
    for (const part of this.parts) {
      const name = part.group;
      if (!byName.has(name)) {
        const group = {name, collapsed: Boolean(name && this.isCollapsed(name)), parts: []};
        byName.set(name, group);
        groups.push(group);
      }
      byName.get(name).parts.push({
        id: part.id, name: part.name, status: part.status, error: part.error,
        progress: part.progress, visible: this.setting(part, "visible"),
        opacity: this.setting(part, "opacity"),
        colour: this.painted(part, "colour") || this.colourOf(part),
      });
    }
    // Ungrouped parts come first, like the top level of a tree.
    groups.sort((a, b) => (a.name === null ? -1 : 0) - (b.name === null ? -1 : 0));
    this.list.update(groups);
    this.updateStatus();
  }

  updateStatus() {
    const all = this.parts;
    const waiting = all.filter((part) => part.status === "loading").length;
    this.status.hidden = waiting === 0;
    if (waiting) {
      const done = all.filter((part) => part.status === "ready").length;
      this.status.textContent = `Loading ${waiting} of ${all.length} parts… (${done} ready)`;
    }
  }

  updateSizeNote() {
    const box = this.visibleBox();
    if (!box) {
      this.sizeNote.textContent = "";
      return;
    }
    const size = box.getSize(new this.THREE.Vector3()).toArray();
    const unit = this.units ? ` ${this.units}` : "";
    this.sizeNote.textContent = size.map((v) => Number(v.toPrecision(4))).join(" × ") + unit;
    this.bounds = {min: box.min.toArray().map(round), max: box.max.toArray().map(round)};
  }

  boxOf(parts) {
    const box = new this.THREE.Box3();
    for (const part of parts) if (part.box) box.union(part.box);
    return box.isEmpty() ? null : box;
  }

  visibleBox() {
    return this.boxOf(this.parts.filter((part) => this.isShown(part)));
  }

  // The depth range follows the size of everything that is loaded.
  updateClip() {
    const box = this.boxOf(this.parts);
    if (!box) return;
    const diagonal = box.getSize(new this.THREE.Vector3()).length() || 1;
    this.diagonal = diagonal;
    this.lens.near = diagonal * 0.005;
    this.lens.far = diagonal * 200;
    this.flat.near = -diagonal * 20;
    this.flat.far = diagonal * 200;
    this.shapeCamera();
  }

  // ---- camera (SCN-03) ---------------------------------------------------------------------

  cameraChanged() {
    if (!this.autoFit) {
      this.state.view = {
        position: this.camera.position.toArray(), target: this.controls.target.toArray(),
        zoom: this.camera.zoom,
      };
    }
    this.draw();
  }

  direction(name) {
    return new this.THREE.Vector3(...VIEWS[this.up][name]).normalize();
  }

  // Put the camera on ``direction`` so that the projected box fills FILL of the
  // view's limiting dimension. The distance is refined on the real projection.
  placeCamera(box, direction) {
    const THREE = this.THREE;
    const centre = box.getCenter(new THREE.Vector3());
    const radius = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 1e-6);
    const corners = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => new THREE.Vector3(
      i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y,
      i & 4 ? box.max.z : box.min.z));
    const dir = direction.clone().normalize();
    let distance = radius * 3;
    const size = [this.viewer.clientWidth || 1, this.viewer.clientHeight || 1];
    const {left, top, right, bottom} = this.free;
    const [x, y] = this.freeMiddle.map((v, i) => (2 * v) / size[i]); // from -1 to 1
    const wide = (right - left) / size[0] || 1;
    const high = (bottom - top) / size[1] || 1;
    for (let step = 0; step < 8; step++) {
      this.lens.position.copy(centre).addScaledVector(dir, distance);
      this.lens.lookAt(centre);
      this.lens.updateMatrixWorld(true);
      const half = Math.max(...corners.map(
        (c) => {
          const p = c.clone().project(this.lens);
          return Math.max(Math.abs(p.x - x) / wide, Math.abs(p.y + y) / high);
        }));
      const ratio = half / FILL;
      if (Math.abs(ratio - 1) < 0.01) break;
      distance = Math.max(radius * 0.2, distance * ratio);
    }
    this.lens.position.copy(centre).addScaledVector(dir, distance);
    this.controls.target.copy(centre);
    if (this.camera === this.flat) {
      this.flat.position.copy(this.lens.position);
      this.flat.zoom = 1;
      this.shapeCamera();
    }
    this.controls.update();
    this.draw();
  }

  setView(name) {
    const box = this.visibleBox() || this.boxOf(this.parts);
    this.autoFit = false;
    if (box) this.placeCamera(box, this.direction(name));
    this.cameraChanged();
  }

  fitVisible() {
    const box = this.visibleBox();
    if (!box) return;
    this.autoFit = false;
    this.placeCamera(box, this.camera.position.clone().sub(this.controls.target).normalize());
    this.cameraChanged();
  }

  // The initial camera: iso, fitted to the parts that the config shows.
  initialBox() {
    const shown = this.parts.filter((part) => part.box && part.entry.cfg.visible);
    return this.boxOf(shown) || this.visibleBox();
  }

  fitInitial() {
    const box = this.initialBox();
    if (box) this.placeCamera(box, this.direction("iso"));
  }

  resetView() {
    const box = this.initialBox();
    if (!box) return;
    this.autoFit = false;
    this.placeCamera(box, this.direction("iso"));
    this.cameraChanged();
  }

  // ---- section plane (SCN-04) ------------------------------------------------------------------

  setSectionAxis(axis) {
    const section = this.state.section;
    const changed = section.axis !== axis;
    section.axis = axis;
    if (axis && (changed || section.value === null)) {
      const box = this.visibleBox();
      const index = AXES.indexOf(axis);
      section.value = box ? (box.min.getComponent(index) + box.max.getComponent(index)) / 2 : 0;
    }
    this.syncSection();
    this.draw();
  }

  // Slider position (0..1000) to a coordinate across the visible box.
  moveSection() {
    const box = this.visibleBox();
    const section = this.state.section;
    if (!box || !section.axis) return;
    const index = AXES.indexOf(section.axis);
    const low = box.min.getComponent(index);
    const high = box.max.getComponent(index);
    section.value = low + (Number(this.sectionSlider.value) / 1000) * (high - low);
    this.syncSection();
    this.draw();
  }

  flipSection() {
    this.state.section.flip = !this.state.section.flip;
    this.syncSection();
    this.draw();
  }

  syncSection() {
    if (!this.sectionBox) return;
    const section = this.state.section;
    for (const [axis, node] of Object.entries(this.axisButtons)) {
      const key = axis === "null" ? null : axis;
      node.setAttribute("aria-pressed", String(section.axis === key));
    }
    const box = this.visibleBox();
    const active = Boolean(section.axis) && Boolean(box);
    this.sectionExtra.hidden = !section.axis;
    this.sectionSlider.disabled = !active;
    this.flipButton.disabled = !active;
    this.cutOn.value = active ? 1 : 0;
    this.renderer.clippingPlanes = active ? [this.drawnPlane] : [];
    if (!active) {
      this.sectionValue.textContent = "";
      this.placeCaps();
      return;
    }
    const index = AXES.indexOf(section.axis);
    const low = box.min.getComponent(index);
    const high = box.max.getComponent(index);
    const fraction = high > low ? (section.value - low) / (high - low) : 0.5;
    if (this.sectionBox.getRootNode().activeElement !== this.sectionSlider) {
      this.sectionSlider.value = String(Math.round(Math.min(Math.max(fraction, 0), 1) * 1000));
    }
    this.sectionValue.textContent = `${section.axis.toUpperCase()} = ${Number(section.value.toPrecision(3))}${this.units ? ` ${this.units}` : ""}`;
    const side = section.flip ? 1 : -1;
    this.plane.set(new this.THREE.Vector3().setComponent(index, side), -side * section.value);
    // Drawn a trace inside the kept side: a face that lies in the plane is cut, it does not flicker.
    this.cutAt = section.value + side * (this.diagonal || 1) * CUT_TRACE;
    this.drawnPlane.set(this.plane.normal, -side * this.cutAt);
    this.placeCaps();
  }

  // Put each part's cut face on the plane, or hide it: none without a section, and
  // none on see-through parts, which stay see-through.
  placeCaps() {
    const THREE = this.THREE;
    const {axis} = this.state.section;
    this.parts.forEach((part, index) => {
      const {cap} = part;
      if (!cap) return;
      const on = this.cutOn.value > 0.5 && part.materials.every((m) => !m.transparent);
      cap.visible = on;
      for (const counter of part.counters) counter.visible = on;
      if (!on) return;
      const size = part.box.getSize(new THREE.Vector3()).length() * 1.01;
      part.box.getCenter(cap.position).setComponent(AXES.indexOf(axis), this.cutAt);
      cap.scale.set(size, size, 1);
      cap.rotation.set(axis === "y" ? Math.PI / 2 : 0, axis === "x" ? Math.PI / 2 : 0, 0);
      // The quad is placed in model coordinates, its parent may have been moved or turned.
      cap.matrixAutoUpdate = false;
      cap.updateMatrix();
      cap.matrix.premultiply(part.object.matrixWorld.clone().invert());
      cap.updateMatrixWorld(true);
      const repeat = size / (part.wall * HATCH_SPACING);
      cap.material.map.repeat.set(index % 2 ? -repeat : repeat, repeat); // neighbours alternate
    });
  }

  // ---- drawing -------------------------------------------------------------------------------

  // What the features lay over the picture belongs to the camera of this picture, not of the last one.
  placeFeatures() {
    this.camera.updateMatrixWorld();
    for (const feature of this.features) if (feature.frame) feature.frame();
  }

  draw() {
    if (!this.renderer) return;
    this.placeFeatures();
    if (this.shaped !== this.freeMiddle.join(" ")) { // a bar or the scale came, went or grew
      this.shapeCamera();
      if (this.autoFit && this.initialBox()) this.fitInitial();
      this.placeFeatures();
    }
    this.placeMarks();
    this.renderer.render(this.scene, this.camera);
  }

  resize() {
    if (!this.renderer) return;
    const width = this.viewer.clientWidth;
    const height = this.viewer.clientHeight;
    if (!width || !height) return;
    this.renderer.setSize(width, height, false);
    this.aspect = width / height;
    this.shapeCamera();
    this.draw();
  }

  watchSize() {
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(this.viewer);
  }

  get isDark() {
    return Boolean(this.scheme && this.scheme.matches);
  }

  // The background follows the page's light or dark scheme.
  paintBackground() {
    if (!this.renderer) return;
    const background = getComputedStyle(this).getPropertyValue("--ac-subtle").trim();
    this.renderer.setClearColor(new this.THREE.Color(background || "#f3f5f8"));
    this.draw();
  }

  watchScheme() {
    this.scheme = window.matchMedia("(prefers-color-scheme: dark)");
    this.onScheme = () => {
      this.paintBackground();
      this.partsChanged();
    };
    this.scheme.addEventListener("change", this.onScheme);
    this.paintBackground();
  }

  /** Free every GPU resource and listener; the next ``render`` builds again. */
  teardown() {
    if (!this.renderer) return;
    this.disposed = true;
    if (this.observer) this.observer.disconnect();
    if (this.scheme) this.scheme.removeEventListener("change", this.onScheme);
    this.controls.dispose();
    for (const feature of this.features) if (feature.dispose) feature.dispose();
    this.features = [];
    for (const entry of this.entries) this.removeEntry(entry);
    this.entries = [];
    this.clearSprites();
    this.hatch.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    this.renderer = this.controls = this.observer = this.scheme = null;
    this.viewWrapper = null;
  }

  // ---- marks (SCN-07) --------------------------------------------------------------------------

  // ---- moving and painting parts, for the features (SCN-10) --------------------------------

  /**
   * Move ``part`` by ``matrix`` (model coordinates; null: not moved) on behalf of ``source``.
   * The sources add up in the order of MOVES. Call ``partsMoved`` after the last one.
   */
  setOffset(source, part, matrix) {
    if (matrix) part.offsets.set(source, matrix.clone());
    else part.offsets.delete(source);
    this.placePart(part);
  }

  placePart(part) {
    if (!part.object || !part.home) return;
    const total = new this.THREE.Matrix4();
    for (const source of MOVES) if (part.offsets.has(source)) total.premultiply(part.offsets.get(source));
    part.object.matrixAutoUpdate = false;
    part.object.matrix.multiplyMatrices(total, part.home);
    part.object.updateMatrixWorld(true);
    part.box.copy(part.homeBox).applyMatrix4(total);
    part.moved = total;
  }

  partsMoved() {
    if (!this.renderer) return;
    this.updateClip();
    this.syncSection();
    this.updateSizeNote();
    this.draw();
  }

  /** Show ``part`` with ``{colour, opacity, hidden}`` on behalf of ``source``; null ends it. */
  setPaint(source, part, paint) {
    if (paint) part.paints.set(source, paint);
    else part.paints.delete(source);
    this.applyPart(part);
  }

  painted(part, key) {
    let value;
    for (const paint of part.paints.values()) if (paint[key] !== undefined) value = paint[key];
    return value;
  }

  // ---- tools and keys (SCN-10, SCN-11) -----------------------------------------------------

  feature(id) {
    return this.features.find((feature) => feature.constructor.id === id) || null;
  }

  /** The feature whose tool ``state.tool`` ("feature" or "feature.part") is active. */
  get activeFeature() {
    return this.state.tool ? this.feature(this.state.tool.split(".")[0]) : null;
  }

  /** Make one tool active; the same tool again, or null, ends it. Mark mode is one of them. */
  useTool(id) {
    this.state.tool = this.state.tool === id ? null : id;
    if (this.state.tool && this.state.marking) this.setMarking(false);
    this.viewer.classList.toggle("using", Boolean(this.state.tool));
    this.cross.hidden = true;
    this.syncTools();
    this.draw();
  }

  /** Run the key action ``name[:argument]``; true when it was one of the view's. */
  key(action) {
    if (!this.renderer) return false;
    const [name, argument] = action.split(":");
    const step = {left: [-1, 0], right: [1, 0], up: [0, 1], down: [0, -1]}[argument];
    const run = {
      view: () => this.setView(argument), reset: () => this.resetView(), fit: () => this.fitVisible(),
      enlarge: () => this.setEnlarged(!this.state.enlarged),
      list: () => this.isFull && this.foldList(!this.state.listFolded),
      turn: () => this.turn(...step), pan: () => this.pan(...step),
      zoom: () => this.zoom(argument === "in" ? 1.15 : 1 / 1.15),
      section: () => {
        const order = [null, ...AXES];
        this.setSectionAxis(order[(order.indexOf(this.state.section.axis) + 1) % order.length]);
      },
      "section.flip": () => this.state.section.axis && this.flipSection(),
      "section.less": () => this.stepSection(-1), "section.more": () => this.stepSection(1),
      mark: () => this.setMarking(!this.state.marking), "marks.clear": () => this.clearMarks(),
      pick: () => this.pickCentre(),
    }[name];
    if (run) run();
    return Boolean(run) || this.features.some((f) => f.key && f.key(name, argument));
  }

  stepSection(sign) {
    if (!this.state.section.axis) return;
    this.sectionSlider.value = String(Number(this.sectionSlider.value) + sign * 25);
    this.moveSection();
  }

  // Turn the camera about the orbit target by steps of 10 degrees.
  turn(right, up) {
    const {THREE} = this;
    const {target} = this.controls;
    const arm = this.camera.position.clone().sub(target);
    const level = this.up === "z" ? new THREE.Quaternion().setFromUnitVectors(
      new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, 1, 0)) : new THREE.Quaternion();
    const ball = new THREE.Spherical().setFromVector3(arm.applyQuaternion(level));
    ball.theta -= (right * Math.PI) / 18;
    ball.phi = Math.min(Math.max(ball.phi - (up * Math.PI) / 18, 0.001), Math.PI - 0.001);
    this.camera.position.copy(target).add(
      new THREE.Vector3().setFromSpherical(ball).applyQuaternion(level.invert()));
    this.movedByKey();
  }

  pan(right, up) {
    const {THREE} = this;
    const height = this.camera === this.flat ? (this.flat.top - this.flat.bottom) / this.flat.zoom
      : 2 * this.lens.position.distanceTo(this.controls.target) * Math.tan((FIELD * Math.PI) / 360);
    const shift = new THREE.Vector3(-right, -up, 0).multiplyScalar(height / 15)
      .applyQuaternion(this.camera.quaternion);
    this.camera.position.add(shift);
    this.controls.target.add(shift);
    this.movedByKey();
  }

  zoom(factor) {
    if (this.camera === this.flat) {
      this.flat.zoom *= factor;
      this.flat.updateProjectionMatrix();
    } else {
      const {target} = this.controls;
      this.lens.position.sub(target).divideScalar(factor).add(target);
    }
    this.movedByKey();
  }

  movedByKey() {
    this.autoFit = false;
    this.controls.update();
    this.cameraChanged();
  }

  // The keyboard's click: the active tool or mark mode acts at the middle of the free view.
  pickCentre() {
    if (!this.state.marking && !this.state.tool && !this.pointing
      && !this.features.some((f) => f.probing)) return;
    const rect = this.canvas.getBoundingClientRect();
    const [x, y] = this.freeMiddle.map((v, i) => v + [rect.width, rect.height][i] / 2);
    this.cross.hidden = false;
    Object.assign(this.cross.style, {left: `${x}px`, top: `${y}px`});
    this.clicked({clientX: rect.left + x, clientY: rect.top + y});
  }

  clicked(event) {
    if (this.state.marking || this.pointing) {
      this.markAt(event);
      return;
    }
    const feature = this.activeFeature || this.features.find((f) => f.probing);
    if (feature && feature.click) feature.click(this.pick(event), event);
  }

  setMarking(on) {
    if (on && this.state.tool) this.useTool(null);
    this.state.marking = on;
    this.markToggle.setAttribute("aria-pressed", String(on));
    this.viewer.classList.toggle("marking", on);
  }

  bindMarking() {
    let press = null;
    this.canvas.addEventListener("pointerdown", (event) => {
      press = {x: event.clientX, y: event.clientY};
      this.cross.hidden = true;
    });
    this.canvas.addEventListener("pointermove", (event) => {
      const feature = this.activeFeature;
      if (feature && feature.hover && !event.buttons) feature.hover(event);
    });
    this.canvas.addEventListener("pointerup", (event) => {
      const start = press;
      press = null;
      if (!start) return;
      if (Math.hypot(event.clientX - start.x, event.clientY - start.y) > CLICK_DISTANCE) return;
      this.clicked(event);
    });
  }

  /** What a comment over the view points at (SCN-17): see ``SceneChange.describe``. */
  describeSpot(shape) {
    const change = this.feature("change");
    return change ? change.describe(shape) : null;
  }

  // The surface point under the pointer: only parts that are shown and not cut away.
  pick(event) {
    const {hits, ray} = this.surfacesAt(event);
    const hit = hits.find((candidate) => !this.isCutAway(candidate.point));
    return hit ? {hit, ray} : null;
  }

  isCutAway(point) {
    return this.cutOn.value > 0.5 && this.plane.distanceToPoint(point) < 0;
  }

  // Every surface of the drawn parts under the pointer, nearest first.
  surfacesAt(event) {
    const THREE = this.THREE;
    const rect = this.canvas.getBoundingClientRect();
    const ndc = new THREE.Vector2(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1);
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(ndc, this.camera);
    const targets = this.parts.filter(
      (p) => p.object && p.object.visible && this.setting(p, "opacity") > 0.02);
    return {hits: raycaster.intersectObjects(targets.map((p) => p.object), true), ray: raycaster.ray};
  }

  markAt(event) {
    const picked = this.pick(event);
    if (!picked) return;
    const {hit, ray} = picked;
    const normal = hit.face.normal.clone().transformDirection(hit.object.matrixWorld);
    if (normal.dot(ray.direction) > 0) normal.negate(); // face the viewer
    // In the coordinates of the files, also on a part that is moved now.
    const {part} = hit.object.userData;
    const back = part.moved.clone().invert();
    const marks = this.state.marks = this.state.marks || [];
    const mark = {
      point: hit.point.clone().applyMatrix4(back).toArray().map(round),
      normal: normal.transformDirection(back).toArray().map(round),
      label: marks.length + 1, part: part.name,
    };
    marks.push(mark);
    this.addSprite(mark);
    this.draw();
    this.action("scene-mark", mark, event);
  }

  addSprite(mark) {
    const THREE = this.THREE;
    const size = (this.diagonal || 1) * 0.07;
    const sprite = markSprite(THREE, mark.label, size);
    Object.assign(sprite.userData, {
      part: mark.part, home: new THREE.Vector3(...mark.point).addScaledVector(
        new THREE.Vector3(...mark.normal), size * 0.3),
    });
    this.scene.add(sprite);
    this.markSprites.push(sprite);
  }

  // A mark goes with its part.
  placeMarks() {
    for (const {position, userData: {part, home}} of this.markSprites || []) {
      position.copy(home);
      const moved = this.parts.find((p) => p.name === part)?.moved;
      if (moved) position.applyMatrix4(moved);
    }
  }

  restoreMarks() {
    for (const mark of this.state.marks || []) this.addSprite(mark);
  }

  clearSprites() {
    for (const sprite of this.markSprites || []) {
      this.scene.remove(sprite);
      sprite.material.map.dispose();
      sprite.material.dispose();
    }
    this.markSprites = [];
  }

  /** The one mark of a point Ask (ASK-05): it replaces every mark before it. */
  showPoint(mark) {
    this.clearMarks();
    this.state.pointed = true;
    this.state.marks = [{...mark, label: 1}];
    this.restoreMarks();
    this.draw();
  }

  hidePoint() {
    if (!this.state.pointed) return;
    this.state.pointed = false;
    this.clearMarks();
  }

  clearMarks() {
    this.state.marks = [];
    this.clearSprites();
    this.draw();
  }

  // ---- changed files (BLK-09) ---------------------------------------------------------------------

  // A part file changed: load that file again and keep the settings of its parts.
  fileChanged(path) {
    super.fileChanged(path); // the manifest
    if (!this.renderer || typeof path !== "string") return;
    const changed = (src) => decodeURIComponent(new URL(src, document.baseURI).pathname).endsWith("/" + path);
    if ((this.config.versions || []).some((v) => v.src && changed(v.src))) this.reloadSource();
    for (const entry of this.entries) if (changed(entry.cfg.src)) this.reloadEntry(entry);
  }

  reloadEntry(entry) {
    if (entry.promise === null) return; // never loaded: it loads fresh when shown
    entry.promise.then(() => {
      if (entry.removed || !this.renderer) return;
      for (const part of entry.parts) this.removePartObject(part);
      if (entry.cfg.split) entry.parts = [this.placeholder(entry)];
      entry.promise = null;
      this.startLoad(entry);
    });
  }

  // ---- BLK-06 ----------------------------------------------------------------------------------------

  /** The viewer as an image, for screenshots (WebGL is not captured by snapdom). */
  async snapshot() {
    this.draw();
    const rect = this.canvas.getBoundingClientRect();
    const image = h("canvas", {width: this.canvas.width, height: this.canvas.height});
    const context = image.getContext("2d");
    context.drawImage(this.canvas, 0, 0);
    context.scale(image.width / rect.width, image.height / rect.height);
    for (const svg of this.viewer.querySelectorAll(".scene-labels svg, .measure-layer svg")) {
      paintShapes(context, svg);
    }
    return {image, rect, keep: this.controlBoxes()};
  }

  // The controls that stand over the model: the picture of the page shows them on top of it.
  controlBoxes() {
    const nodes = this.viewWrapper.querySelectorAll(
      ".scene.full .bar, .scene.full .scene-side, .scene.full .size-note, .view-tabs, .scene-panel, "
      + ".axis-cross, .viewer > .enlarge, .result-card, .result-max > *, .result-tip, .bed-note, "
      + ".scene-label, .measure-label, .measure-hint, .select-card");
    return [...nodes].filter((node) => node.checkVisibility()).map((node) => {
      const {left, top, width, height} = node.getBoundingClientRect();
      return {left, top, width, height, radius: parseFloat(getComputedStyle(node).borderTopLeftRadius) || 0};
    });
  }
}
