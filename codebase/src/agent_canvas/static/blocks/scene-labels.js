// Labels of canvas-scene (SCN-13): small boxes over the view, each with a lead line to a
// point of the model. The boxes stand left and right of the model, never on each other or
// on a toolbar; ``paint`` draws the same into the block's snapshot. On unless the owner
// (``state.labels``) or a prepared view switches them off.
import { checkSchema, h } from "./base.js";
import { isNamed, kindOf } from "./scene-names.js";

const GAP = 24; // between the model and a box, pixels
const FAR = 260; // pixels: a longer lead line brings the box to its point ...
const REACH = 70; // ... at this distance
const SPACE = 4; // between two boxes, and between a box and the edge of the view
const LIVE = 4; // ms: a slower check for points behind the model waits until the view rests
const REST = 120; // ms without a new drawing: the view rests
const SIDE_HOLD = 30; // a box changes sides only this far past the middle of the model

export const isPoint = (v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);

/**
 * Problem text when one of ``names`` is neither a part nor a group of ``scene``, or null.
 * With a split file no name can be refused before it is loaded.
 */
export function nameProblem(scene, names) {
  if (scene.parts.some((part) => part.split)) return null;
  const known = new Set();
  const count = new Map();
  for (const part of scene.parts) {
    const stem = decodeURIComponent(part.src.split("/").pop()).replace(/(.)\.[^.]*$/, "$1");
    const name = part.name || stem;
    count.set(name, (count.get(name) || 0) + 1);
    known.add(count.get(name) > 1 ? `${name} (${count.get(name)})` : name);
    known.add(kindOf(name));
    if (part.group) known.add(part.group);
  }
  const unknown = names.find((name) => !known.has(name));
  return unknown === undefined ? null : `no part or group is called "${unknown}"`;
}

function labelProblem(scene, label) {
  if (label === null || typeof label !== "object" || Array.isArray(label)) return "must be an object";
  const problem = checkSchema(label, {text: "string!", part: "string"});
  if (problem) return problem.replace("config key", "key");
  if (!isPoint(label.at)) return '"at" must be three numbers';
  return label.part === undefined ? null : nameProblem(scene, [label.part]);
}

const overlaps = (a, b) => a.x < b.x + b.w + SPACE && b.x < a.x + a.w + SPACE
  && a.y < b.y + b.h + SPACE && b.y < a.y + a.h + SPACE;

// The place for a ``w`` by ``h`` box at ``x`` that is free and nearest to ``y``, or null.
function freeSpot(x, y, w, h, height, taken) {
  const low = SPACE;
  const high = height - h - SPACE;
  const tries = [y, ...taken.flatMap((r) => [r.y - h - SPACE, r.y + r.h + SPACE])]
    .map((value) => Math.min(Math.max(value, low), high))
    .sort((a, b) => Math.abs(a - y) - Math.abs(b - y));
  for (const at of tries) {
    const box = {x, y: at, w, h};
    if (!taken.some((r) => overlaps(box, r))) return box;
  }
  return null;
}

export class SceneLabels {
  static id = "labels";
  static keys = {labels: "array"};

  static problem(scene) {
    for (const [index, label] of (scene.labels || []).entries()) {
      const problem = labelProblem(scene, label);
      if (problem) return `label ${index + 1}: ${problem}`;
    }
    return null;
  }

  constructor(view) {
    this.view = view;
    this.items = [];
    this.cost = 0; // ms that the last check for points behind the model took
    this.layer = h("div", {class: "scene-labels"});
    this.layer.innerHTML = "<svg></svg>";
    this.svg = this.layer.firstChild;
    view.viewer.append(this.layer);
  }

  get on() {
    return this.view.state.labels ?? true;
  }

  set(on) {
    this.view.state.labels = on;
    this.view.syncTools();
    this.view.draw();
  }

  key(name) {
    if (name !== "labels") return false;
    if (this.items.length) this.set(!this.on);
    return true;
  }

  tools() {
    return [{
      id: "labels", slot: "view", menu: "Look", label: "Labels", title: "Names on the model",
      action: () => this.set(!this.on), pressed: () => this.on,
    }];
  }

  configure(scene) {
    for (const item of this.items) for (const node of [item.box, item.line, item.dot]) node.remove();
    const shape = (tag) => document.createElementNS(this.svg.namespaceURI, tag);
    this.items = (scene.labels || []).map((label, index) => {
      const item = {
        ...label, box: h("div", {class: "scene-label", "data-label": index}, label.text),
        line: shape("line"), dot: shape("circle"),
        side: 0, rect: null, end: null, point: null, behind: false,
      };
      item.dot.setAttribute("r", "4");
      item.dot.setAttribute("data-label", index);
      this.svg.append(item.line, item.dot);
      this.layer.append(item.box);
      return item;
    });
    const button = this.view.viewWrapper.querySelector('[data-scene-tool="labels"]');
    button.hidden = !this.items.length;
  }

  names() {
    return this.items.filter((item) => item.part !== undefined)
      .map((item) => [`label "${item.text}"`, item.part]);
  }

  // The point of a label where its part is now, or null when the part is not shown.
  anchor(item) {
    const {view} = this;
    const point = new view.THREE.Vector3(...item.at);
    if (item.part === undefined) return point;
    const part = view.parts.find((p) => isNamed([item.part], p)
      && view.isShown(p) && !view.painted(p, "hidden"));
    if (!part) return null;
    return part.moved ? point.applyMatrix4(part.moved) : point;
  }

  // A model point in the pixels of the view, or null when it is behind the camera.
  project(point, width, height) {
    const p = point.clone().project(this.view.camera);
    if (Math.abs(p.z) > 1) return null;
    return {x: ((p.x + 1) / 2) * width, y: ((1 - p.y) / 2) * height, ndc: p};
  }

  isBehind(point, ndc, solids) {
    const {view} = this;
    const ray = new view.THREE.Raycaster();
    ray.setFromCamera(ndc, view.camera);
    const reach = point.clone().sub(ray.ray.origin).dot(ray.ray.direction)
      - (view.diagonal || 1) * 0.006;
    const cutting = view.cutOn.value > 0.5;
    return ray.intersectObjects(solids, true).some((hit) => hit.distance < reach
      && (!cutting || view.plane.distanceToPoint(hit.point) >= 0));
  }

  // The screen rectangles that the boxes must leave free.
  controls() {
    const base = this.layer.getBoundingClientRect();
    const nodes = this.view.viewWrapper.querySelectorAll(
      ".bar, .view-tabs, .enlarge, .axis-cross, .size-note, .scene-panel, .result-card, .bed-note");
    return [...nodes].map((node) => node.getBoundingClientRect())
      .filter((r) => r.width && r.height)
      .map((r) => ({x: r.x - base.x, y: r.y - base.y, w: r.width, h: r.height}));
  }

  frame() {
    const {view} = this;
    this.layer.hidden = !this.on || !this.items.length;
    const width = view.viewer.clientWidth;
    const height = view.viewer.clientHeight;
    if (this.layer.hidden || !width || !height) return;
    view.camera.updateMatrixWorld();
    const shown = view.parts.filter((part) => view.isShown(part));
    const solids = shown.filter((part) => view.setting(part, "opacity") >= 1).map((p) => p.object);
    const model = view.boxOf(shown);
    const corners = model ? [0, 1, 2, 3, 4, 5, 6, 7].map((i) => this.project(new view.THREE.Vector3(
      i & 1 ? model.max.x : model.min.x, i & 2 ? model.max.y : model.min.y,
      i & 4 ? model.max.z : model.min.z), width, height)).filter(Boolean) : [];
    const span = (values) => (values.length ? [Math.min(...values), Math.max(...values)] : [0, 0]);
    const [left, right] = span(corners.map((c) => c.x));
    const [top, bottom] = span(corners.map((c) => c.y));
    const free = width - view.covered;
    view.feature("tabs").place(); // the tab bar moves with the view bar
    const taken = this.controls();
    for (const item of this.items) {
      const point = this.anchor(item);
      const at = point && this.project(point, width, height);
      const visible = Boolean(at) && at.x >= 0 && at.x <= width && at.y >= 0 && at.y <= height;
      item.box.hidden = !visible;
      item.rect = null;
      item.point = visible ? at : null;
      if (visible) this.place(item, at, {left, right, top, bottom, free, height}, taken);
      item.check = visible ? () => this.isBehind(point, at.ndc, solids) : null;
      this.draw(item);
    }
    clearTimeout(this.timer);
    if (this.cost < LIVE) this.checkBehind();
    else this.timer = setTimeout(() => this.checkBehind(), REST);
  }

  checkBehind() {
    const start = performance.now();
    for (const item of this.items) {
      item.behind = Boolean(item.check && item.check());
      this.draw(item);
    }
    this.cost = performance.now() - start;
  }

  place(item, at, model, taken) {
    const w = item.box.offsetWidth;
    const h = item.box.offsetHeight;
    const middle = (model.left + model.right) / 2;
    if (!item.side || Math.abs(at.x - middle) > SIDE_HOLD) item.side = at.x < middle ? -1 : 1;
    const y = at.y - h / 2 + (at.y - (model.top + model.bottom) / 2) * 0.25;
    for (const side of [item.side, -item.side]) {
      const fit = (x) => Math.max(SPACE, Math.min(x, model.free - w - SPACE));
      // Beside the model; in a close-up, where that is far away, beside the point itself.
      let x = fit(side < 0 ? model.left - GAP - w : model.right + GAP);
      if ((side < 0 ? at.x - x - w : x - at.x) > FAR) x = fit(at.x + (side < 0 ? -REACH - w : REACH));
      item.rect = freeSpot(x, y, w, h, model.height, taken);
      if (item.rect) break;
    }
    // A view with no room left shows the dot alone, never one box on another.
    item.box.hidden = !item.rect;
    if (!item.rect) return;
    taken.push(item.rect);
    item.box.style.transform = `translate(${item.rect.x}px, ${item.rect.y}px)`;
  }

  draw(item) {
    const {point, rect, line, dot, box} = item;
    line.style.display = rect ? "" : "none";
    dot.style.display = point ? "" : "none";
    for (const node of [box, line, dot]) node.classList.toggle("behind", item.behind);
    if (!point) return;
    dot.setAttribute("cx", point.x);
    dot.setAttribute("cy", point.y);
    if (!rect) return;
    item.end = {
      x: Math.min(Math.max(point.x, rect.x), rect.x + rect.w),
      y: Math.min(Math.max(point.y, rect.y), rect.y + rect.h),
    };
    line.setAttribute("x1", item.end.x);
    line.setAttribute("y1", item.end.y);
    line.setAttribute("x2", point.x);
    line.setAttribute("y2", point.y);
  }

  /** Draw the labels as they are on screen into ``context`` (CSS pixels of the view). */
  paint(context) {
    if (this.layer.hidden) return;
    for (const {box, point, rect, end, behind, text} of this.items) {
      if (!point) continue;
      const style = getComputedStyle(box);
      const lead = getComputedStyle(this.svg.querySelector("line"));
      context.save();
      context.globalAlpha = behind ? 0.4 : 1;
      context.strokeStyle = context.fillStyle = lead.stroke;
      context.lineWidth = 1.5;
      context.beginPath();
      context.arc(point.x, point.y, 4, 0, 2 * Math.PI);
      context.fill();
      if (rect) {
        context.beginPath();
        context.moveTo(end.x, end.y);
        context.lineTo(point.x, point.y);
        context.stroke();
        context.globalAlpha = 1;
        context.fillStyle = style.backgroundColor;
        context.strokeStyle = style.borderTopColor;
        context.lineWidth = 1;
        context.setLineDash(behind ? [3, 3] : []);
        context.beginPath();
        context.roundRect(rect.x + 0.5, rect.y + 0.5, rect.w - 1, rect.h - 1,
          parseFloat(style.borderTopLeftRadius));
        context.fill();
        context.stroke();
        context.fillStyle = style.color;
        context.font = `${style.fontSize} ${style.fontFamily}`;
        context.textBaseline = "middle";
        context.fillText(text, rect.x + parseFloat(style.paddingLeft) + 1, rect.y + rect.h / 2);
      }
      context.restore();
    }
  }

  capture() {
    return {labels: this.on};
  }

  restore(saved) {
    if (saved.labels !== undefined) this.set(saved.labels);
  }

  dispose() {
    clearTimeout(this.timer);
    this.layer.remove();
  }
}
