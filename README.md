# herdr-canvas

**One window for you and your coding agents. They show, you point, they carry on.**

![Animation of one window with four kinds of work. A person picks one of three sign-up pages. They mark a spike in a plot and ask what happened at three. They mark a stiff sentence in an invitation and the agent rewrites it. They turn a 3D model and pull it apart.](docs/images/story.webp)

Coding agents work in a terminal, and a terminal is made for text. A layout, a
plot, a draft or a 3D model is easier to look at than to read about, and easier
to point at than to describe. herdr-canvas gives your agents a window for all of
that, and gives you a way to answer right on the thing itself.

It is not made for one kind of work. If it fits on a web page, an agent can show
it, and you can click it, mark it and comment on it.

It works with **Claude Code** and **opencode**, runs on your own computer, and
sits nicely beside the [Herdr](https://github.com/herdrdev/herdr) desktop app.

> Unofficial; not affiliated with or endorsed by the Herdr project.
> A prototype: expect rough edges.

[What to use it for](#what-to-use-it-for) · [What you can do](#what-you-can-do) · [Try it](#try-it) · [How it works](#how-it-works) · [Keys](#keys) · [More](#more)

## What to use it for

| You are working on | Say to your agent |
|---|---|
| a website or an app | "Show me three layouts and let me pick." |
| data | "Plot last night's response times. I will mark what looks odd." |
| a text | "Put the draft on the canvas, I want to comment on it." |
| a part or a machine | "Show this STEP file in 3D and cut it open." |
| something that takes hours | "Run it, and keep the progress on the canvas." |
| a pile of decisions | "Put all your questions on one page. I will answer tonight." |

## What you can do

### Answer with a click

<img src="docs/images/ask.webp" width="640" alt="Three drafts of a sign-up page, called Calm, Split and Jungle, and a question card below: which one do I build? Jungle is picked, with the note: but make the button green.">

The agent asks with a card: pick one, pick several, type a number, say yes or
no. Its own recommendation is marked, and you can always add a note. Cards wait
for you, so an agent can ask at noon and you can answer after lunch.

### Point at the thing you mean

![A party invitation with two comments. One marks a stiff sentence: say it like a human. The other marks the grill on the plan: it is right under a window. The agent has answered both.](docs/images/comment.webp)

Press `c` and mark a word, a point, a rectangle or a free-hand loop, on text,
plots, pictures and PDF files. The agent gets your comment together with the
spot you marked, and replies right there.

### Take a 3D model apart

![Animation: the 3D view turns a small rover, pulls it apart, cuts it open and shows the stress in one arm under load.](docs/images/tour-3d.webp)

Give the agent a STEP or STL file and it opens in a full-page 3D view:

- turn it, pull it apart, cut it open;
- measure it, and ask for the data of a part;
- play its motion;
- colour it with stress or deflection from a calculation;
- lay the parts out on a print bed;
- click a part and ask for a change.

### Watch it work

<img src="docs/images/live.webp" width="640" alt="A live card: test 312 of 480, no failed test, one value out of its limit, and a plot of the time each test took.">

Live cards update while a job runs and show how old their numbers are. Values
sit next to their limits, so you see at once what is fine and what is not.

### Build a page from ready-made cards

![A page with cards: steps to do by hand, a question with a number, an alert about a full disk, a decision you may change, a table, a formula and a claim with its source.](docs/images/cards.webp)

Agents do not need to write a web page from scratch. They put together:

| For | Elements |
|---|---|
| asking you | questions, choices, buttons, text fields, checklists to do by hand |
| telling you | reports, alerts, decisions you may change, claims you can doubt |
| showing you | plots, tables, formulas, pictures, before and after, animations, documents, 3D |
| keeping you posted | live cards, progress bars, values against their limits |

### Keep an eye on the whole herd

![The canvas window with a sidebar of spaces: a plant shop that waits for an answer, a server, a garden party, and photo sorting on another machine called attic. Two agents of the server share the view: one shows a plot, the other runs tests.](docs/images/fleet.webp)

The sidebar and tabs follow Herdr's spaces, tabs and split panes, so each
agent's pages sit where the agent sits. You see who is working and who waits for
you. Agents on other machines that Herdr reaches over ssh are in the same list.

### Leave the mouse alone

<img src="docs/images/keys.webp" width="640" alt="Part of the keyboard overview: the keys of the comment mode and of the table of contents, and the first ones of the 3D view.">

Everything has a key, even drawing a rectangle on a plot. Press `?` to see them
all and to change the ones you do not like. Two sets are included: `herdr` and
`vim`.

## Try it

You need Linux, Chromium, [uv](https://docs.astral.sh/uv/) and Python 3.12 or
newer (uv can fetch it). Herdr is optional; without it you get the canvas
without the spaces and panes. Other systems and browsers are not tested.

**1. Install the command**

```sh
git clone https://github.com/tibor-barsi/herdr-canvas.git
cd herdr-canvas
uv tool install --managed-python --python 3.12 ./codebase
```

**2. Tell Claude Code about it**

```sh
claude plugin marketplace add ./plugin
claude plugin install agent-canvas@agent-canvas-local
```

Let Claude write its pages without asking each time, in `~/.claude/settings.json`:

```json
{ "permissions": { "allow": ["Edit(**/.agent-canvas/**)"] } }
```

Keep the cloned folder: the plugin is read from it. For opencode, follow
[docs/opencode.md](docs/opencode.md) instead of this step.

**3. Start a new session and ask for something**

> Show me three ways to lay out this page on the canvas and let me pick.

The window opens by itself when the agent shows its first page.

<details>
<summary>Only want to look, without installing anything?</summary>

```sh
cd codebase
uv sync
scripts/run-beside.sh
```

This starts a canvas on <http://127.0.0.1:27464> with its own settings and
state, beside any other one you run. `HERDR_CANVAS_PORT` and the other variables
at the top of the script change the defaults.

</details>

## How it works

1. The agent writes a page: an ordinary HTML file in your project's
   `.agent-canvas/` folder.
2. A small server on your computer (the hub) shows it in the window.
3. You click, comment or type.
4. The agent reads your answer as plain text, for example
   `answer q-signup: jungle`: at once if it is waiting, otherwise with your next
   message.

Good to know:

- **It stays local.** The hub listens only on your own computer, and pages
  cannot load anything from the internet. What the agent reads goes to its model,
  as always.
- **Pages belong to the project.** A new session finds the pages of the last one,
  with their comments, answers and earlier versions.
- **Two machines, one project.** If you sync the project folder, each canvas takes
  in the pages, comments and answers of the other.

## Keys

| Key | What it does |
|---|---|
| `?` | show all keys, and change them |
| `Alt+a` | go to the questions that wait for you |
| `c`, then `t` `p` `r` `l` | comment on text, a point, a rectangle, a loop |
| `Ctrl+Enter` | send |
| `j` `k` | next and previous comment |
| `Alt+h` `j` `k` `l` | move between panes |
| `Alt+1` … `Alt+9` | go to a tab |
| `Ctrl+Alt+1` … `Ctrl+Alt+9` | go to a space |
| `u` `s` `h` `p` | in 3D: pull apart, cut, measure, play the motion |

Your own set is a small file, `~/.config/agent-canvas/keys/<name>.toml`.

## More

- [CHANGELOG.md](CHANGELOG.md): what is new in each version
- [docs/install.md](docs/install.md): every setting, running it as a service,
  upgrading, several machines
- [docs/opencode.md](docs/opencode.md): use with opencode
- [plugin/README.md](plugin/README.md): the Claude Code plugin
- `agent-canvas guide`: what the agents themselves read

herdr-canvas grew out of agent-canvas, a local canvas for coding agents. The
command, the plugin and the folders still have that name.

`codebase/` holds the Python package and its tests (`cd codebase &&
scripts/gate.sh`), `plugin/` the Claude Code plugin, `docs/` the guides.

The plant shop, the party and the rover in the pictures are made up. The window
is real.

## Licence

MIT, see [LICENSE](LICENSE). Third-party material is listed in [NOTICE](NOTICE).
