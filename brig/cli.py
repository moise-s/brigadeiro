"""brig's command line. `brig help` lists the commands; every command takes --help."""
import argparse
import json
import os
import sys

from . import CONTRACT, BrigError, __version__
from . import card, config, kitchen, privacy, prove, state, watch

COMMANDS = """\
commands:
  prove     run a check and seal its evidence in tasting.md      brig prove [--file DIR] -- pytest -q
  verify    check that tasting.md wasn't edited by hand           brig verify DIR
  watch     run a command and end with a line a panel can wait for brig watch --id ID -- make test
  start     open a ticket folder with state.json and a recipe     brig start T-1 --lane ticket
  state     show or change a ticket's stage, agents, waiting      brig state T-1 --stage taste
  approve   record the person's approval of a gate               brig approve T-1 recipe
  card      start a ticket's card from the template              brig card T-1
  check     check the cards of served tickets, or one card        brig check [--file card.md]
  kitchen   the Kitchen's JSON: health, memory, stats            brig kitchen [health|memory|stats]
  search    search the notes                                     brig search WORDS [--scope work]
  where     the context and plans repo for this folder           brig where
  privacy   fail if a folder holds a private word                brig privacy [DIR]
"""


def split_command(argv):
    """(options, command): what comes before --, and what comes after it."""
    if "--" in argv:
        i = argv.index("--")
        return argv[:i], argv[i + 1:]
    return argv, []


def emit(obj, pretty=True):
    json.dump(obj, sys.stdout, ensure_ascii=False, indent=2 if pretty else None)
    sys.stdout.write("\n")


def parser():
    p = argparse.ArgumentParser(prog="brig", description="The Brigadeiro backend.", epilog=COMMANDS,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"brig {__version__} (contract {CONTRACT})")
    p.add_argument("--config", help="the config file (default ~/.config/brigadeiro/config.json or $BRIG_CONFIG)")
    sub = p.add_subparsers(dest="cmd", metavar="command")

    s = sub.add_parser("prove", help="run a check and seal its evidence")
    s.add_argument("--file", help="a ticket folder, or a path ending in tasting.md (default ./tasting.md)")
    s.add_argument("--sh", action="store_true", help="the command is one shell line, run with sh -c")
    s.add_argument("--quiet", action="store_true", help="don't show the output while it runs")
    s = sub.add_parser("verify", help="check a tasting.md")
    s.add_argument("target", nargs="?", default=".", help="a ticket folder or a tasting.md")
    s = sub.add_parser("watch", help="run a command and end with [[brig:watch id=ID exit=N]]")
    s.add_argument("--id", help="the id for the end line (default: a random one, printed at the start)")
    s.add_argument("--sh", action="store_true", help="the command is one shell line, run with sh -c")

    for name, text in (("start", "open a ticket folder"), ("state", "show or change a ticket's state"),
                       ("approve", "record the person's approval of a gate"), ("card", "start a ticket's card")):
        s = sub.add_parser(name, help=text)
        s.add_argument("ticket")
        s.add_argument("--plans", help="the plans repo (default: the one for this folder's context)")
        if name == "start":
            s.add_argument("--lane", default="ticket", choices=state.LANES)
            s.add_argument("--title", default="")
        elif name == "state":
            s.add_argument("--stage", choices=state.STAGES)
            s.add_argument("--agent", help="add an agent working on it (a name or an address)")
            s.add_argument("--waiting", metavar="WHY", help="mark it waiting, and why")
            s.add_argument("--on", default="you", choices=state.WAITING_ON, help="who or what it waits on")
            s.add_argument("--done-waiting", action="store_true", help="clear the waiting mark")
        elif name == "approve":
            s.add_argument("gate", choices=state.GATES)

    s = sub.add_parser("check", help="check cards and DELIVERIES.md")
    s.add_argument("--plans", help="the plans repo (default: the one for this folder's context)")
    s.add_argument("--file", help="check one card file instead")
    s = sub.add_parser("kitchen", help="the Kitchen's JSON")
    s.add_argument("part", nargs="?", choices=("all", "health", "memory", "stats"), default="all")
    s.add_argument("--compact", action="store_true", help="one line of JSON")
    s.add_argument("--frame", metavar="ID", help="print base64 lines between [[brig:kitchen id=ID ...]] markers, "
                                                 "for readers that see only a terminal's text")
    s.add_argument("--every", type=float, metavar="SECONDS", help="with --frame: a new frame every SECONDS, "
                                                                  "or at once when Enter is pressed")
    s.add_argument("--count", type=int, help=argparse.SUPPRESS)
    s = sub.add_parser("search", help="search the notes")
    s.add_argument("words", nargs="+")
    s.add_argument("--scope", default="all", help="all, or one context's name (work, personal, ...)")
    s.add_argument("--limit", type=int, default=6)
    s = sub.add_parser("where", help="this folder's context and plans repo")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("privacy", help="fail if a folder holds a private word")
    s.add_argument("root", nargs="?", default=".")
    s.add_argument("--words", help="the word list (default ~/.config/brigadeiro/private-words.txt)")
    sub.add_parser("help", help="show this list")
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        return dispatch(argv)
    except BrigError as e:
        print(f"brig: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 1


def dispatch(argv):
    opts, command = split_command(argv)
    p = parser()
    args = p.parse_args(opts)
    if args.cmd in (None, "help"):
        p.print_help()
        return 0
    if command and args.cmd not in ("prove", "watch"):
        p.error(f"{args.cmd} takes no command after --")
    cfg = config.load(args.config)
    cwd = os.getcwd()

    if args.cmd == "prove":
        return prove.prove(command, sh=args.sh, target=args.file, echo=not args.quiet)
    if args.cmd == "verify":
        problems, n = prove.verify(args.target)
        for line in problems:
            print(line)
        print(f"{n} checks, {'no problems' if not problems else f'{len(problems)} problem(s)'}")
        return 1 if problems else 0
    if args.cmd == "watch":
        return watch.watch(command, sh=args.sh, wid=args.id)
    if args.cmd in ("start", "state", "approve", "card"):
        plans = config.plans_for(cfg, cwd, args.plans)
        if args.cmd == "start":
            path = state.start(plans, args.ticket, args.lane, args.title)
            print("an errand keeps no files" if path is None else path)
            return 0
        if args.cmd == "approve":
            s = state.approve(plans, args.ticket, args.gate)
            print(f"{args.ticket}: {args.gate} approved at {s['gates'][args.gate]}")
            return 0
        if args.cmd == "card":
            print(card.new_card(plans, args.ticket))
            return 0
        path, s = state.load(plans, args.ticket)
        changed = False
        if args.stage:
            state.set_stage(s, args.stage)
            changed = True
        if args.agent:
            state.add_agent(s, args.agent)
            changed = True
        if args.waiting or args.done_waiting:
            state.set_waiting(s, None if args.done_waiting else args.waiting, args.on)
            changed = True
        emit(state.write(path, s) if changed else s)
        return 0
    if args.cmd == "check":
        if args.file:
            with open(args.file, encoding="utf-8") as fh:
                problems = card.check_card(fh.read())
            for line in problems:
                print(f"{args.file}: {line}")
            return 1 if problems else 0
        report = card.check_store(config.plans_for(cfg, cwd, args.plans))
        for ticket, problems in report.items():
            for line in problems:
                print(f"{ticket}: {line}")
        print(f"{len(report)} ticket(s) with problems")
        return 1 if report else 0
    if args.cmd == "kitchen":
        if args.frame:
            if not watch.ID.match(args.frame):
                raise BrigError("the frame id takes letters, digits, - and _ only")
            return kitchen.serve_frames(cfg, args.part, args.frame, args.every, args.count)
        if args.every:
            raise BrigError("--every goes with --frame")
        if args.part == "all":
            out = kitchen.kitchen(cfg)
        elif args.part == "memory":
            out = kitchen.memory(cfg)
        elif args.part == "health":
            out = kitchen.health(cfg)
        else:
            out = kitchen.stats(cfg)
        emit(out, pretty=not args.compact)
        return 0
    if args.cmd == "search":
        if args.scope != "all" and args.scope not in config.contexts(cfg):
            raise BrigError(f"no context named {args.scope!r} in the config")
        emit(kitchen.search(cfg, " ".join(args.words), args.scope, args.limit))
        return 0
    if args.cmd == "where":
        name = config.context_of(cfg, cwd)
        plans = config.contexts(cfg).get(name, {}).get("plans") if name else None
        if args.json:
            emit({"folder": cwd, "context": name, "plans": config.expand(plans) if plans else None})
        else:
            print(f"{cwd}: {name or 'no context'}" + (f", plans repo {config.expand(plans)}" if plans else ""))
        return 0 if name else 1
    if args.cmd == "privacy":
        hits = privacy.scan(os.path.abspath(args.root), privacy.load_words(args.words))
        for rel, line, word in hits:
            print(f"{rel}:{line}: private word {word!r}")
        print(f"{len(hits)} private word(s) found")
        return 1 if hits else 0
    p.error(f"unknown command {args.cmd}")
    return 2
