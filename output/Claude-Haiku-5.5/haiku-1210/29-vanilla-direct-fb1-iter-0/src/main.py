"""Entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--debug] [--log-file PATH] [--load PATH]
"""

import argparse
import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Command-line food delivery dispatch simulator.")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    parser.add_argument("--log-file", default=None,
                        help="write log output to this file")
    parser.add_argument("--load", default=None,
                        help="load a saved state JSON file at startup")
    return parser


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )

    system = init_system()
    if args.load:
        try:
            system.load_state(args.load)
            print(f"Loaded state from {args.load}.")
        except (OSError, ValueError, KeyError) as exc:
            print(f"Could not load '{args.load}': {exc}. Starting fresh.")
            system = init_system()

    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    finally:
        print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
