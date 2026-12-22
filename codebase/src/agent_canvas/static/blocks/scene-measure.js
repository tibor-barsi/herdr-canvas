// Measuring in canvas-scene: distance, angle, hole diameter (SCN-16). Every end of a
// measurement is kept in its part's own frame, so it follows a moved part; finished
// measurements live in ``state.measure``.
import { h } from "./base.js";
import { round } from "./model.js";
import { homeMatrix, meshesOf } from "./scene-select.js";

const EDGE_ANGLE = 28; // degrees, the feature edges that scene-look.js draws
const SMOOTH_TURN = 50; // degrees; an 8-sided circle turns by 45 at each vertex
const ROUND_TOLERANCE = 0.005; // share of the radius a circle's points may be off
const SNAP = 10; // screen pixels
const PARALLEL = 0.1; // degrees
const CHECKS = 12; // most snap candidates tested for being hidden behind a surface
const NAMES = ["corner", "centre", "edge", "surface"];
const AGAIN = "Enter or click again: diameter";
const degrees = (cos) => (Math.acos(Math.min(1, Math.abs(cos))) * 180) / Math.PI;

// The circle through a closed chain of points, or null when they do not lie on one.
function fitCircle(THREE, ring) {
  if (ring.length < 8) return null;
  const middle = ring.reduce((sum, p) => sum.add(p), new THREE.Vector3()).divideScalar(ring.length);
  const arms = ring.map((p) => p.clone().sub(middle));
  const axis = new THREE.Vector3();
  arms.forEach((a, i) => axis.add(a.clone().cross(arms[(i + 1) % arms.length])));
  if (!axis.lengthSq()) return null;
  axis.normalize();
  const u = arms[0].clone().addScaledVector(axis, -arms[0].dot(axis)).normalize();
  const w = axis.clone().cross(u);
  // Least squares of x^2 + y^2 = 2ax + 2by + c about the mean of the points.
  const flat = arms.map((a) => [a.dot(u), a.dot(w)]);
  let xx = 0, xy = 0, yy = 0, xz = 0, yz = 0, z = 0;
  for (const [x, y] of flat) {
    const s = x * x + y * y;
    xx += x * x; xy += x * y; yy += y * y; xz += x * s; yz += y * s; z += s;
  }
  const det = 2 * (xx * yy - xy * xy);
  if (!det) return null;
  const a = (xz * yy - yz * xy) / det;
  const b = (yz * xx - xz * xy) / det;
  const radius = Math.sqrt(z / ring.length + a * a + b * b);
  const off = ROUND_TOLERANCE * radius;
  // A long chord means a polygon whose corners happen to lie on a circle.
  const chord = 2 * radius * Math.sin((SMOOTH_TURN * Math.PI) / 360);
  const onCircle = flat.every(([x, y], i) => Math.abs(Math.hypot(x - a, y - b) - radius) <= off
    && Math.abs(arms[i].dot(axis)) <= off && ring[i].distanceTo(ring[(i + 1) % ring.length]) <= chord);
  if (!onCircle) return null;
  return {centre: middle.addScaledVector(u, a).addScaledVector(w, b), axis, radius};
}

// The feature edges of a part in its own frame: points, segments, corners and circles.
function buildEdges(THREE, part) {
  const step = (part.homeBox.getSize(new THREE.Vector3()).length() || 1) * 1e-6;
  const ids = new Map();
  const points = [];
  const segments = [];
  const seen = new Set();
  const point = new THREE.Vector3();
  for (const mesh of meshesOf(part)) {
    const edges = new THREE.EdgesGeometry(mesh.geometry, EDGE_ANGLE);
    const {position} = edges.attributes;
    const matrix = homeMatrix(part, mesh);
    const ends = [];
    for (let i = 0; i < position.count; i++) {
      point.fromBufferAttribute(position, i).applyMatrix4(matrix);
      const key = `${Math.round(point.x / step)},${Math.round(point.y / step)},${Math.round(point.z / step)}`;
      let id = ids.get(key);
      if (id === undefined) {
        id = points.push(point.clone()) - 1;
        ids.set(key, id);
      }
      ends.push(id);
      if (i % 2 === 0) continue;
      const [a, b] = ends.splice(0, 2);
      const edge = a < b ? `${a},${b}` : `${b},${a}`;
      if (a === b || seen.has(edge)) continue;
      seen.add(edge);
      segments.push([a, b]);
    }
    edges.dispose();
  }
  const at = points.map(() => []);
  segments.forEach(([a, b], s) => { at[a].push(s); at[b].push(s); });
  const other = (s, v) => (segments[s][0] === v ? segments[s][1] : segments[s][0]);
  // At each vertex, pair the segments that carry on most smoothly into one another.
  const next = segments.map(() => new Map()); // segment -> vertex -> segment
  const corners = [];
  at.forEach((list, v) => {
    const out = list.map((s) => points[other(s, v)].clone().sub(points[v]).normalize());
    const pairs = [];
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        const turn = 180 - (out[i].angleTo(out[j]) * 180) / Math.PI;
        if (turn <= SMOOTH_TURN) pairs.push([turn, list[i], list[j]]);
      }
    }
    for (const [, s, t] of pairs.sort((x, y) => x[0] - y[0])) {
      if (next[s].has(v) || next[t].has(v)) continue;
      next[s].set(v, t);
      next[t].set(v, s);
    }
    if (list.length !== 2 || !next[list[0]].has(v)) corners.push(v);
  });
  const circles = [];
  const circleOf = new Array(segments.length).fill(null);
  const done = new Array(segments.length).fill(false);
  segments.forEach(([, end], first) => {
    const chain = [];
    const ring = [];
    let s = first;
    let v = end;
    while (s !== undefined && !done[s]) {
      done[s] = true;
      chain.push(s);
      ring.push(points[v]);
      s = next[s].get(v);
      if (s !== undefined) v = other(s, v);
    }
    if (s !== first) return; // an open chain
    const circle = fitCircle(THREE, ring);
    if (!circle) return;
    circle.id = circles.push(circle) - 1;
    circle.ring = ring;
    for (const member of chain) circleOf[member] = circle;
  });
  return {points, segments, corners, circles, circleOf};
}

// Neighbours, corners and normals of a mesh's triangles, for telling flat faces apart.
function buildFaces(THREE, geometry) {
  geometry.computeBoundingSphere();
  const step = (geometry.boundingSphere.radius || 1) * 1e-6;
  const {position} = geometry.attributes;
  const index = geometry.index;
  const count = (index ? index.count : position.count) / 3;
  const ids = new Map();
  const points = [];
  const faces = [];
  const edges = new Map();
  const point = new THREE.Vector3();
  const edgeKey = (a, b) => (a < b ? `${a},${b}` : `${b},${a}`);
  for (let t = 0; t < count; t++) {
    const corners = [0, 1, 2].map((k) => {
      point.fromBufferAttribute(position, index ? index.getX(t * 3 + k) : t * 3 + k);
      const key = point.toArray().map((v) => Math.round(v / step)).join();
      if (!ids.has(key)) ids.set(key, points.push(point.clone()) - 1);
      return ids.get(key);
    });
    const normal = new THREE.Triangle(...corners.map((i) => points[i])).getNormal(new THREE.Vector3());
    faces.push({corners, normal});
    for (let k = 0; k < 3; k++) {
      const key = edgeKey(corners[k], corners[(k + 1) % 3]);
      if (!edges.has(key)) edges.set(key, []);
      edges.get(key).push(t);
    }
  }
  return {points, faces, edges, edgeKey};
}

// True for a triangle of a flat face. A facet of a curved surface bends slightly into a
// neighbour of about its own width; a flat face beside a rounding is much wider.
function isFlat(THREE, {points, faces, edges, edgeKey}, seed) {
  const normal = faces[seed].normal;
  const region = new Set([seed]);
  const bends = [];
  for (const t of region) {
    const {corners} = faces[t];
    for (let k = 0; k < 3; k++) {
      const a = corners[k];
      const b = corners[(k + 1) % 3];
      for (const n of edges.get(edgeKey(a, b))) {
        if (region.has(n)) continue;
        const angle = degrees(faces[n].normal.dot(normal));
        if (angle < PARALLEL) region.add(n);
        else if (angle < EDGE_ANGLE) {
          bends.push([a, b, faces[n].corners.find((c) => c !== a && c !== b)]);
        }
      }
    }
  }
  const corners = [...new Set([...region].flatMap((t) => faces[t].corners))];
  const line = new THREE.Line3();
  const near = new THREE.Vector3();
  const off = (i) => line.closestPointToPoint(points[i], false, near).distanceTo(points[i]);
  return !bends.some(([a, b, c]) => {
    line.set(points[a], points[b]);
    const width = off(c) * 3;
    return corners.every((i) => off(i) <= width);
  });
}

const stampOf = (part) => [...part.homeBox.min.toArray(), ...part.homeBox.max.toArray()].join();

export class SceneMeasure {
  static id = "measure";

  constructor(view) {
    this.view = view;
    this.edges = new WeakMap(); // part.object -> buildEdges
    this.faces = new WeakMap(); // geometry -> buildFaces
    this.pending = null; // the first end of a measurement
    this.over = null; // what a click would take now
    this.layer = h("div", {class: "measure-layer"});
    this.layer.innerHTML = "<svg></svg>"; // the parser gives it the SVG namespace
    this.svg = this.layer.firstChild;
    this.labels = h("div");
    this.layer.append(this.labels);
    view.viewer.append(this.layer);
    this.onLeave = () => { this.over = null; view.draw(); };
    view.canvas.addEventListener("pointerleave", this.onLeave);
    this.onKey = (event) => {
      const active = view.isFull || document.activeElement === view;
      if (event.key !== "Escape" || !active || !this.pending) return;
      this.pending = null;
      view.draw();
    };
    window.addEventListener("keydown", this.onKey);
  }

  get on() {
    return this.view.state.tool === "measure";
  }

  tools() {
    return [
      {
        id: "measure", slot: "use", label: "Measure",
        title: "Distance, angle and hole diameter",
        action: () => this.view.useTool("measure"), pressed: () => this.on,
      },
      {
        id: "measure.clear", slot: "use", label: "Clear", title: "Clear the measurements",
        action: () => this.clear(),
      },
    ];
  }

  key(name) {
    if (name === "measure") this.view.useTool("measure");
    else if (name === "measure.clear") this.clear();
    else return false;
    return true;
  }

  clear() {
    this.view.state.measure = [];
    this.pending = null;
    this.view.draw();
  }

  hover(event) {
    this.view.cross.hidden = true;
    this.over = this.snap(event);
    this.view.draw();
  }

  click(picked, event) {
    const keyboard = !event.type; // Enter gives a bare position, not a pointer event
    if (keyboard && this.pending?.circle && this.pending.camera === this.cameraKey()) {
      this.finish({kind: "diameter", a: this.pending}, event);
      return true;
    }
    const taken = this.snap(event);
    if (!taken) return true;
    const end = this.end(taken);
    const first = this.pending;
    if (!first) this.pending = {...end, camera: this.cameraKey()};
    else if (end.circle && first.circle && end.part === first.part && end.circle.id === first.circle.id) {
      this.finish({kind: "diameter", a: first}, event);
      return true;
    } else if (this.world(first).distanceTo(this.world(end)) > (this.view.diagonal || 1) * 1e-6) {
      this.finish({kind: "line", a: first, b: end}, event);
      return true;
    }
    this.view.draw();
    return true;
  }

  cameraKey() {
    const {camera, controls} = this.view;
    return [...camera.position.toArray(), ...controls.target.toArray(), camera.zoom].join();
  }

  finish(made, event) {
    const {view} = this;
    this.pending = null;
    view.state.measure = [...(view.state.measure || []), made];
    view.draw();
    const found = this.read(made);
    const record = {
      kind: found.kind, value: round(found.value), units: view.units,
      parts: [made.a, made.b].filter(Boolean).map((end) => this.part(end).name),
      points: found.points.map((p) => p.toArray().map(round)),
    };
    if (found.angle !== undefined) record.angle = round(found.angle);
    view.action("input", record, event);
  }

  part(end) {
    return this.view.parts.find((p) => p.id === end.part);
  }

  world(end, point = end.p) {
    return new this.view.THREE.Vector3(...point).applyMatrix4(this.part(end).moved);
  }

  // A snap as the end of a measurement; only now is a surface tested for flatness.
  end({part, p, kind, circle, surface}) {
    let normal = null;
    if (surface) {
      const {mesh, face} = surface;
      let faces = mesh && this.faces.get(mesh.geometry);
      if (mesh && !faces) this.faces.set(mesh.geometry, faces = buildFaces(this.view.THREE, mesh.geometry));
      if (!mesh || isFlat(this.view.THREE, faces, face)) {
        normal = surface.normal.clone()
          .transformDirection(part.moved.clone().invert()).toArray();
      }
    }
    return {
      part: part.id, stamp: stampOf(part), p: p.toArray(), n: normal,
      circle: kind === 2 && circle
        ? {id: circle.id, centre: circle.centre.toArray(), axis: circle.axis.toArray(), radius: circle.radius}
        : null,
    };
  }

  // Value, label lines and dimension line of a measurement where its parts are now.
  read({kind, a, b}) {
    const {THREE} = this.view;
    const unit = this.view.units ? ` ${this.view.units}` : "";
    const length = (v) => `${Math.abs(v).toFixed(2)}${unit}`;
    if (kind === "diameter") {
      const centre = this.world(a, a.circle.centre);
      const from = this.world(a);
      return {
        kind, value: 2 * a.circle.radius, points: [centre],
        line: [from, centre.clone().multiplyScalar(2).sub(from)],
        text: [`Ø ${length(2 * a.circle.radius)}`],
      };
    }
    const start = this.world(a);
    const end = this.world(b);
    const parts = (to) => ["x", "y", "z"]
      .map((axis) => `d${axis} ${Math.abs(to[axis] - start[axis]).toFixed(2)}`).join("  ") + unit;
    const found = {
      kind: "distance", value: start.distanceTo(end), points: [start, end], line: [start, end],
    };
    if (a.n && b.n) {
      const [na, nb] = [a, b].map((e) => new THREE.Vector3(...e.n).transformDirection(this.part(e).moved));
      const angle = degrees(na.dot(nb));
      if (angle < PARALLEL) {
        const gap = end.clone().sub(start).dot(na);
        const foot = start.clone().addScaledVector(na, gap);
        return {
          ...found, kind: "faces", value: Math.abs(gap), line: [start, foot], aside: [foot, end],
          text: [`faces ${length(gap)}`, parts(foot)],
        };
      }
      return {...found, angle, text: [length(found.value), parts(end), `angle ${angle.toFixed(2)}°`]};
    }
    return {...found, text: [length(found.value), parts(end)]};
  }

  // ---- what a click would take -----------------------------------------------------

  // The surface seen at the pointer: a part's own, or the cut face that covers it.
  seen(event) {
    const {view} = this;
    const picked = view.pick(event);
    if (!picked) return null;
    const {hit, ray} = picked;
    const part = hit.object.userData.part;
    const normal = hit.face.normal.clone()
      .applyNormalMatrix(new view.THREE.Matrix3().getNormalMatrix(hit.object.matrixWorld));
    if (hit.object.matrixWorld.determinant() < 0) normal.negate();
    if (view.cutOn.value > 0.5 && part.cap?.visible && normal.dot(ray.direction) > 0) {
      const point = ray.intersectPlane(view.plane, new view.THREE.Vector3());
      const distance = point ? point.distanceTo(ray.origin) : Infinity;
      if (distance < hit.distance) {
        return {part, point, ray, distance, surface: {normal: view.plane.normal.clone()}};
      }
    }
    return {
      part, point: hit.point, ray, distance: hit.distance,
      surface: {normal, mesh: hit.object, face: hit.faceIndex},
    };
  }

  // Corner, circle centre, edge point, surface point: the first of these within reach.
  snap(event) {
    const {view} = this;
    const {THREE, camera} = view;
    camera.updateMatrixWorld();
    const rect = view.canvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const toScreen = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    const found = [];
    const eye = camera.getWorldDirection(new THREE.Vector3());
    const offer = (kind, part, p, pixels, circle) => {
      const world = p.clone().applyMatrix4(part.moved);
      if (view.cutOn.value > 0.5 && view.plane.distanceToPoint(world) < -(view.diagonal || 1) * 1e-6) return;
      found.push({kind, part, p, world, pixels, circle, depth: world.clone().sub(camera.position).dot(eye)});
    };
    for (const part of view.parts) {
      if (!view.isShown(part) || !part.object.visible || view.setting(part, "opacity") <= 0.02) continue;
      let edges = this.edges.get(part.object);
      if (!edges) this.edges.set(part.object, edges = buildEdges(THREE, part));
      const e = new THREE.Matrix4().multiplyMatrices(toScreen, part.moved).elements;
      // Screen position and clip w of a point; w <= 0 lies behind the camera.
      const project = (p) => {
        const w = e[3] * p.x + e[7] * p.y + e[11] * p.z + e[15];
        return [
          ((e[0] * p.x + e[4] * p.y + e[8] * p.z + e[12]) / w + 1) * rect.width / 2,
          (1 - (e[1] * p.x + e[5] * p.y + e[9] * p.z + e[13]) / w) * rect.height / 2, w,
        ];
      };
      const screen = edges.points.map(project);
      const near = (kind, p, [sx, sy, w], circle) => {
        const pixels = Math.hypot(sx - x, sy - y);
        if (w > 0 && pixels <= SNAP) offer(kind, part, p, pixels, circle);
      };
      for (const v of edges.corners) near(0, edges.points[v], screen[v]);
      for (const circle of edges.circles) near(1, circle.centre, project(circle.centre), circle);
      edges.segments.forEach(([a, b], s) => {
        const [ax, ay, aw] = screen[a];
        const [bx, by, bw] = screen[b];
        if (aw <= 0 || bw <= 0) return;
        const dx = bx - ax;
        const dy = by - ay;
        const t = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
        const pixels = Math.hypot(ax + t * dx - x, ay + t * dy - y);
        if (pixels > SNAP) return;
        // The same place on the edge in space, undoing the perspective.
        const along = (t * aw) / ((1 - t) * bw + t * aw);
        const p = edges.points[a].clone().lerp(edges.points[b], along);
        const circle = edges.circleOf[s];
        // On the true circle, not on the chord that the mesh draws.
        if (circle) p.sub(circle.centre).setLength(circle.radius).add(circle.centre);
        offer(2, part, p, pixels, circle);
      });
    }
    found.sort((a, b) => a.kind - b.kind || Math.round(a.pixels / 2) - Math.round(b.pixels / 2)
      || a.depth - b.depth);
    const tolerance = (view.diagonal || 1) * 2e-3;
    const hidden = ({world}) => {
      const at = world.clone().project(camera);
      const hit = this.seen({
        clientX: rect.left + ((at.x + 1) / 2) * rect.width,
        clientY: rect.top + ((1 - at.y) / 2) * rect.height,
      });
      return hit && hit.distance < world.clone().sub(hit.ray.origin).dot(hit.ray.direction) - tolerance;
    };
    const visible = found.slice(0, CHECKS).find((candidate) => !hidden(candidate));
    if (visible) return visible;
    const hit = this.seen(event);
    if (!hit) return null;
    const p = hit.point.clone().applyMatrix4(hit.part.moved.clone().invert());
    return {kind: 3, part: hit.part, p, surface: hit.surface};
  }

  // ---- drawing ----------------------------------------------------------------------

  frame() {
    const {view} = this;
    if (!this.on) this.pending = this.over = null;
    else if (!view.cross.hidden) {
      const {x, y} = view.cross.getBoundingClientRect();
      this.over = this.snap({clientX: x, clientY: y});
    }
    this.dropStale();
    const all = view.state.measure || [];
    const clear = view.tools.use.querySelector('[data-scene-tool="measure.clear"]');
    if (clear) clear.hidden = !all.length;
    view.camera.updateMatrixWorld();
    this.svg.replaceChildren();
    this.labels.replaceChildren();
    const shown = (end) => this.part(end)?.object?.visible;
    for (const made of all) {
      if (!shown(made.a) || (made.b && !shown(made.b))) continue;
      const found = this.read(made);
      const [from, to] = found.line;
      this.line(from, to, "measure-line");
      if (found.aside) this.line(...found.aside, "measure-aside");
      for (const point of [from, to]) this.mark(point, 3);
      this.label(from.clone().lerp(to, 0.5), found.text, "measure-label");
    }
    this.preview(shown);
  }

  // Forget measurements on parts that left the scene or whose geometry changed.
  dropStale() {
    const {view} = this;
    if (view.loading || !view.entries.length) return;
    const same = (end) => {
      const part = this.part(end);
      return Boolean(part) && (!part.object || stampOf(part) === end.stamp);
    };
    if (this.pending && !same(this.pending)) this.pending = null;
    const all = view.state.measure || [];
    const kept = all.filter((made) => same(made.a) && (!made.b || same(made.b)));
    if (kept.length < all.length) view.state.measure = kept;
  }

  preview(shown) {
    const first = this.pending && shown(this.pending) ? this.world(this.pending) : null;
    if (first) this.mark(first, 4);
    const over = this.over;
    if (!over || !over.part.object?.visible) {
      if (first && this.pending.circle) this.label(first, [AGAIN], "measure-hint");
      return;
    }
    const point = over.p.clone().applyMatrix4(over.part.moved);
    if (first) this.line(first, point, "measure-aside");
    const circle = (over.kind === 1 || over.kind === 2) && over.circle;
    if (circle) {
      const ring = circle.ring.map((p) => this.screen(p.clone().applyMatrix4(over.part.moved)));
      this.shape("polygon", {class: "measure-ring", points: ring.map((p) => p.join()).join(" ")});
    }
    const [x, y] = this.screen(point);
    const mark = {class: "measure-snap", "data-snap": NAMES[over.kind]};
    if (over.kind === 0) this.shape("rect", {...mark, x: x - 5, y: y - 5, width: 10, height: 10});
    else if (over.kind === 1) this.shape("circle", {...mark, cx: x, cy: y, r: 6});
    else if (over.kind === 2) this.shape("path", {...mark, d: `M${x - 6} ${y}l6 -6 6 6 -6 6z`});
    else this.shape("circle", {...mark, cx: x, cy: y, r: 3});
    const name = circle && over.kind === 2 ? "circle edge" : NAMES[over.kind];
    const same = over.kind === 2 && over.part.id === this.pending?.part
      && circle && circle.id === this.pending.circle?.id;
    this.label(point, same ? [name, AGAIN] : [name], "measure-hint");
  }

  screen(point) {
    const p = point.clone().project(this.view.camera);
    const {clientWidth, clientHeight} = this.view.canvas;
    return [((p.x + 1) / 2) * clientWidth, ((1 - p.y) / 2) * clientHeight];
  }

  shape(tag, attributes) {
    const node = document.createElementNS(this.svg.namespaceURI, tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    this.svg.append(node);
  }

  line(from, to, kind) {
    const [x1, y1] = this.screen(from);
    const [x2, y2] = this.screen(to);
    this.shape("line", {class: kind, x1, y1, x2, y2});
  }

  mark(point, r) {
    const [cx, cy] = this.screen(point);
    this.shape("circle", {class: "measure-end", cx, cy, r});
  }

  label(point, lines, kind) {
    const [x, y] = this.screen(point);
    const node = h("div", {class: kind}, ...lines.map((text) => h("div", {}, text)));
    node.style.left = `${x}px`;
    node.style.top = `${y}px`;
    this.labels.append(node);
  }

  dispose() {
    window.removeEventListener("keydown", this.onKey);
    this.view.canvas.removeEventListener("pointerleave", this.onLeave);
    this.layer.remove();
  }
}
