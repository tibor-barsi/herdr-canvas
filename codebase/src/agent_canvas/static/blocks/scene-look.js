// How canvas-scene draws the model (SCN-09): part edges, a floor grid with the X and Y
// (or Z) axis lines, a small axis cross in the corner, and the switch between the view
// with perspective and the one without. Edges and grid start on in the full view and off
// in a small one; the owner's choice is kept in ``state.look``.
import { h } from "./base.js";

export const EDGE_ANGLE = 28; // degrees between two faces from which their edge is drawn
const GRID_CELLS = 40;
const AXIS_COLOURS = {x: "#d9534f", y: "#3f9d5a", z: "#4a7fd1"};

// A round grid spacing (1, 2 or 5 times a power of ten) near ``length``.
export function roundStep(length) {
  const power = 10 ** Math.floor(Math.log10(length || 1));
  const factor = [1, 2, 5, 10].find((f) => f * power >= length) || 10;
  return factor * power;
}

export class SceneLook {
  static id = "look";

  constructor(view) {
    this.view = view;
    this.edges = new Map(); // part -> its line objects
    this.grid = null;
    this.gridKey = "";
    this.cross = h("div", {class: "axis-cross", "aria-hidden": "true"});
    this.cross.innerHTML = '<svg viewBox="-40 -40 80 80" width="80" height="80">'
      + ["x", "y", "z"].map((axis) => `<g data-axis="${axis}" stroke="${AXIS_COLOURS[axis]}" `
        + `fill="${AXIS_COLOURS[axis]}"><line stroke-width="2.5"/><text stroke="none" `
        + `text-anchor="middle" dominant-baseline="central" font-size="13" `
        + `font-weight="650">${axis}</text></g>`).join("") + "</svg>";
    view.viewer.append(this.cross);
  }

  get choice() {
    return this.view.state.look || {};
  }

  on(name) {
    return this.choice[name] ?? (name === "perspective" ? true : this.view.isFull);
  }

  toggle(name) {
    this.set({[name]: !this.on(name)});
  }

  set(patch) {
    this.view.state.look = {...this.choice, ...patch};
    this.apply();
    this.view.syncTools();
    this.view.draw();
  }

  key(name) {
    if (!name.startsWith("look.")) return false;
    this.toggle(name.slice(5));
    return true;
  }

  configure() {
    this.apply();
  }

  tools() {
    const tool = (id, label, title) => ({
      id: `look.${id}`, slot: "view", menu: "Look", label, title,
      action: () => this.toggle(id), pressed: () => this.on(id),
    });
    return [
      tool("edges", "Edges", "Draw the edges of the parts"),
      tool("grid", "Grid", "Floor grid with the axis lines"),
      tool("perspective", "Perspective", "Off: lengths compare as in a drawing"),
    ];
  }

  partsChanged() {
    this.apply();
  }

  apply() {
    this.view.setPerspective(this.on("perspective"));
    this.applyEdges();
    this.applyGrid();
    this.cross.hidden = !this.view.isFull;
  }

  applyEdges() {
    const {THREE} = this.view;
    const on = this.on("edges");
    const parts = new Set(this.view.parts.filter((part) => part.object));
    for (const part of [...this.edges.keys()]) if (!part.object) this.edges.delete(part);
    for (const part of parts) {
      let lines = this.edges.get(part);
      if (!lines && on) {
        lines = [];
        const meshes = [];
        part.object.traverse((node) => { if (node.isMesh && !node.userData.helper) meshes.push(node); });
        for (const mesh of meshes) {
          const line = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, EDGE_ANGLE),
            new THREE.LineBasicMaterial({transparent: true}));
          line.raycast = () => {};
          line.userData.helper = true;
          mesh.add(line);
          lines.push(line);
        }
        this.edges.set(part, lines);
      }
      const seeThrough = this.view.setting(part, "opacity") < 1
        || this.view.painted(part, "opacity") < 1;
      for (const line of lines || []) {
        line.visible = on;
        line.material.color.set(seeThrough && this.view.isDark ? "#b9cbe4" : "#14171c");
        line.material.opacity = seeThrough ? 0.35 : 0.75;
      }
    }
  }

  applyGrid() {
    const {view} = this;
    const {THREE} = view;
    const box = view.boxOf(view.parts.filter((part) => view.isShown(part)));
    if (!this.on("grid") || !box) {
      if (this.grid) this.grid.visible = false;
      return;
    }
    const up = view.up;
    const size = box.getSize(new THREE.Vector3());
    const step = roundStep(Math.max(size.x, size.y, size.z) / 10);
    const floor = box.min[up] - step * 0.01;
    const key = [step, floor, up, view.isDark].join();
    if (key !== this.gridKey) {
      this.dropGrid();
      this.gridKey = key;
      const half = (step * GRID_CELLS) / 2;
      // One segment per cell: a line that runs from far away to behind the camera is
      // dropped as a whole by some graphics drivers.
      const at = (a, b) => (up === "z" ? [a, b, 0] : [a, 0, b]);
      const cells = Array.from({length: GRID_CELLS}, (_, i) => -half + i * step);
      const lines = (rows, colour) => {
        const points = rows.flatMap((row) => cells.flatMap((c) => row(c, c + step)));
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
        return new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({color: colour}));
      };
      const along = (v) => (a, b) => [...at(a, v), ...at(b, v)];
      const across = (v) => (a, b) => [...at(v, a), ...at(v, b)];
      const offsets = [...cells, half].filter((v) => Math.abs(v) > step / 2);
      this.grid = new THREE.Group();
      this.grid.add(
        lines(offsets.flatMap((v) => [along(v), across(v)]), view.isDark ? "#39414d" : "#d3d8df"),
        lines([along(0)], AXIS_COLOURS.x), lines([across(0)], AXIS_COLOURS[up === "z" ? "y" : "z"]));
      this.grid.traverse((node) => {
        node.raycast = () => {};
        if (node.material) node.material.clippingPlanes = [];
      });
      this.grid.position[up] = floor;
      view.overlay.add(this.grid);
    }
    this.grid.visible = true;
  }

  // Turn the corner cross with the camera.
  frame() {
    if (this.cross.hidden) return;
    const {THREE, camera} = this.view;
    const turn = camera.quaternion.clone().invert();
    for (const axis of ["x", "y", "z"]) {
      const tip = new THREE.Vector3().setComponent("xyz".indexOf(axis), 1).applyQuaternion(turn);
      const group = this.cross.querySelector(`[data-axis="${axis}"]`);
      group.firstChild.setAttribute("x2", String(tip.x * 25));
      group.firstChild.setAttribute("y2", String(-tip.y * 25));
      group.lastChild.setAttribute("x", String(tip.x * 34));
      group.lastChild.setAttribute("y", String(-tip.y * 34));
    }
  }

  capture() {
    return {perspective: this.on("perspective")};
  }

  restore(saved) {
    if (saved.perspective !== undefined) this.set({perspective: saved.perspective});
  }

  dropGrid() {
    if (!this.grid) return;
    this.view.overlay.remove(this.grid);
    this.grid.traverse((node) => {
      if (node.geometry) node.geometry.dispose();
      if (node.material) node.material.dispose();
    });
    this.grid = null;
    this.gridKey = "";
  }

  dispose() {
    this.dropGrid();
    this.cross.remove();
  }
}
