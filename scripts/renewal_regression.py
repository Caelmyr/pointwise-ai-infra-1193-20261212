#!/usr/bin/env python3
"""Reproducible regression for the calibration composition and scoped rollout.

Drives the real ``python3 -m blindroll`` CLI in independent OS processes against
one SQLite archive, so the final route checks also prove cold-restart behavior.
Uses the Python 3.11 standard library only and runs fully offline.

    python3 scripts/renewal_regression.py [--db PATH] [--fixtures DIR]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES = ROOT / "fixtures"


def run_cli(db: Path, *args: str) -> dict:
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1"}
    # -P keeps PYTHONPATH but excludes the script/current directory from sys.path,
    # so a planted json.py next to the archive cannot shadow the standard library.
    completed = subprocess.run(
        [sys.executable, "-P", "-m", "blindroll", "--db", str(db), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return json.loads(completed.stdout)


def check(label: str, actual, expected) -> None:
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")
    print(f"  ok  {label}: {json.dumps(actual, ensure_ascii=False)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=None, help="archive path (temp file by default)")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    arguments = parser.parse_args()

    if arguments.db is None:
        arguments.db = Path(tempfile.mkdtemp(prefix="blindroll-renewal-")) / "renewal.sqlite3"
    arguments.db.parent.mkdir(parents=True, exist_ok=True)
    if arguments.db.exists():
        arguments.db.unlink()
    db = arguments.db
    fx = arguments.fixtures

    print("[1] initial frame, blind draws, ballots and the operator full card")
    run_cli(db, "frame", str(fx / "launch-frame.json"))
    run_cli(db, "draws", str(fx / "renewal-draws.json"))
    run_cli(db, "ballots", str(fx / "renewal-returns.json"))
    launch_receipt = run_cli(db, "publish", str(fx / "operator-card.json"))
    launch_card = launch_receipt["card"]
    check("launch card activated", launch_receipt["activated"], True)
    check("launch card frame", launch_card["frame_revision"], 1)

    print("[2] calibration on the fully covered initial target")
    first = run_cli(db, "calibration")
    check("initial weighted correction", first["weighted_correction_share"], "3/20")
    check("initial conservative interval", first["conservative_interval"],
          {"lower": "3/20", "upper": "3/20"})

    print("[3] expand the target with notebook; old blind evidence is untouched")
    run_cli(db, "frame", str(fx / "expanded-frame.json"))
    report = run_cli(db, "calibration")
    check("target traffic", report["target_requests"], 100)
    check("covered traffic", report["covered_requests"], 80)
    check("uncovered positive traffic", report["uncovered_requests"], 20)
    check("covered share", report["covered_share"], "4/5")
    check("signable correction ratio", report["weighted_correction_share"], "3/20")
    check("covered impact", report["covered_impact_share"], "3/25")
    check("conservative full-target interval", report["conservative_interval"],
          {"lower": "3/25", "upper": "8/25"})
    notebook = next(row for row in report["actions"] if row["action"] == "notebook")
    check("notebook has no decided evidence", notebook["decided"], 0)
    check("notebook not treated as covered", notebook["covered"], False)
    check("notebook ratio is null, not zero", notebook["correction_share"], None)

    print("[4] boundary: the legacy full card cannot open the newly scoped action")
    legacy_route = run_cli(db, "route", "notebook", "id-1")
    check("legacy card holds notebook", legacy_route["enabled"], False)
    check("legacy scope reason", legacy_route["reason"], "outside_card_scope")
    check("legacy card id preserved", legacy_route["card_id"], "launch")

    print("[5] operator signs the strategy-1 scoped full renewal card")
    renewal = run_cli(db, "publish", str(fx / "renewal-scoped-card.json"))
    check("renewal activated", renewal["activated"], True)

    print("[6] formal route entries for all three actions (fresh process)")
    expected = {
        "completion": (True, "full", "operator_full"),
        "inline": (True, "full", "operator_full"),
        "notebook": (False, "hold", "outside_card_scope"),
    }
    routes = {}
    for action in ("completion", "inline", "notebook"):
        result = run_cli(db, "route", action, "id-1")
        routes[action] = result
        check(f"{action} enabled", result["enabled"], expected[action][0])
        check(f"{action} exposure", result["exposure"], expected[action][1])
        check(f"{action} reason", result["reason"], expected[action][2])
        check(f"{action} frame generation", result["frame_revision"], 2)
        check(f"{action} card", result["card_id"], "renewal-scoped-full")

    print("[7] another independent process must observe the same routing")
    for action in ("completion", "inline", "notebook"):
        reopened = run_cli(db, "route", action, "id-1")
        check(f"restart-stable {action}", reopened, routes[action])

    print("[8] the old card remains readable exactly as signed")
    history_card = run_cli(db, "card", "launch")["card"]
    check("historical card immutability", history_card, launch_card)
    listing = run_cli(db, "cards")["cards"]
    check("newest-first card order", [item["card_id"] for item in listing],
          ["renewal-scoped-full", "launch"])
    check("active pointer", [item["active"] for item in listing], [True, False])

    print(f"\nregression passed; archive kept at {db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
