// A small panel under the view bar of the full view, for a tool of that bar (explode,
// motion). One is open at a time: ``state.panel`` holds its name, so it also survives
// page updates.
import { h } from "./base.js";

export class ScenePanel {
  constructor(view, name, label) {
    this.view = view;
    this.name = name;
    this.element = h("div", {
      class: "scene-panel", role: "group", "aria-label": label, "data-panel": name, hidden: true,
    });
    view.viewWrapper.querySelector(".bar-view").append(this.element);
  }

  get open() {
    return this.view.isFull && this.view.state.panel === this.name;
  }

  toggle() {
    this.view.state.panel = this.open ? null : this.name;
    for (const panel of this.element.parentNode.querySelectorAll(".scene-panel")) {
      panel.hidden = !(this.view.isFull && panel.dataset.panel === this.view.state.panel);
    }
    this.view.syncTools();
  }

  sync() {
    this.element.hidden = !this.open;
  }
}
