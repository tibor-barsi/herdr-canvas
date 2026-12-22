// How a scene file names parts (SCN-01): a name stands for the part or the group of that
// name and, where neither fits a numbered part, for its kind: "bolt" for bolt-1, bolt-2.

/** The name of a part without its trailing number. */
export const kindOf = (name) => name.replace(/[\s_\-.#(]*\d+\)?$/, "");

/** True when one of ``names`` stands for ``part``. */
export function isNamed(names, part) {
  return (names || []).some((name) => name === part.name || name === part.group || name === kindOf(part.name));
}
