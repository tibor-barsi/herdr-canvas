// The feature tools of the full 3D view (SCN-10): the upper bar ("view" tools, with
// menus) and the lower bar ("use" tools, one active at a time). A tool is
// ``{id, slot: "view"|"use", label, title, menu, action, pressed}``: ``menu`` puts it
// behind a button of that name; ``pressed()`` tells whether it is on.
import { h } from "./base.js";

export class SceneTools {
  constructor() {
    this.view = h("div", {class: "feature-tools", role: "group", "aria-label": "View tools"});
    this.use = h("div", {class: "feature-tools", role: "group", "aria-label": "Tools"});
    this.buttons = [];
    this.menus = [];
  }

  build(tools) {
    const menus = new Map();
    for (const tool of tools) {
      const button = h("button", {
        type: "button", title: tool.title, "data-scene-tool": tool.id,
        "aria-pressed": tool.pressed ? "false" : null, onclick: () => tool.action(),
      }, tool.label);
      this.buttons.push([button, tool]);
      if (!tool.menu) {
        this[tool.slot].append(button);
        continue;
      }
      if (!menus.has(tool.menu)) menus.set(tool.menu, this.menu(tool.menu, this[tool.slot]));
      menus.get(tool.menu).append(button);
    }
  }

  menu(name, bar) {
    const items = h("div", {class: "menu-items", hidden: true});
    const opener = h("button", {
      type: "button", "aria-expanded": "false", "data-menu": name,
      onclick: () => this.open(items.hidden ? items : null),
    }, `${name} ▾`);
    items.opener = opener;
    this.menus.push(items);
    bar.append(h("div", {class: "menu"}, opener, items));
    return items;
  }

  /** Open one menu and close the others; ``null`` closes all. True when one was open. */
  open(items) {
    const was = this.menus.some((menu) => !menu.hidden);
    for (const menu of this.menus) {
      menu.hidden = menu !== items;
      menu.opener.setAttribute("aria-expanded", String(menu === items));
    }
    return was;
  }

  sync() {
    for (const [button, tool] of this.buttons) {
      if (tool.pressed) button.setAttribute("aria-pressed", String(Boolean(tool.pressed())));
    }
  }
}
