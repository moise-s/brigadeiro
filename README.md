<p align="center"><img src="docs/banner.svg" alt="brigadeiro: a kitchen-style workflow for coding agents" width="100%"></p>

> **In one breath:** your coding agent plans first, proves every check, and asks before anything leaves your machine. You say go at three gates. That's it.

<p align="center"><img src="docs/route.svg" alt="The route: mise en place, recipe, your go, cook and taste, the pass, your go, serve, your go for the posts" width="100%"></p>

## ⚡ The route in 30 seconds

| | Station | The agent | You |
|---|---|---|---|
| 🧺 | **1. Mise en place** | reads the ticket, threads, notes and code history | |
| 📝 | **2. Recipe** | writes a short plan | ✅ say **go**, or cut it |
| 🍳 | **3. Cook and taste** | makes the smallest change and seals every check | |
| 🔎 | **4. The pass** | verifies the evidence; a fresh session reviews it | ✅ say **commit and open the PR** |
| 🍫 | **5. Serve** | writes the card and one line in `DELIVERIES.md` | ✅ say **post it** |

## ✨ Why you'll like it

- 🧭 **One route** for every ticket, so nothing is improvised.
- 🧾 **Proof, not claims:** real command output, sealed, so hand edits get caught.
- 👀 **A second pair of eyes:** a fresh-session review before any PR.
- 📚 **A memory of what shipped:** one card and one log line per ticket.
- 🗂 **Plain files:** markdown and JSON in a repo you own. Any agent, any panel.

## 🚀 Quick start, in 5 minutes

> [!NOTE]
> You need Python 3.9+ and git. Nothing else.

```sh
make check                                   # tests, then builds dist/brig
ln -s "$PWD/dist/brig" ~/.local/bin/brig     # or any folder on your PATH
mkdir -p ~/.config/brigadeiro && cp config.example.json ~/.config/brigadeiro/config.json
git init ~/code/personal/plans && touch ~/code/personal/plans/DELIVERIES.md
```

1. **Clone** this repository and run the lines above from its folder.
2. **Point it at your code:** in the config, set each context's `roots` (where code lives) and `plans` (where tickets go).
3. **Give your agent the skill:** copy `skills/brigadeiro` into its skills folder.

   | Agent | Skills folder |
   |---|---|
   | Claude Code | `~/.claude/skills/` |
   | Codex | `~/.codex/skills/` |
   | Others (Agent Skills) | `~/.agents/skills/` |

4. **Say `start T-1`** to your agent, followed by the task. 🎉

Every step, with how to undo it: [INSTALL.md](INSTALL.md).

## 💬 What you say, what you get

| You say | You get |
|---|---|
| `start T-1`, or paste a ticket, thread or alert | the context and a recipe, then it stops for you |
| `go` | cooking, with replies like **"cook 2/3: tests pass. Next: the migration"** |
| `review T-1 against its recipe and tasting.md` *(in a fresh session)* | a second review of the change and the evidence |
| `commit and open the PR` | the commit, the push and a PR draft |
| `serve T-1` *(after release)* | the card, the log line and a hand-over draft; nothing is posted until you say so |
| `what did we ship for X?` | the answer, from `DELIVERIES.md` and the cards |

> [!TIP]
> Small job? An **investigation** keeps only a recipe and a card of findings. An **errand** keeps no files.

## 🤝 Works well with

brigadeiro runs on its own. When these skills are installed, the skill uses each at one step, and only there:

| Skill | Step | What it adds |
|---|---|---|
| [visual-explainer](https://github.com/nicobailon/visual-explainer) | Recipe, the pass | A visual plan page for big recipes, and a visual diff review for big diffs |
| [ponytail-review](https://github.com/DietrichGebert/ponytail) | The pass | A second-opinion review that lists must, should and nice-to-have findings |
| [archify](https://github.com/tt-a1i/archify) | Serve | An architecture or flow diagram in the repo's docs, updated when a change alters a flow |

Each is its own project under its own license. A good habit: install a copy you've read, fixed at one commit, with a narrow description so it runs only when the flow asks for it. The four reply rules borrow from [i-have-adhd](https://github.com/ayghri/i-have-adhd).

## 📖 Reference

<details>
<summary><b>All the brig commands</b></summary>

| Command | What it does |
|---|---|
| `brig where` | This folder's context and plans repo. |
| `brig start T-1 [--lane ticket\|investigation\|errand]` | Opens `<plans>/T-1/` with `state.json` and `recipe.md`. Errands keep no files. |
| `brig state T-1 [--stage S] [--agent A] [--waiting WHY --on you\|ci\|review]` | Shows or changes a ticket's state. Cooking needs the recipe gate; serving a ticket needs the PR gate. |
| `brig approve T-1 recipe\|pr\|posts` | Records the person's approval. An agent runs it only when the person says so in chat. |
| `brig prove [--file DIR] -- <command>` | Runs a check exactly as given, shows its output live, and appends sealed evidence to `tasting.md`. Exits with the check's code. `--sh -- '<line>'` runs one shell line. |
| `brig verify DIR` | Fails if `tasting.md` was edited, reordered or cut by hand. Each block's seal covers the one before it, and `state.json` keeps the last one. |
| `brig watch [--id ID] -- <command>` | Runs a command where someone can see it, then prints `[[brig:watch id=ID exit=N]]`. |
| `brig card T-1` / `brig check [--file card.md]` | Starts a card from the template / checks every served ticket's card and `DELIVERIES.md`. |
| `brig search WORDS [--scope NAME]` | Keyword search over the notes folders the config lists. |
| `brig kitchen [health\|memory\|stats]` | The Kitchen's JSON. With no part: all three, plus `version`, `at` and an error per part. |
| `brig privacy [DIR]` | Fails if a folder holds any word from your private list. |

A ticket's stages are **order-in → recipe → cook → taste → pass → served**, kept in its `state.json`.

</details>

<details>
<summary><b>The rules</b></summary>

`brig` enforces nothing by itself. The rules live in your agents' instruction files (such as `CLAUDE.md` and `AGENTS.md`), and the skill repeats the ones a ticket touches:

- An agent never writes `tasting.md` or a ticket's `state.json` by hand. `brig verify` fails on an edited, moved or cut block.
- An agent runs `brig approve` only when the person says so in chat.
- Commits, pushes, merges and production access wait for the person's go.

The `guardrails` health check reads the `# Guardrails` section of each file it lists and warns when they differ, so every agent follows the same rules. The seals catch mistakes and casual edits, not a determined forger; the fresh-session review in the pass reads the evidence.

</details>

<details>
<summary><b>Front ends and the JSON contract</b></summary>

- **Kitchen panel:** run `brig kitchen --compact` and read one JSON object (`schemas/kitchen.schema.json`). A part that failed is `null`, with its reason in `errors`; the others are still there.
- **Watches:** start `brig watch --id <fresh random id> -- <command>` in a terminal, then read the terminal until a line matches `^\[\[brig:watch id=<that id> exit=(-?\d+)\]\]$`. Output that only looks like the end line can't match, because the id is yours.
- **Ticket state:** read `<plans>/<ticket>/state.json` (`schemas/state.schema.json`). Write it only through `brig state` and `brig approve`.
- **A plain terminal:** the same commands.

The contract version is `1`: in `brig --version`, in the kitchen output and in every `state.json`. A change that breaks a reader bumps it.

</details>

<details>
<summary><b>Settings</b></summary>

Everything personal lives outside the repo, in `~/.config/brigadeiro/config.json` (or the file `$BRIG_CONFIG` names). `config.example.json` lists every key. The main ones:

- `contexts`: each context (for example `work` and `personal`) has the folders it covers (`roots`), its plans repo (`plans`), and its notes folders (`memory`, `tasks`, `search`).
- `notes`: the root folder of your notes, for `brig search`.
- The Kitchen's health checks, all optional: `memory_file`, `guardrails`, `identity` and `watch_repos`. A check with nothing configured says "not set up" rather than failing.
- `kitchen_extras`: a Python file of your own extra checks and stats, used when it exists (default `~/.config/brigadeiro/kitchen_extras.py`). Its `extra_checks(cfg, now)` returns checks shown first in health, its `extra_stats(cfg)` a dict merged into stats, and an error in it shows in `errors` without stopping the rest.

</details>

<details>
<summary><b>Working on it</b></summary>

```sh
make test      # the tests on every Python in $(PYTHONS); standard library only, 3.9 and up
make privacy   # fails if the repo holds a word from your private list; skipped when you have none
make build     # dist/brig: one file to put on the PATH
make check     # all three
```

The tests use made-up data only. Your private word list lives outside the repo, at `~/.config/brigadeiro/private-words.txt`, one word per line (`re:` for a pattern).

</details>

## License

MIT. See [LICENSE](LICENSE).
