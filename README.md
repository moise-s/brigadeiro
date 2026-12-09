# brigadeiro

The backend of a kitchen-style way of working with coding agents: plain files, one command line (`brig`) and one skill. Any front end uses the same pieces: a chat app like Orca, a terminal multiplexer like Herdr, a plain terminal, or a web page later.

A ticket moves through **order-in → recipe → cook → taste → pass → served**. The person holds three gates (the recipe, the PR, the posts); everything between them can run on its own.

## The commands

| Command | What it does |
|---|---|
| `brig prove [--file DIR] -- <command>` | Runs a check exactly as given, shows its output live, and appends sealed evidence to `tasting.md`. Exits with the check's code. `--sh -- '<line>'` runs one shell line. |
| `brig verify DIR` | Fails if `tasting.md` was edited, reordered or cut by hand. Each block's seal covers the one before it, and `state.json` keeps the last one. |
| `brig watch [--id ID] -- <command>` | Runs a command where someone can see it, then prints `[[brig:watch id=ID exit=N]]`. |
| `brig start T-1 [--lane ticket\|investigation\|errand]` | Opens `<plans>/T-1/` with `state.json` and `recipe.md`. Errands keep no files. |
| `brig state T-1 [--stage S] [--agent A] [--waiting WHY --on you\|ci\|review]` | Shows or changes a ticket's state. Cooking needs the recipe gate; serving a ticket needs the PR gate. |
| `brig approve T-1 recipe\|pr\|posts` | Records the person's approval. The guard makes an agent ask first. |
| `brig card T-1` / `brig check [--file card.md]` | Starts a card from the template / checks every served ticket's card and `DELIVERIES.md`. |
| `brig kitchen [health\|memory\|stats]` | The Kitchen's JSON. With no part: all three, plus `version`, `at` and an error per part. |
| `brig search WORDS [--scope NAME]` | Keyword search over the notes folders the config lists. |
| `brig where` | This folder's context and plans repo. |
| `brig privacy [DIR]` | Fails if a folder holds any word from the person's private list. |

## Calling it from a front end

- **Kitchen panel:** run `brig kitchen --compact` and read one JSON object (`schemas/kitchen.schema.json`). A part that failed is `null`, with its reason in `errors`; the others are still there.
- **Watches:** start `brig watch --id <fresh random id> -- <command>` in a terminal, then read the terminal until a line matches `^\[\[brig:watch id=<that id> exit=(-?\d+)\]\]$`. Output that only looks like the end line can't match, because the id is yours.
- **Ticket state:** read `<plans>/<ticket>/state.json` (`schemas/state.schema.json`). Write it only through `brig state` and `brig approve`.
- **A plain terminal:** the same commands.

The contract version is `1`: in `brig --version`, in the kitchen output and in every `state.json`. A change that breaks a reader bumps it.

## Settings

Everything personal lives outside the repo, in `~/.config/brigadeiro/config.json` (or the file `$BRIG_CONFIG` names). `config.example.json` lists every key. The main ones:

- `contexts`: each context (for example `work` and `personal`) has the folders it covers (`roots`), its plans repo (`plans`), and its notes folders (`memory`, `tasks`, `search`).
- `notes`: the root folder of the notes.
- The health checks: `memory_file`, `guard`, `backup`, `home_server`, `identity`, `watch_repos`.

A check with nothing configured says "not set up" rather than failing.

## The guard

`brig` works with a PreToolUse guard hook that agents can't talk their way past:

- It refuses hand edits to `tasting.md`, and to a ticket's `state.json`.
- It makes an agent ask before `brig approve`.
- It stops commits, pushes, merges and production access unless the person says yes.

The seals catch mistakes and casual edits, not a determined forger. The fresh-session review in the pass reads the evidence.

## Working on it

```sh
make test      # the tests on every Python in $(PYTHONS); standard library only, 3.9 and up
make privacy   # fails if the repo holds a private word (the list lives outside the repo)
make build     # dist/brig: one file to put on the PATH
make check     # all three
```

The tests use made-up data only.
