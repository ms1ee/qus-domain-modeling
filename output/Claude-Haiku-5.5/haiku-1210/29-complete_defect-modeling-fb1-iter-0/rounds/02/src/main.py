"""Entry point for the food delivery order dispatch simulator.

Usage:
    python src/main.py [--save STATE_FILE] [--log-level LEVEL]
"""

import argparse
import json
import logging
import sys

from input_manager import InputManager
from system import init_system


def save_state(system, path):
    """Write a JSON snapshot of the system to ``path``.

    Args:
        system: The SystemManager to save.
        path: Destination file path.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(system.to_dict(), handle, indent=2)


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to ``sys.argv[1:]``).

    Returns:
        The parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--save", metavar="STATE_FILE",
                        help="write the final system state as JSON on exit")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity (default: WARNING)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional command-line arguments.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        import readline  # noqa: F401  (enables line editing and history)
    except ImportError:
        pass

    system = init_system()
    manager = InputManager(system)
    try:
        manager.run()
    finally:
        if args.save:
            try:
                save_state(system, args.save)
                print("State saved to %s" % args.save)
            except OSError as exc:
                logging.getLogger(__name__).error("Could not save state: %s", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
