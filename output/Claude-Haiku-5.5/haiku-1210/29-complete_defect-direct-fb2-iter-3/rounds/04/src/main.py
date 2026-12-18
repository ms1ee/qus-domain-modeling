"""Command-line entry point for the Food Delivery Order Dispatch System.

Run from the project root with::

    python src/main.py [--config FILE] [--save FILE] [--debug]

The main loop is the simulation driver: each iteration accepts one user
dispatch cycle, and simulated time advances by one tick per tick unit
(the ``tick`` command).
"""

import argparse
import logging
import sys

import globalvar
import persistence
from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch")

BANNER = """==============================================
 Food Delivery Order Dispatch System (8x8 grid)
 Type 'help' for commands. Type 'quit' to exit.
=============================================="""


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to ``sys.argv[1:]``).

    Returns:
        The parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file overriding parameters")
    parser.add_argument("--save", help="write a JSON snapshot on exit")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Run the interactive dispatch loop.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code (0 on normal exit).
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    if args.config:
        try:
            persistence.apply_config(args.config)
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load config ({exc}); using defaults.")

    init_system()
    manager = InputManager()
    print(BANNER)

    while globalvar.get_value("running", True):
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            keep_running = manager.process(line)
        except Exception as exc:  # error recovery keeps state intact
            logger.exception("unexpected error while processing command")
            print(f"Unexpected error: {exc}. The system is still running.")
            keep_running = True
        if not keep_running:
            break

    if args.save:
        try:
            persistence.save_snapshot(args.save)
            print(f"Snapshot saved to {args.save}.")
        except OSError as exc:
            print(f"Could not save snapshot: {exc}")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
