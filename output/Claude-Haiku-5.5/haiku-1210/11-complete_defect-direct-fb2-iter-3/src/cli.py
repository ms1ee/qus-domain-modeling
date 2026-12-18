"""Command-line interface for the data processing and testing platform.

Examples:
    python -m src.cli demo
    python -m src.cli test
    python -m src.cli score --user-id E1001 --name "Alice" --archive
    python -m src.cli all --user-id E1001 --name "Alice" --archive
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import scoring  # noqa: E402
from src import utils  # noqa: E402

DEFAULT_ARCHIVE_DIR = PROJECT_ROOT / "reports"


def run_demo() -> None:
    """Execute every data processing function with sample inputs and print results."""
    print("== compare_numbers ==")
    print(f"compare_numbers(1, 2) = {utils.compare_numbers(1, 2)}")
    print(f"compare_numbers(2.5, 2.5) = {utils.compare_numbers(2.5, 2.5)}")
    print(f"compare_numbers(3, 1) = {utils.compare_numbers(3, 1)}")

    print("== filter_data ==")
    print(f"filter_data([1, -2, 3, -4], x > 0) = "
          f"{utils.filter_data([1, -2, 3, -4], lambda x: x > 0)}")

    print("== create_adder ==")
    add5 = utils.create_adder(5)
    print(f"create_adder(5)(10) = {add5(10)}")

    print("== extract_unique ==")
    print(f"extract_unique(['a', 'b', 'a', 'c', 'b']) = "
          f"{utils.extract_unique(['a', 'b', 'a', 'c', 'b'])}")

    print("== recursive_replace ==")
    data = {"name": "x", "items": ["x", {"deep": "x"}], "n": 1}
    print(f"recursive_replace(data, 'x', 'y') = "
          f"{utils.recursive_replace(data, 'x', 'y')}")

    print("== batch_map_replace ==")
    mapping = {"red": "R", "green": "G"}
    print(f"batch_map_replace(['red', 'blue', 'green'], mapping) = "
          f"{utils.batch_map_replace(['red', 'blue', 'green'], mapping)}")
    print(f"batch_map_replace({{'k': 'red'}}, mapping) = "
          f"{utils.batch_map_replace({'k': 'red'}, mapping)}")
    return None


def _identity(args: argparse.Namespace) -> Dict[str, Optional[str]]:
    return {"user_id": args.user_id, "name": args.name}


def _archive(report: Dict[str, Any], identity: Dict[str, Optional[str]],
             archive_dir: Path, command: str) -> Path:
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_id = (identity.get("user_id") or "anonymous").replace("/", "_")
    path = archive_dir / f"report_{safe_id}_{command}_{stamp}.json"
    serializable = {
        "command": command,
        "identity": identity,
        "timestamp": stamp,
        "total_score": report["total_score"],
        "total": report["total"],
        "all_passed": report["all_passed"],
        "duration_seconds": report["duration_seconds"],
        "modules": report["modules"],
    }
    path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _print_identity(identity: Dict[str, Optional[str]]) -> None:
    if identity.get("user_id") or identity.get("name"):
        print(f"Submitter: name={identity.get('name') or '-'} "
              f"id={identity.get('user_id') or '-'}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Submitter identity, e.g. employee ID.")
    parser.add_argument("--name", dest="name", default=None,
                        help="Submitter name.")
    parser.add_argument("--archive", action="store_true",
                        help="Archive score reports as JSON files.")
    parser.add_argument("--archive-dir", dest="archive_dir", default=str(DEFAULT_ARCHIVE_DIR),
                        help="Directory for archived reports (default: reports/).")

    sub = parser.add_subparsers(dest="command")
    sub.required = False
    sub.add_parser("demo", help="Run all data processing functions with sample inputs.")
    sub.add_parser("test", help="Run all unit tests.")
    sub.add_parser("score", help="Run tests and print the score report.")
    sub.add_parser("all", help="Run demo, tests and score report.")
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    identity = _identity(args)
    _print_identity(identity)

    exit_code = 0

    if command in ("demo", "all"):
        run_demo()

    if command in ("test", "score", "all"):
        report = scoring.run_tests(verbosity=2 if command == "test" else 1)
        if command == "test":
            print(report["runner_output"])
        else:
            print(scoring.format_report(report))
        if args.archive:
            path = _archive(report, identity, Path(args.archive_dir), command)
            print(f"Report archived to: {path}")
        exit_code = 0 if report["all_passed"] else 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
