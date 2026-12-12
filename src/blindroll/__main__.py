"""Command-line release desk for editor integrations."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .application import ReleaseDesk
from .experiments import FIXTURES, benchmark, demo, fuzz
from .http_api import serve
from .run_ledger import Ledger, LedgerError


def parse(argv):
    command = argparse.ArgumentParser(prog="blindroll", description=__doc__)
    command.add_argument("--db", default="blindroll.sqlite3", help="SQLite release run")
    commands = command.add_subparsers(dest="command", required=True)
    for name in ("frame", "draws", "ballots", "publish", "route-preview"):
        commands.add_parser(name).add_argument("path", type=Path)
    for name in ("readout", "reviewer-feed", "cards", "calibration"):
        commands.add_parser(name)
    commands.add_parser("card").add_argument("card_id", nargs="?")
    route = commands.add_parser("route")
    route.add_argument("action")
    route.add_argument("event")
    history = commands.add_parser("history")
    history.add_argument("--after", type=int, default=0)
    history.add_argument("--limit", type=int, default=50)
    commands.add_parser("demo").add_argument("--fixtures", type=Path, default=FIXTURES)
    bench_cmd = commands.add_parser("bench")
    bench_cmd.add_argument("--size", type=int, default=2000)
    bench_cmd.add_argument("--repeats", type=int, default=9)
    fuzz_cmd = commands.add_parser("fuzz")
    fuzz_cmd.add_argument("--cases", type=int, default=30)
    fuzz_cmd.add_argument("--seed", type=int, default=34)
    listen = commands.add_parser("serve")
    listen.add_argument("--host", default="127.0.0.1")
    listen.add_argument("--port", type=int, default=8000)
    return command.parse_args(argv)


def invoke(desk, args):
    loaders = {
        "frame": desk.load_frame,
        "draws": desk.load_draws,
        "ballots": desk.load_ballots,
        "publish": desk.publish,
        "route-preview": desk.route_preview,
    }
    action = args.command
    if action in loaders:
        with args.path.open(encoding="utf-8") as source:
            return loaders[action](json.load(source))
    if action == "readout":
        return desk.readout()
    if action == "calibration":
        return desk.calibration()
    if action == "reviewer-feed":
        return desk.reviewer_feed()
    if action == "cards":
        return desk.cards()
    if action == "card":
        return desk.card(args.card_id) if args.card_id else desk.active_card()
    if action == "route":
        return desk.route({"action": args.action, "event": args.event})
    if action == "history":
        return desk.history(args.after, args.limit)
    return demo(desk, args.fixtures)


def main(argv=None):
    args = parse(argv)
    try:
        if args.command == "serve":
            serve(args.db, args.host, args.port)
            return 0
        if args.command == "bench":
            result = benchmark(args.size, args.repeats)
        elif args.command == "fuzz":
            result = fuzz(args.seed, args.cases)
        else:
            with Ledger(args.db) as ledger:
                result = invoke(ReleaseDesk(ledger), args)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (ValueError, OSError, LedgerError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
