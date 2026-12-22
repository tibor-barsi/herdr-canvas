// The features of canvas-scene, one class per file, in the order they are called.
//
// Static members: ``id``; optional: ``keys`` and ``partKeys`` (config keys and their types,
// for checkSchema), ``problem(scene)`` (problem text or null). The constructor gets the
// CanvasScene. Optional methods: ``configure(scene)`` (each config change), ``tools()``
// (toolbar entries, see scene-tools.js), ``partsChanged()``, ``frame()`` (before each
// drawing), ``click(picked, event)`` (a click on the view while one of its ``use`` tools is
// active; true when used), ``hover(event)`` (the pointer moves while its tool is active),
// ``key(name, argument)`` (a key ``scene.NAME[:ARGUMENT]``; true when used), ``capture()`` and ``restore(saved)`` (its share of a prepared
// view), ``paint(context)`` (its share of the snapshot, in CSS pixels) and ``dispose()``.
// ``names()`` gives ``[where, name]`` of the parts a feature names; they are checked once all
// parts are loaded.
import { SceneBed } from "./scene-bed.js";
import { SceneChange } from "./scene-change.js";
import { SceneExplode } from "./scene-explode.js";
import { SceneLabels } from "./scene-labels.js";
import { SceneLook } from "./scene-look.js";
import { SceneMeasure } from "./scene-measure.js";
import { SceneMotion } from "./scene-motion.js";
import { SceneResults } from "./scene-results.js";
import { SceneSelect } from "./scene-select.js";
import { SceneTabs } from "./scene-tabs.js";
import { SceneVersions } from "./scene-versions.js";

export const FEATURES = [
  SceneLook, SceneExplode, SceneMotion, SceneVersions, SceneResults, SceneBed, SceneLabels,
  SceneSelect, SceneMeasure, SceneChange, SceneTabs,
];

/** Config keys that the features add to a scene or, with ``partKeys``, to a part. */
export function featureKeys(which = "keys") {
  return Object.assign({}, ...FEATURES.map((feature) => feature[which] || {}));
}

/** The first problem a feature finds in ``scene``, or null. */
export function featureProblem(scene) {
  for (const feature of FEATURES) {
    const problem = feature.problem ? feature.problem(scene) : null;
    if (problem) return problem;
  }
  return null;
}
