// The lines of an overlay of canvas-scene (labels, dimensions) drawn into its snapshot, as
// they look on screen. Boxes with text need no drawing: see ``controlBoxes`` in scene.js.

function pathOf(node) {
  const v = (name) => Number(node.getAttribute(name));
  const path = new Path2D(node.tagName === "path" ? node.getAttribute("d") : "");
  if (node.tagName === "line") {
    path.moveTo(v("x1"), v("y1"));
    path.lineTo(v("x2"), v("y2"));
  } else if (node.tagName === "circle") path.arc(v("cx"), v("cy"), v("r"), 0, 2 * Math.PI);
  else if (node.tagName === "rect") path.rect(v("x"), v("y"), v("width"), v("height"));
  else if (node.tagName === "polygon") path.addPath(new Path2D(`M${node.getAttribute("points")}Z`));
  return path;
}

export function paintShapes(context, svg) {
  if (!svg.checkVisibility()) return;
  for (const node of svg.children) {
    const style = getComputedStyle(node);
    if (style.display === "none") continue;
    const path = pathOf(node);
    context.save();
    context.globalAlpha = Number(style.opacity);
    if (style.fill !== "none") {
      context.fillStyle = style.fill;
      context.fill(path);
    }
    if (style.stroke !== "none") {
      context.strokeStyle = style.stroke;
      context.lineWidth = parseFloat(style.strokeWidth);
      context.setLineDash((style.strokeDasharray.match(/[\d.]+/g) || []).map(Number));
      context.stroke(path);
    }
    context.restore();
  }
}
