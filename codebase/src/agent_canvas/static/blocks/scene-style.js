// Extra stylesheet of canvas-scene (the shared block sheet is in style.js). It is
// adopted next to the shared one, so the scene's own rules stay in this file.
const CSS = `
.scene {
  display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-start;
  container: scene / inline-size;
}
.scene-main { flex: 1 1 380px; min-width: 0; }
.scene-side { flex: 0 1 290px; min-width: 230px; width: 290px; }
@container scene (max-width: 681px) { .scene-side { flex-basis: 100%; width: 100%; } }
.scene .viewer { background: var(--ac-subtle); }
.scene-status {
  position: absolute; left: 8px; bottom: 8px; padding: 2px 8px; font-size: 12px;
  border-radius: 10px; color: var(--ac-fg); background: var(--ac-surface);
  border: 1px solid var(--ac-border); pointer-events: none;
}
.scene-tools { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 8px; align-items: center; }
.scene-tools .group { display: flex; gap: 4px; align-items: center; }
.scene-tools .group-label { font-size: 12px; color: var(--ac-muted); margin-right: 2px; }
.scene button { padding: 2px 9px; font-size: 13px; }
.scene button[aria-pressed="true"] {
  background: var(--ac-accent); border-color: var(--ac-accent); color: var(--ac-accent-fg);
}
.scene input[type="range"] {
  min-width: 0; margin: 0; padding: 0; border: 0; background: none;
  accent-color: var(--ac-accent);
}
.scene-tools input[type="range"] { width: 120px; }
.part-list input[type="range"] { width: 100%; }
.scene .section-value { font-size: 12px; color: var(--ac-muted); min-width: 8em; }
.scene .size-note { margin-left: auto; font-size: 12px; }

.part-list {
  font-size: 13px; max-height: var(--scene-height, 480px); overflow-x: hidden; overflow-y: auto;
}
.part-list h3 { margin: 0 0 4px; font-size: 13px; font-weight: 600; }
.part-list .count { color: var(--ac-muted); font-weight: 400; }
.part-row, .group-row {
  display: grid; align-items: center; column-gap: 6px; min-height: 26px;
  border-bottom: 1px solid var(--ac-border);
}
.part-row { grid-template-columns: 16px 16px minmax(0, 1fr) 20px 64px; padding-left: 18px; }
.group-row { grid-template-columns: 16px 16px minmax(0, 1fr) 20px 64px; font-weight: 600; }
.part-row input[type="checkbox"], .group-row input[type="checkbox"] {
  width: 14px; height: 14px; margin: 0; padding: 0; accent-color: var(--ac-accent);
}
.chevron {
  display: flex; align-items: center; justify-content: center; width: 16px; height: 16px;
  padding: 0 !important; border: 0 !important; background: none !important;
}
.chevron svg { fill: var(--ac-muted); display: block; }
.chevron[aria-expanded="false"] svg { transform: rotate(-90deg); }
.scene .fold-list {
  all: unset; box-sizing: border-box; cursor: default; display: block; width: 100%;
}
.see-through {
  display: flex; padding: 1px !important; border: 0 !important; background: none !important;
  color: var(--ac-muted);
}
.see-through[aria-pressed="true"] { color: var(--ac-accent) !important; }

/* tools of the full view; a small view shows only its own (SCN-10) */
.scene .bar { display: contents; }
.feature-tools, .axis-cross { display: none; }
.scene .viewer .enlarge[hidden] { display: none; }
/* the element itself fills the page, so comments and screenshots find it there */
:host(:state(full)) {
  display: block; position: fixed; inset: 0; z-index: 20;
  margin: 0 !important; width: auto !important; max-width: none !important; /* the page's own rules win without it */
}
.scene.full {
  position: absolute; inset: 0; display: block; background: var(--ac-subtle);
  border: 0; border-radius: 0; padding: 0;
}
.scene.full .scene-main, .scene.full .viewer { position: absolute; inset: 0; }
.scene.full .viewer { border: 0; border-radius: 0; }
/* the lower right corner belongs to the window's own Send button */
.scene.full .enlarge { top: 14px; right: auto; left: 14px; z-index: 2; opacity: 1; }
.scene.full .feature-tools:not(:empty) { display: flex; gap: 4px; align-items: center; }
.scene.full .bar, .scene.full .scene-side {
  position: absolute; z-index: 2; background: var(--ac-surface); color: var(--ac-fg);
  border: 1px solid var(--ac-border); border-radius: 10px; box-shadow: 0 2px 10px rgb(0 0 0 / .18);
}
.scene.full .bar { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center; padding: 6px 10px; }
/* the groups of the upper bar share its rows, so that these are filled */
.scene.full .bar-view { gap: 4px; }
.scene.full .bar-view .group, .scene.full .bar-view .feature-tools:not(:empty) { display: contents; }
.scene.full .bar-view > * + * .group-label { margin-left: 8px; }
.with-label { display: flex; gap: 6px; align-items: center; } /* never at the end of a row alone */
.scene.full .bar-view { top: 12px; right: 298px; max-width: calc(100% - 330px); }
.scene.full.list-folded .bar-view { right: 160px; max-width: calc(100% - 180px); }
/* an enlarged small view keeps its way back at the upper left */
.scene.full:not(.page) .bar-view { max-width: calc(100% - 366px); }
.scene.full:not(.page).list-folded .bar-view { max-width: calc(100% - 226px); }
/* between the size note and the window's Send button */
.scene.full .bar-use {
  bottom: 14px; left: calc(50% + 66px); transform: translateX(-50%);
  width: max-content; max-width: calc(100% - 290px); box-sizing: border-box;
}
.scene.full .scene-side { top: 12px; right: 12px; width: 274px; min-width: 0; padding: 10px 12px; }
.scene.full.list-folded .scene-side { width: 136px; }
.scene.full .part-list { max-height: calc(100vh - 110px); }
.scene.full .fold-list { cursor: pointer; }
.scene.full .fold-list h3::after { content: " ▾"; color: var(--ac-muted); }
.scene.full.list-folded .fold-list h3::after { content: " ▸"; }
.scene.full .fold-list:focus-visible { outline: 2px solid var(--ac-accent); border-radius: 4px; }
.scene.full .size-note { position: absolute; left: 104px; bottom: 22px; }
.scene.full .scene-status { left: 50%; bottom: 70px; }
.scene.full .axis-cross { display: block; position: absolute; left: 14px; bottom: 10px; pointer-events: none; }
.scene.full .axis-cross[hidden] { display: none; }
.viewer.using canvas { cursor: crosshair; }
.scene { color-scheme: light dark; }
.scene:not(.full) .viewer canvas:focus-visible { outline: 2px solid var(--ac-accent); outline-offset: -2px; }
.scene.full .viewer canvas:focus-visible { outline: none; } /* the full view has the keys anyway */
.pick-cross { position: absolute; width: 0; height: 0; pointer-events: none; }
.pick-cross::before, .pick-cross::after {
  content: ""; position: absolute; background: var(--ac-accent);
}
.pick-cross::before { left: -9px; top: -1px; width: 18px; height: 2px; }
.pick-cross::after { left: -1px; top: -9px; width: 2px; height: 18px; }
.menu { position: relative; }
.menu-items {
  position: absolute; top: calc(100% + 8px); left: 0; display: grid; gap: 4px; padding: 6px;
  min-width: 130px; background: var(--ac-surface); border: 1px solid var(--ac-border);
  border-radius: 8px; box-shadow: 0 2px 10px rgb(0 0 0 / .18);
}
.menu-items[hidden] { display: none; }
.menu-items button { text-align: left; }
.section-extra { display: contents; }
.section-extra[hidden] { display: none; }
.swatch {
  position: relative; display: block; width: 14px; height: 14px; border-radius: 3px;
  border: 1px solid var(--ac-border); cursor: pointer; overflow: hidden;
}
.swatch input {
  position: absolute; inset: 0; width: 100%; height: 100%; min-width: 0; padding: 0;
  border: 0; opacity: 0; cursor: pointer;
}
.part-name { min-width: 0; overflow-wrap: anywhere; line-height: 1.25; padding: 2px 0; }
.part-row[data-status="pending"] .part-name { color: var(--ac-muted); }
.part-row[data-status="error"] .part-name { color: var(--ac-danger); }
.part-note { grid-column: 3 / -1; font-size: 12px; color: var(--ac-muted); padding-bottom: 2px; }
.part-note.error { color: var(--ac-danger); }
.part-bar { grid-column: 1 / -1; height: 2px; background: transparent; }
.part-bar > div { height: 100%; width: 0; background: var(--ac-accent); }
.part-row[data-status="ready"] .part-bar, .part-row[data-status="pending"] .part-bar { display: none; }

/* model versions and what changed between them (SCN-18) */
.versions { display: none; }
.scene.full .versions:not([hidden]) { display: contents; }
.version-steps, .version-legend { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
.version-steps { margin-left: 8px; }
.version-steps button { max-width: 14em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.version-legend { column-gap: 10px; font-size: 12px; }
.version-kind::before {
  content: ""; display: inline-block; width: 10px; height: 10px; margin-right: 4px;
  border-radius: 2px; background: var(--kind);
}

/* panels under the view bar: explode (SCN-14) and motion (SCN-19) */
.scene-panel {
  position: absolute; top: calc(100% + 8px); right: -1px; width: 260px; box-sizing: border-box;
  max-height: calc(100vh - 200px); overflow-y: auto; padding: 8px 10px; font-size: 13px;
  background: var(--ac-surface); color: var(--ac-fg); border: 1px solid var(--ac-border);
  border-radius: 10px; box-shadow: 0 2px 10px rgb(0 0 0 / .18);
}
.scene-panel[hidden] { display: none; }
.scene .menu-items { z-index: 1; }
.panel-row { display: flex; gap: 8px; align-items: center; }
.panel-row input[type="range"] { flex: 1; }
.panel-value { min-width: 4em; text-align: right; font-variant-numeric: tabular-nums; }
.motion-joints { display: grid; gap: 6px; margin-bottom: 8px; }
.joint-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 2px 8px; align-items: center; }
.joint-row input[type="range"] { grid-column: 1 / -1; width: 100%; }
.scene .joint-name { justify-self: start; overflow-wrap: anywhere; text-align: left; }
.joint-row.selected .joint-name { border-color: var(--ac-accent); font-weight: 600; }

/* labels (SCN-13) */
.scene-labels { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
.scene-labels[hidden], .scene-label[hidden] { display: none; }
.scene-labels svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.scene-labels line { stroke: var(--ac-fg); stroke-width: 1.5; }
.scene-labels circle { fill: var(--ac-fg); }
.scene-label {
  position: absolute; left: 0; top: 0; padding: 3px 8px; font-size: 13px; line-height: 18px;
  white-space: nowrap; color: var(--ac-fg); background: var(--ac-surface);
  border: 1px solid var(--ac-border); border-radius: 7px;
}
/* muted text keeps its contrast, the lead line and the dot fade */
.scene-labels line.behind, .scene-labels circle.behind { opacity: .4; }
.scene-label.behind { color: var(--ac-muted); border-style: dashed; }

/* prepared views (SCN-12) */
.view-tabs { display: none; }
.scene.full .view-tabs {
  position: absolute; z-index: 1; display: flex; flex-wrap: wrap; gap: 4px; padding: 6px;
  width: max-content; max-height: 30%; overflow-y: auto; background: var(--ac-surface);
  border: 1px solid var(--ac-border); border-radius: 10px; box-shadow: 0 2px 10px rgb(0 0 0 / .18);
}
.scene.full .view-tabs[hidden] { display: none; }

/* calculated results (SCN-20) and print bed (SCN-21) */
.result-tools button[hidden] { display: none; }
.result-tools select { font: inherit; font-size: 13px; max-width: 11em; padding: 1px 2px; height: 25px; color: var(--ac-fg);
  background: var(--ac-subtle); border: 1px solid var(--ac-border); border-radius: 6px; }
.result-card {
  position: absolute; z-index: 1; left: 8px; top: 8px; width: 180px; max-height: calc(100% - 60px);
  overflow: auto; padding: 8px 10px; font-size: 12px; line-height: 1.3; color: var(--ac-fg);
  background: var(--ac-surface); border: 1px solid var(--ac-border); border-radius: 10px;
}
.scene.full .result-card { left: 14px; }
.scene:not(.full) .result-scale { height: 110px; }
/* a bar group whose only button is hidden takes no room */
.scene.full .bar-use .feature-tools:not(:has(> :not([hidden]))) { display: none; }
.result-card[hidden], .result-max[hidden], .result-tip[hidden], .bed-note[hidden] { display: none; }
.result-card p { margin: 4px 0 0; overflow-wrap: anywhere; }
.result-title { font-weight: 600; font-size: 13px; overflow-wrap: anywhere; }
.result-scale { position: relative; height: clamp(90px, 30vh, 220px); margin: 10px 0 8px; }
.result-bar { width: 18px; height: 100%; }
.result-tick { position: absolute; left: 26px; transform: translateY(50%); white-space: nowrap; }
.result-tick::before { content: ""; position: absolute; left: -8px; top: 50%; width: 5px;
  border-top: 1px solid var(--ac-fg); }
.result-card .result-largest, .result-card .result-factor { font-weight: 600; }
.result-note { color: var(--ac-muted); }
.result-problem { color: var(--ac-danger); }
.result-max { position: absolute; width: 0; height: 0; pointer-events: none; }
.result-max .dot { position: absolute; left: -6px; top: -6px; width: 12px; height: 12px;
  border-radius: 50%; background: #d93025; border: 2px solid #fff; box-shadow: 0 0 0 1px #000; }
.result-max span:last-child, .result-tip {
  position: absolute; white-space: nowrap; padding: 1px 6px; font-size: 12px; color: var(--ac-fg);
  background: var(--ac-surface); border: 1px solid var(--ac-border); border-radius: 6px;
}
.result-max span:last-child { left: 8px; bottom: 6px; }
.result-tip { transform: translate(12px, 8px); pointer-events: none; font-weight: 600; }
.bed-note {
  position: absolute; left: 8px; bottom: 34px; max-width: 45%; padding: 2px 8px; font-size: 12px;
  color: var(--ac-danger); background: var(--ac-surface); border: 1px solid var(--ac-danger);
  border-radius: 8px; pointer-events: none;
}
.scene.full .bed-note { left: 104px; bottom: 44px; max-width: 28%; }

/* part data and measuring (SCN-15, SCN-16) */
.select-card {
  position: absolute; left: 8px; bottom: 8px; z-index: 1; display: grid;
  grid-template-columns: auto auto; gap: 2px 10px; max-width: 320px; padding: 8px 12px;
  font-size: 13px; color: var(--ac-fg); background: var(--ac-surface);
  border: 1px solid var(--ac-border); border-radius: 10px; box-shadow: 0 2px 10px rgb(0 0 0 / .18);
}
.select-card[hidden] { display: none; }
.select-card strong { grid-column: 1 / -1; overflow-wrap: anywhere; }
.scene.full .select-card { left: calc(14px + var(--free-left, 0px)); bottom: 104px; }
.part-row.selected { background: color-mix(in srgb, var(--ac-accent) 22%, transparent); }
.scene .pick-name { all: unset; display: block; width: 100%; cursor: pointer; }
.scene .pick-name:focus-visible { outline: 2px solid var(--ac-accent); }
.measure-layer { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
.measure-layer svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.measure-line, .measure-aside { stroke: var(--ac-accent); stroke-width: 2; }
.measure-aside { stroke-width: 1.2; stroke-dasharray: 4 3; }
.measure-end { fill: var(--ac-accent); }
.measure-ring { fill: none; stroke: var(--ac-accent); stroke-width: 2; }
.measure-snap { fill: none; stroke: var(--ac-accent); stroke-width: 2; }
.measure-snap[data-snap="surface"] { fill: var(--ac-accent); }
.measure-label, .measure-hint {
  position: absolute; white-space: pre; text-align: center; border-radius: 6px;
  font-variant-numeric: tabular-nums;
}
.measure-label {
  transform: translate(-50%, -50%); padding: 3px 8px; font-size: 12px;
  color: var(--ac-accent-fg); background: var(--ac-accent);
}
.measure-label div:first-child { font-size: 14px; font-weight: 650; }
.measure-hint {
  transform: translate(12px, 12px); padding: 1px 6px; font-size: 12px; color: var(--ac-fg);
  background: var(--ac-surface); border: 1px solid var(--ac-border);
}
`;

export const sceneSheet = new CSSStyleSheet();
sceneSheet.replaceSync(CSS);
