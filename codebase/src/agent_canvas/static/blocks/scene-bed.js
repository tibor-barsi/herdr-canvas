// The print bed of canvas-scene (SCN-21): a plate just under the parts with a 10 mm grid,
// stronger lines every 50 mm, the printer's name in front of it and, with a height, the
// outline of the build space. Parts that reach past it are outlined in red and named.
import { h } from "./base.js";
import { disposeObject } from "./scene-load.js";

const PLATE_FILE = /^[^/\\\0.][^/\\\0]*\.3mf$/i;
const CELL = 10; // mm
const MAJOR = 5; // cells between two stronger lines
const PLATE_DEPTH = 0.15; // mm below zero, so that the bottom faces of the parts stay clear
const LINE_DEPTH = 0.05;
const TOLERANCE = 0.01; // mm; part files hold single precision numbers
const RED = "#d93025";

const positive = (v) => typeof v === "number" && Number.isFinite(v) && v > 0;

export class SceneBed {
  static id = "bed";
  static keys = {bed: "object"};

  static problem(scene) {
    const {bed} = scene;
    if (bed === undefined) return null;
    if (scene.units !== "mm") return '"bed" needs "units" to be "mm"';
    if (!Array.isArray(bed.size) || bed.size.length !== 2 || !bed.size.every(positive)) {
      return '"bed": "size" must be [x, y] in mm, both above 0';
    }
    if (bed.height !== undefined && !positive(bed.height)) return '"bed": "height" must be above 0';
    if (bed.name !== undefined && typeof bed.name !== "string") return '"bed": "name" must be a text';
    if (bed.file !== undefined && !PLATE_FILE.test(bed.file)) {
      return '"bed": "file" must be the name of a .3mf file in the page folder';
    }
    if (![undefined, "corner", "centre"].includes(bed.origin)) return '"bed": "origin" must be "corner" or "centre"';
    return null;
  }

  constructor(view) {
    this.view = view;
    this.group = null;
    this.outlines = null;
    this.built = "";
    this.missing = null; // the plate file that is not in the page folder
    this.note = h("div", {class: "bed-note", role: "status", hidden: true});
    view.viewer.append(this.note);
  }

  get bed() {
    return this.view.config?.bed || null;
  }

  get on() {
    return Boolean(this.bed) && (this.view.state.bed?.on ?? true);
  }

  tools() {
    return [{
      id: "bed", slot: "view", menu: "Look", label: "Print bed", title: "The printer's bed under the parts",
      action: () => this.toggle(), pressed: () => this.on,
    }, {
      id: "bed.file", slot: "use", label: "Download plate", title: "Save the plate file for the slicer",
      action: () => window.agentCanvas.downloadFile(this.bed.file),
    }];
  }

  toggle() {
    if (!this.bed) return;
    this.view.state.bed = {on: !this.on};
    this.view.feature("look").applyGrid(); // it comes back when the bed goes
    this.sync();
    this.view.syncTools();
    this.view.draw();
  }

  key(name) {
    if (name !== "bed") return false;
    this.toggle();
    return true;
  }

  configure() {
    this.button("bed").hidden = !this.bed;
    this.checkFile();
    this.partsChanged();
  }

  // Also builds the bed anew when its config or the light or dark scheme changed.
  partsChanged() {
    const key = JSON.stringify([this.bed, this.view.up, this.view.isDark]);
    if (key !== this.built) {
      this.built = key;
      this.drop();
      if (this.bed) this.build();
    }
    this.sync();
  }

  button(id) {
    return this.view.shadowRoot.querySelector(`[data-scene-tool="${id}"]`);
  }

  async checkFile() {
    const file = this.bed?.file;
    this.missing = null;
    this.button("bed.file").hidden = !file;
    if (!file) return;
    const response = await fetch(new URL(encodeURIComponent(file), document.baseURI), {method: "HEAD", cache: "no-store"});
    if (response.ok || file !== this.bed?.file || !this.view.renderer) return;
    this.missing = file;
    this.button("bed.file").hidden = true;
    window.agentCanvas.report("error", {
      source: "block", message: `canvas-scene: bed: ${file} is not in the page folder`, line: null,
      canvas_id: this.view.getAttribute("data-canvas-id") || null,
    });
    this.sync();
  }

  // [x0, x1, y0, y1] of the bed, y running from the front edge to the back.
  get area() {
    const [x, y] = this.bed.size;
    return this.bed.origin === "centre" ? [-x / 2, x / 2, -y / 2, y / 2] : [0, x, 0, y];
  }

  // Model coordinates of a point of the bed; with Y up the back of the bed is at -Z.
  at(x, y, height) {
    return this.view.up === "z" ? [x, y, height] : [x, height, -y];
  }

  build() {
    const {THREE, isDark: dark} = this.view;
    const [x0, x1, y0, y1] = this.area;
    const shape = (points) => new THREE.BufferGeometry().setAttribute(
      "position", new THREE.Float32BufferAttribute(points.flat(), 3));
    const lines = (name, points, colour) => {
      const node = new THREE.LineSegments(shape(points), new THREE.LineBasicMaterial({color: colour}));
      node.name = name;
      return node;
    };
    const ring = (height) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => this.at(x, y, height));
    const loop = (points) => points.flatMap((p, i) => [p, points[(i + 1) % points.length]]);
    const corners = ring(-PLATE_DEPTH);
    const plate = new THREE.Mesh(shape(corners), new THREE.MeshBasicMaterial({
      color: dark ? "#343b46" : "#dde1e7", polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
    }));
    plate.geometry.setIndex([0, 1, 2, 0, 2, 3]);
    plate.name = "plate";

    // Lines in pieces of one cell: see the floor grid.
    const cuts = (low, high) => {
      const inside = [];
      for (let k = Math.floor(low / CELL) + 1; k * CELL < high; k++) inside.push(k * CELL);
      return [low, ...inside, high];
    };
    const grid = {minor: [], major: []};
    const [xs, ys] = [cuts(x0, x1), cuts(y0, y1)];
    const kind = (v) => grid[(v / CELL) % MAJOR === 0 ? "major" : "minor"];
    const height = -LINE_DEPTH;
    for (const x of xs.slice(1, -1)) {
      for (let i = 0; i + 1 < ys.length; i++) kind(x).push(this.at(x, ys[i], height), this.at(x, ys[i + 1], height));
    }
    for (const y of ys.slice(1, -1)) {
      for (let i = 0; i + 1 < xs.length; i++) kind(y).push(this.at(xs[i], y, height), this.at(xs[i + 1], y, height));
    }
    this.group = new THREE.Group();
    this.group.add(plate,
      lines("minor", grid.minor, dark ? "#4a525e" : "#c3c9d1"),
      lines("major", grid.major, dark ? "#7b8594" : "#939ba7"),
      lines("outline", loop(ring(-LINE_DEPTH)), dark ? "#aab4c2" : "#5b6470"));
    if (this.bed.height) {
      const floor = ring(0);
      const top = ring(this.bed.height);
      this.group.add(lines("space", [...loop(top), ...floor.flatMap((p, i) => [p, top[i]])],
        dark ? "#66707e" : "#a5adb8"));
    }
    if (this.bed.name) this.group.add(this.label(this.bed.name));
    this.outlines = new THREE.Group();
    this.view.overlay.add(this.group, this.outlines);
  }

  // The printer's name, lying flat in front of the front edge.
  label(text) {
    const {THREE, isDark} = this.view;
    const [x0, x1, y0, y1] = this.area;
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    const font = "600 48px system-ui, sans-serif";
    context.font = font;
    canvas.width = Math.ceil(context.measureText(text).width) + 8;
    canvas.height = 64;
    context.font = font;
    context.fillStyle = isDark ? "#c5ced9" : "#3d444d";
    context.textBaseline = "middle";
    context.fillText(text, 4, 32);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const tall = Math.max(x1 - x0, y1 - y0) * 0.06;
    const half = (tall * canvas.width) / canvas.height / 2;
    const middle = (x0 + x1) / 2;
    const points = [[-half, -tall], [half, -tall], [half, 0], [-half, 0]]
      .flatMap(([x, y]) => this.at(middle + x, y0 + y - tall * 0.2, -LINE_DEPTH));
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    geometry.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
    geometry.setIndex([0, 1, 2, 0, 2, 3]);
    const node = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({map: texture, transparent: true}));
    node.name = "label";
    return node;
  }

  // Judged where the file puts the part: an exploded or moved view is not the print layout.
  outside(box) {
    const [x0, x1, y0, y1] = this.area;
    const zUp = this.view.up === "z";
    const [front, back] = zUp ? [box.min.y, box.max.y] : [-box.max.z, -box.min.z];
    const top = zUp ? box.max.z : box.max.y;
    return box.min.x < x0 - TOLERANCE || box.max.x > x1 + TOLERANCE
      || front < y0 - TOLERANCE || back > y1 + TOLERANCE
      || top > (this.bed.height ?? Infinity) + TOLERANCE;
  }

  // Show or hide the bed, and mark and name the parts that do not fit on it.
  sync() {
    const {view} = this;
    if (this.group) this.group.visible = this.on;
    let names = [];
    if (this.outlines) {
      for (const node of [...this.outlines.children]) {
        this.outlines.remove(node);
        disposeObject(node);
      }
      const parts = this.on
        ? view.parts.filter((part) => view.isShown(part) && this.outside(part.homeBox)) : [];
      for (const part of parts) {
        const outline = new view.THREE.Box3Helper(part.box, RED);
        // Drawn over the model: the part's own edges lie on the same lines.
        Object.assign(outline.material, {depthTest: false, transparent: true});
        this.outlines.add(outline);
      }
      names = parts.map((part) => part.name);
    }
    const text = [
      names.length ? `outside the bed: ${names.join(", ")}` : "",
      this.on && this.missing ? `${this.missing} is not in the page folder` : "",
    ].filter(Boolean);
    this.note.textContent = text.join(" · ");
    this.note.hidden = !text.length;
  }

  // The bed takes the place of the floor grid, which the Look feature draws.
  frame() {
    const grid = this.view.feature("look")?.grid;
    if (grid && this.on) grid.visible = false;
  }

  drop() {
    for (const group of [this.group, this.outlines]) {
      if (!group) continue;
      this.view.overlay.remove(group);
      disposeObject(group);
    }
    this.group = this.outlines = null;
  }

  dispose() {
    this.drop();
    this.note.remove();
  }
}
