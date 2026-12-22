### The full 3D view

`"full": true` lets the scene fill the page, with tools over the model. Start with
`agent-canvas new NAME --template scene`, put the model files beside the page and
describe them in `scene.json`. Give the page nothing else: the view covers it. A scene
without `full` is a box among the other elements of a page, `height` px tall, with the
parts list, view buttons, section and Mark; its button (or the key `Z`) enlarges it to the
same full view and back. Keys in the tag win over the file, so one file serves both:
`{"src": "scene.json", "full": false, "height": 380}`.

Leave a key out and its tool does not show. A wrong key, a name that fits no part or a
missing file is reported in `errors`, so run `look` and read them.

```json
{"full": true, "units": "mm", "up": "z",
 "parts": [
   {"src": "asm.step", "split": true, "group": "Other",
    "groups": {"Frame": ["profile", "rail-1", "rail-2"]}, "explode": {"cover": [0, 0, 60]}},
   {"src": "plate.stl", "density": 2.7, "material": "aluminium", "explode": [0, 0, 40]}],
 "views": [
   {"name": "Whole model"},
   {"name": "Ball seats", "from": [1, -1, 1], "target": [50, 30, 98], "distance": 180,
    "hide": ["cover"], "see_through": ["Frame"], "section": {"axis": "x", "value": 0}},
   {"name": "Stress", "result": "Stress", "exaggerate": true}],
 "labels": [{"text": "ball 12 mm", "at": [56, 30, 108], "part": "ball-1"}],
 "joints": [
   {"name": "travel", "type": "slide", "parts": ["cart", "plate"], "axis": [0, 1, 0],
    "min": -200, "max": 200, "value": 0},
   {"name": "wheel", "type": "rotate", "parts": ["wheel"], "axis": [1, 0, 0],
    "origin": [0, 0, 12], "with": {"joint": "travel", "ratio": 4.77}}],
 "results": [{"name": "Stress", "src": "stress.json", "part": "plate", "limit": 200}],
 "bed": {"size": [250, 210], "height": 220, "name": "Printer A", "file": "plate.3mf"}}
```

**Names.** Wherever a part is named, the name of a part, of a group, or of a kind works:
`bolt` stands for `bolt-1`, `bolt-2`, ... A split STEP file takes the names from the file.
`groups` sorts its parts into groups; the rest goes to `group`. Coordinates are those of
the files, in `units`.

**`views`**: tabs, each a prepared view; the first is applied when the page opens. `from`
(direction to the camera, default the corner view), `target` and `distance` (default:
fitted to what is shown), `hide`, `see_through`, `section` (`axis`, `value`, `flip?`),
`explode` (0 to 1), `joints` (`{"travel": 38}`), `result` (a name or `"none"`),
`exaggerate`, `labels`, `perspective` (true or false). What a view does not name goes back
to how the scene file has it; labels, perspective and result stay as they are.

**`labels`**: `text`, `at` (a point on the surface), `part?` (then it follows and hides with
the part). Few and short.

**Explode** needs no config: parts move away from the middle. `explode` on a part (or, for a
split file, by part name) sets its own direction and distance.

**`joints`**: `type` `slide` or `rotate` (degrees, about `axis` through `origin`), `parts`,
`min`, `max`, `value?`, `unit?`; all given for the unmoved model. A part in several joints
is carried by the earlier ones. `with` ties a joint to another by a ratio, without a slider.

**`density`** (g/cm³) and `material` on a part add its mass to Part data. A mass needs a
closed body and `units`.

**`results`**: `name`, `src`, `part?` (the part that the coloured surface replaces),
`field?`, `min?`, `max?` (ends of the scale), `limit?` (shown beside the largest value; the
view gives no verdict). The file holds the surface mesh and one value per vertex:
`{"units": "MPa", "vertices": [[x, y, z], ...], "triangles": [[0, 1, 2], ...], "values":
[...], "displacement": [[dx, dy, dz], ...], "note": "load case"}`; `null` is no value. More
values on one mesh: `"fields": {"Stress": {"units": "MPa", "values": [...]}, ...}` in place
of `units` and `values`. Write only the outer surface, up to about 100 000 triangles.

**`bed`**: `size` in mm (needs `units` `mm`), `height?`, `name?`, `origin?` (`corner` or
`centre`), `file?` (a `.3mf` in the page folder, offered as a download). Parts beyond the bed
are outlined and named. Place the parts as they are printed, standing on zero.

**`versions`** in place of `parts`: two or more, oldest first, each with a `name` and `parts`
(or `src`, a scene or model file): `"versions": [{"name": "v1", "parts": [...]}, {"name":
"v2", "parts": [...]}]`. The last one shows; the owner steps through them and compares each
with the one before (new, changed and removed parts in colour). Parts are matched by group
and name, equal shapes also under another name: give both versions the same groups. When you
change a model that is on the canvas, keep the old file and add a version.

**Changes the owner asks for**: they circle a spot and write a comment. The comment names the
view, the part and the place in file coordinates: `3D view "model": plate at x 20.0, y 10.4,
z 13.6 mm; also post`.

The owner also has edges, grid, axes and perspective switches, see-through buttons per part
and group, a movable section, Mark, Measure and Part data.
Produces, besides `scene-mark`: `select` `{part}` and `input` for a finished measurement
`{kind: distance|faces|diameter, value, units, parts, points, angle?}`.
