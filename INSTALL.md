# Installing brigadeiro

Each step is separate and can be undone. None of them happens until the person says so.

You need Python 3.9 or newer and git.

## 1. Settings

1. Copy `config.example.json` to `~/.config/brigadeiro/config.json` and fill in the real folders.
2. Optional: write a private word list at `~/.config/brigadeiro/private-words.txt`, one word per line (`re:` for a pattern). `brig privacy` checks folders against it, and `make check` skips that scan while it doesn't exist.
3. Check it: `bin/brig where` from a repo folder names its context; `bin/brig kitchen --compact` prints no errors.

Undo: delete `~/.config/brigadeiro/`.

## 2. `brig` on the PATH

1. Run `make check`. It tests, checks privacy and builds `dist/brig`.
2. Link or copy `dist/brig` into a folder on the PATH, for example `~/.local/bin/brig`. A dotfiles manager can own that line.

Undo: remove the file or the link.

## 3. The skill

Copy `skills/brigadeiro/` into each agent's skills folder:

| Agent | Folder |
|---|---|
| Claude Code | `~/.claude/skills/brigadeiro/` |
| Codex | `~/.codex/skills/brigadeiro/` |
| Agent Skills (Orca and others) | `~/.agents/skills/brigadeiro/` |

Undo: delete those folders.

## 4. Plans repos

Create one git repo per context, at the path its `plans` key names, with an empty `DELIVERIES.md`. `brig start` makes ticket folders inside it.

Undo: the repos are plain folders.

## 5. Front ends

- **Kitchen panel:** run `brig kitchen --compact` and read one JSON object (`schemas/kitchen.schema.json`). Your own extra checks go in the file `kitchen_extras` names.
- **Watches:** wrap a command as `brig watch --id <id> -- <command>` and wait for its end line.

## Checks after installing

- `brig --version` prints the version and `contract 1`.
- `brig prove -- true` in a scratch folder writes a `tasting.md` that `brig verify .` accepts.
- Edit that `tasting.md` by hand and `brig verify .` fails.
