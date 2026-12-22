// Click a part of canvas-scene for its size, volume and mass (SCN-15). The selected part
// keeps its look, the others fade; the selection is kept in ``state.select``.
import { h } from "./base.js";
import { isClosed } from "./scene-load.js";

const FADED = {opacity: 0.12};
const CM_PER_UNIT = {mm: 0.1, cm: 1, m: 100, in: 2.54};

export function meshesOf(part) {
  const meshes = [];
  part.object.traverse((node) => { if (node.isMesh && !node.userData.helper) meshes.push(node); });
  return meshes;
}

// From a mesh's own vertices to the part's frame, without exploded or joint moves.
export const homeMatrix = (part, mesh) => part.moved.clone().invert().multiply(mesh.matrixWorld);

// The corners of a mesh's triangles in the part's frame, nine numbers per triangle.
function triangles(THREE, part, mesh) {
  const {position} = mesh.geometry.attributes;
  const index = mesh.geometry.index;
  const count = index ? index.count : position.count;
  const matrix = homeMatrix(part, mesh);
  const mirrored = matrix.determinant() < 0; // a mirrored mesh turns its triangles over
  const point = new THREE.Vector3();
  const out = new Array(count * 3);
  for (let i = 0; i < count; i++) {
    const corner = mirrored && i % 3 ? i + (i % 3 === 1 ? 1 : -1) : i;
    point.fromBufferAttribute(position, index ? index.getX(corner) : corner).applyMatrix4(matrix);
    point.toArray(out, i * 3);
  }
  return out;
}

// The enclosed volume (signed tetrahedra about ``centre``), or null for an open surface.
function volumeOf(THREE, soup, centre) {
  const local = Float32Array.from(soup, (v, i) => v - centre[i % 3]);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(local, 3));
  if (!isClosed(geometry)) return null;
  let six = 0;
  for (let i = 0; i + 8 < local.length; i += 9) {
    const [ax, ay, az, bx, by, bz, cx, cy, cz] = local.subarray(i, i + 9);
    six += ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx);
  }
  return Math.abs(six / 6);
}

// Size of the box and volume of a part, in the scene's units.
function measureBody(THREE, part) {
  const soups = meshesOf(part).map((mesh) => triangles(THREE, part, mesh));
  const box = new THREE.Box3();
  const point = new THREE.Vector3();
  for (const soup of soups) {
    for (let i = 0; i < soup.length; i += 3) box.expandByPoint(point.fromArray(soup, i));
  }
  const centre = box.getCenter(new THREE.Vector3()).toArray();
  // Each mesh of its own, so that two solids do not cancel; a GLB may also split one
  // closed surface into several meshes (one per material), which only close together.
  const each = soups.map((soup) => volumeOf(THREE, soup, centre));
  const volume = each.every((v) => v !== null) ? each.reduce((a, b) => a + b, 0)
    : volumeOf(THREE, soups.flat(), centre);
  return {size: box.getSize(new THREE.Vector3()).toArray(), volume};
}

const number = (v) => (Math.abs(v) >= 1 ? v.toFixed(2) : v.toPrecision(3));

export class SceneSelect {
  static id = "select";
  static partKeys = {density: "number", material: "string"};

  static problem(scene) {
    const index = scene.parts.findIndex((p) => p.density !== undefined && !(p.density > 0));
    return index < 0 ? null : `part ${index + 1}: "density" must be above 0 (g/cm³)`;
  }

  constructor(view) {
    this.view = view;
    this.bodies = new WeakMap(); // part.object -> measureBody
    this.shown = "";
    this.card = h("div", {class: "select-card", role: "status", hidden: true});
    view.viewer.append(this.card);
    this.onList = (event) => this.listClick(event);
    view.list.element.addEventListener("click", this.onList);
    this.onKey = (event) => {
      const active = view.isFull || document.activeElement === view;
      if (event.key === "Escape" && active && view.state.select) this.select(null);
    };
    window.addEventListener("keydown", this.onKey);
  }

  get on() {
    return this.view.state.tool === "select";
  }

  tools() {
    return [{
      id: "select", slot: "use", label: "Part data",
      title: "Click a part for its size, volume and mass",
      action: () => this.view.useTool("select"), pressed: () => this.on,
    }];
  }

  key(name) {
    if (name !== "select") return false;
    this.view.useTool("select");
    return true;
  }

  click(picked, event) {
    this.select(picked ? picked.hit.object.userData.part : null, event);
    return true;
  }

  // A part's name in the list selects it; the other list controls may rebuild the rows.
  listClick(event) {
    if (!this.on) return;
    const row = event.target.closest(".part-name")?.closest(".part-row");
    const part = row && this.view.parts.find((p) => p.id === row.dataset.part);
    if (part && this.view.isShown(part)) this.select(part, event);
    else this.decorate();
  }

  select(part, event) {
    const {view} = this;
    view.state.select = part ? part.id : null;
    if (part && part.group && view.state.collapsed[part.group]) {
      view.state.collapsed[part.group] = false;
      view.syncList();
    }
    view.draw();
    if (!part) return;
    this.reveal(part);
    view.action("select", {part: part.name}, event);
  }

  // Scroll the list itself, never the page, to the part's row.
  reveal(part) {
    const list = this.view.list.element;
    const row = this.view.list.rows.get(part.id)?.row;
    if (!row) return;
    const a = row.getBoundingClientRect();
    const b = list.getBoundingClientRect();
    if (a.top < b.top) list.scrollTop -= b.top - a.top;
    else if (a.bottom > b.bottom) list.scrollTop += a.bottom - b.bottom;
  }

  frame() {
    const {view} = this;
    if (!this.on) view.state.select = null;
    const part = view.parts.find((p) => p.id === view.state.select) || null;
    // Parts are missing while a rebuilt view loads; only then is the selection kept.
    const gone = part ? part.object && !view.isShown(part) : view.entries.length && !view.loading;
    if (gone) view.state.select = null;
    const chosen = gone || !part?.object ? null : part;
    this.fade(chosen);
    this.decorate();
    this.describe(chosen);
  }

  fade(chosen) {
    const {view} = this;
    let changed = false;
    for (const part of view.parts) {
      const faded = Boolean(chosen) && part !== chosen;
      if (faded === part.paints.has("select")) continue;
      view.setPaint("select", part, faded ? FADED : null);
      changed = true;
    }
    if (!changed) return;
    view.syncSection(); // no cut face on a faded part
    view.feature("look").applyEdges();
  }

  // Mark the row of the selected part; with the tool on, the names are buttons.
  decorate() {
    for (const [id, {row, name}] of this.view.list.rows) {
      row.classList.toggle("selected", id === this.view.state.select);
      const button = name.querySelector("button");
      if (this.on && !button) {
        name.replaceChildren(h("button", {type: "button", class: "pick-name"}, name.textContent));
      } else if (!this.on && button) name.textContent = button.textContent;
    }
  }

  describe(part) {
    const {view} = this;
    this.card.hidden = !part;
    if (!part) return;
    const {density, material} = part.entry.cfg.raw;
    const signature = JSON.stringify([part.object.uuid, part.name, view.units, density, material]);
    if (signature === this.shown) return;
    this.shown = signature;
    let body = this.bodies.get(part.object);
    if (!body) this.bodies.set(part.object, body = measureBody(view.THREE, part));
    const unit = view.units ? ` ${view.units}` : "";
    const cm = CM_PER_UNIT[view.units];
    const rows = [["Size", body.size.map((v) => v.toFixed(2)).join(" × ") + unit]];
    if (body.volume === null) rows.push(["Volume", "open surface, no volume"]);
    else {
      rows.push(["Volume", cm ? `${number(body.volume * cm ** 3)} cm³`
        : `${number(body.volume)} ${view.units || "units"}³`]);
      if (cm && density !== undefined) {
        const grams = body.volume * cm ** 3 * density;
        const mass = grams < 1000 ? `${number(grams)} g` : `${number(grams / 1000)} kg`;
        rows.push(["Mass", material ? `${mass} (${material})` : mass]);
      }
    }
    this.card.replaceChildren(h("strong", {}, part.name),
      ...rows.flatMap(([label, value]) => [h("span", {class: "muted"}, label), h("span", {}, value)]));
  }

  dispose() {
    window.removeEventListener("keydown", this.onKey);
    this.view.list.element.removeEventListener("click", this.onList);
    this.card.remove();
  }
}
