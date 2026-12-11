<p align="center"><img src="docs/banner.svg" alt="brigadeiro: a kitchen-style workflow for coding agents" width="100%"></p>

**brigadeiro** gives your coding agents one route for every ticket. The agent gathers the context, writes a short plan you approve, makes the smallest change that meets it, proves every check with its real output, and closes with a card of what shipped. You say go at three gates; nothing in between needs you.

It comes in two parts: **`brig`**, a small command line (Python 3.9+, standard library only), and **the brigadeiro skill**, the instructions your agent follows. Both work with Claude Code, Codex and any agent that reads Agent Skills.

<p align="center"><img src="docs/route.svg" alt="The route: mise en place, recipe, your go, cook and taste, the pass, your go, serve, your go for the posts" width="100%"></p>

## Why use it

- **A plan before code.** The agent writes a recipe: why, acceptance criteria, scenarios mapped to tests, known constraints, the checks it will run, and what is out of scope. You approve it or cut it.
- **Proof, not claims.** `brig prove` runs each check and seals its command, exit code and output into `tasting.md`. `brig verify` fails if anyone edits it.
- **A second pair of eyes.** The pass is a review in a fresh session, ideally on another model, against the recipe and the evidence.
- **A record of what shipped.** Each ticket ends with a card and one line in `DELIVERIES.md`, so "what did we ship for X?" has an answer.
- **Plain files, any front end.** Everything is markdown and JSON in a git repo you own. Panels read one JSON contract; a terminal works too.

## Quick start

You need Python 3.9 or newer and git. Clone this repository, then from its folder:

```sh
make check                                   # runs the tests and builds dist/brig
ln -s "$PWD/dist/brig" ~/.local/bin/brig     # or any folder on your PATH
mkdir -p ~/.config/brigadeiro
cp config.example.json ~/.config/brigadeiro/config.json
```

1. In `~/.config/brigadeiro/config.json`, give each context the folders where its code lives (`roots`) and where its tickets go (`plans`). Delete the keys you don't need.
2. Create the plans repo: `git init ~/code/personal/plans && touch ~/code/personal/plans/DELIVERIES.md`.
3. Copy the skill to where your agent reads skills: `~/.claude/skills/` for Claude Code, `~/.codex/skills/` for Codex, `~/.agents/skills/` for the others. For example: `cp -R skills/brigadeiro ~/.claude/skills/`.
4. Open your agent in a repo under one of your roots and say **start T-1**, followed by the task.

[INSTALL.md](INSTALL.md) has every step with how to undo it.

## Day to day

| You say | What happens |
|---|---|
| "start T-1", or paste a ticket, thread or alert | The agent reads the context and writes the recipe, then stops for you |
| "go" | It records your approval and cooks; its replies open with where things stand, such as "cook 2/3: tests pass. Next: the migration" |
| In a fresh session: "review T-1 against its recipe and tasting.md" | A second agent reviews the change and the evidence |
| "commit and open the PR" | It commits, pushes and drafts the PR |
| "serve T-1", after the release | It writes the card, the `DELIVERIES.md` line and a hand-over draft; nothing is posted until you say so |
| "what did we ship for X?" | It answers from `DELIVERIES.md` and the cards |

Smaller jobs take a lighter lane: an **investigation** keeps a recipe and a card of findings, with no PR; an **errand** keeps no files.

## The commands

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

## The rules

`brig` enforces nothing by itself. The rules live in your agents' instruction files (such as `CLAUDE.md` and `AGENTS.md`), and the skill repeats the ones a ticket touches:

- An agent never writes `tasting.md` or a ticket's `state.json` by hand. `brig verify` fails on an edited, moved or cut block.
- An agent runs `brig approve` only when the person says so in chat.
- Commits, pushes, merges and production access wait for the person's go.

The `guardrails` health check reads the `# Guardrails` section of each file it lists and warns when they differ, so every agent follows the same rules. The seals catch mistakes and casual edits, not a determined forger; the fresh-session review in the pass reads the evidence.

## Calling it from a front end

- **Kitchen panel:** run `brig kitchen --compact` and read one JSON object (`schemas/kitchen.schema.json`). A part that failed is `null`, with its reason in `errors`; the others are still there.
- **Watches:** start `brig watch --id <fresh random id> -- <command>` in a terminal, then read the terminal until a line matches `^\[\[brig:watch id=<that id> exit=(-?\d+)\]\]$`. Output that only looks like the end line can't match, because the id is yours.
- **Ticket state:** read `<plans>/<ticket>/state.json` (`schemas/state.schema.json`). Write it only through `brig state` and `brig approve`.
- **A plain terminal:** the same commands.

The contract version is `1`: in `brig --version`, in the kitchen output and in every `state.json`. A change that breaks a reader bumps it.

## Settings

Everything personal lives outside the repo, in `~/.config/brigadeiro/config.json` (or the file `$BRIG_CONFIG` names). `config.example.json` lists every key. The main ones:

- `contexts`: each context (for example `work` and `personal`) has the folders it covers (`roots`), its plans repo (`plans`), and its notes folders (`memory`, `tasks`, `search`).
- `notes`: the root folder of your notes, for `brig search`.
- The Kitchen's health checks, all optional: `memory_file`, `guardrails`, `identity` and `watch_repos`. A check with nothing configured says "not set up" rather than failing.
- `kitchen_extras`: a Python file of your own extra checks and stats, used when it exists (default `~/.config/brigadeiro/kitchen_extras.py`). Its `extra_checks(cfg, now)` returns checks shown first in health, its `extra_stats(cfg)` a dict merged into stats, and an error in it shows in `errors` without stopping the rest.

## Working on it

```sh
make test      # the tests on every Python in $(PYTHONS); standard library only, 3.9 and up
make privacy   # fails if the repo holds a word from your private list; skipped when you have none
make build     # dist/brig: one file to put on the PATH
make check     # all three
```

The tests use made-up data only. Your private word list lives outside the repo, at `~/.config/brigadeiro/private-words.txt`, one word per line (`re:` for a pattern).

## License

MIT. See [LICENSE](LICENSE).
