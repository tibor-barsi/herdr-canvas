// Circle a spot of canvas-scene and write the change (SCN-17). The window's own comments do
// the work: the button starts them with the lasso, and ``describe`` tells what lies under
// any comment that is made over the view.
const RAYS = 60;
const MAX_NAMES = 3; // parts named after the main one
const NAME_LIMIT = 40;

// Names come from files: one line, no control characters, not too long.
const clip = (text) => String(text).replace(/[\s\p{C}]+/gu, " ").trim().slice(0, NAME_LIMIT);

// The middle of the marked area and up to RAYS - 1 points spread evenly over it.
function spread({x, y, w, h, inside}) {
  const middle = [x + w / 2, y + h / 2];
  let points = [];
  // A narrow loop fills little of its box: use a finer grid until it holds enough points.
  for (let wanted = RAYS - 1; w && h && wanted < RAYS * 64; wanted *= 2) {
    const cell = Math.sqrt((w * h) / wanted);
    const columns = Math.min(RAYS - 1, Math.max(1, Math.floor(w / cell)));
    const rows = Math.min(RAYS - 1, Math.max(1, Math.floor(h / cell)));
    const grid = Array.from({length: columns * rows}, (_, i) => [
      x + ((i % columns) + 0.5) * (w / columns), y + (Math.floor(i / columns) + 0.5) * (h / rows),
    ]).filter(([px, py]) => inside(px, py));
    if (grid.length >= RAYS) break;
    points = grid;
  }
  return inside(...middle) ? [middle, ...points] : points;
}

export class SceneChange {
  static id = "change";

  constructor(view) {
    this.view = view;
  }

  tools() {
    return [{
      id: "change", slot: "use", label: "Ask for a change",
      title: "Circle a spot and write what to change", action: () => this.start(),
    }];
  }

  key(name) {
    if (name !== "change") return false;
    this.start();
    return true;
  }

  start() {
    window.agentCanvas.layerSupport.post({type: "comment-start", kind: "lasso"});
  }

  /**
   * What is seen in ``shape``, an area of the window ``{x, y, w, h, inside(x, y)}`` in pixels
   * (a point has no size). Returns null, or ``{parts, text}``: the parts by their share of the
   * area with the place nearest to its middle, in the coordinates of the model file.
   */
  describe(shape) {
    const middle = [shape.x + shape.w / 2, shape.y + shape.h / 2];
    const found = new Map();
    let rays = 0;
    for (const [x, y] of spread(shape)) {
      const seen = this.seenAt(x, y);
      rays += 1;
      if (!seen) continue;
      const away = Math.hypot(x - middle[0], y - middle[1]);
      const entry = found.get(seen.part) || {hits: 0, away: Infinity};
      entry.hits += 1;
      if (away < entry.away) Object.assign(entry, {away, point: seen.point});
      found.set(seen.part, entry);
    }
    if (!found.size) return null;
    const parts = [...found].sort(([, a], [, b]) => b.hits - a.hits).map(([part, {hits, point}]) => ({
      name: clip(part.name), share: hits / rays,
      point: point.clone().applyMatrix4(part.moved.clone().invert()).toArray(),
    }));
    return {parts, text: this.sentence(parts)};
  }

  // The surface that is seen at a window position: the first solid one, else the first
  // see-through one.
  seenAt(clientX, clientY) {
    const {view} = this;
    const {hits, ray} = view.surfacesAt({clientX, clientY});
    const all = hits.map(({object, point, distance}) => ({part: object.userData.part, point, distance}));
    const seen = [...all.filter(({point}) => !view.isCutAway(point)), ...this.cutFaces(all, ray)]
      .sort((a, b) => a.distance - b.distance);
    return seen.find(({part}) => !part.materials.some((m) => m.transparent)) || seen[0] || null;
  }

  // The ray shows a cut face where it enters the kept side inside a closed part, which it
  // then leaves through an odd number of surfaces.
  cutFaces(hits, ray) {
    const {plane, parts, THREE} = this.view;
    if (ray.direction.dot(plane.normal) <= 0) return [];
    const cut = parts.filter((part) => part.cap && part.cap.visible);
    const point = cut.length && ray.intersectPlane(plane, new THREE.Vector3());
    if (!point) return [];
    const distance = point.distanceTo(ray.origin);
    return cut.filter((part) => {
      // An edge between two triangles is hit twice at the same distance.
      const behind = hits.filter((hit) => hit.part === part && hit.distance > distance);
      return new Set(behind.map((hit) => hit.distance.toPrecision(6))).size % 2 === 1;
    }).map((part) => ({part, point, distance}));
  }

  // One line for the agent and the owner's comment box.
  sentence([first, ...others]) {
    const {view} = this;
    // About what a pixel resolves when the whole model is in view.
    const digits = Math.min(6, Math.max(1, Math.ceil(-Math.log10(view.diagonal / 500))));
    const place = first.point.map(
      (value, i) => `${"xyz"[i]} ${Number(value.toFixed(digits)).toFixed(digits)}`).join(", ");
    const version = clip(view.feature("versions").label);
    const names = others.slice(0, MAX_NAMES).map((part) => part.name);
    if (others.length > MAX_NAMES) names.push(`${others.length - MAX_NAMES} more`);
    return `3D view "${clip(view.getAttribute("data-canvas-id"))}"${version && ` (${version})`}: `
      + `${first.name} at ${place}${view.units && ` ${clip(view.units)}`}`
      + (names.length ? `; also ${names.join(", ")}` : "");
  }
}
