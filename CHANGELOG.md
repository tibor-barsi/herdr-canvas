# Changes

What is new in each version of herdr-canvas, newest first. A version is `0.N.P`:
N goes up for new features, P for fixes only. Changes that are merged but not yet
in a version stand under "Unreleased".

## Unreleased

## 0.5.0 - 2026-12-23

New:

- **3D view over the full page.** A model fills the page or sits in a small box you
  enlarge with `Z`. Prepared views as tabs, part edges, labels, see-through parts,
  exploded view, measuring, size and mass of a part, comparing versions of a model,
  motion, calculated results in colour and a print bed. Circle a spot and write what
  should change there (#22).
- **One set of pages per project.** Every session of a project can read and change
  every page; publishing over somebody else's change is refused with a note who made
  it. `Alt+P` pins a page to all cards of the project (#5).
- **Close pages and cards, never lose them.** `Ctrl+W` closes the page, `Ctrl+Shift+W`
  the card, `Ctrl+Shift+T` opens the last one again (#12).
- **Agents on other machines.** The machines Herdr reaches over ssh stand in the
  sidebar with their agents' canvases; comments and answers go back to them.
- **Pages travel with a synced project folder.** A canvas takes in the pages, comments
  and answers your other machines made (#11).
- Agents wait for your answers with one command that has no time limit, and get
  shorter instructions (#16).
- A README with pictures and two short animations (#23).

Fixed:

- A cut through a 3D model shows full, hatched parts instead of empty shells (#19, #22).
- A page that is rewritten and shown again at once appears in the open window (#15).
- The Herdr overview keeps updating after an error (#13).
- An agent on another machine is found when it starts late or changes its session, and
  is listed once (#17).
- An agent is no longer told that nobody saw its page when you had opened it
  yourself (#18).
- A page opened outside the canvas window says that answers there are not sent (#20).
- A project's own page folder is no longer listed as a session (#21).
- The first command of a new session no longer fails with "Unknown session" (#8).

Before you upgrade: the first start copies the pages of the old session folders into
one folder per project. The old folders stay as they are: if you go back to 0.4.0, it
shows the pages as they were before the upgrade, and nothing you added since is lost
when you upgrade again.

## 0.4.0 - 2026-11-23

First public version.
