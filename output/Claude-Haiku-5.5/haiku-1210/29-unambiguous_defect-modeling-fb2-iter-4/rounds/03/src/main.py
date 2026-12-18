"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config CONFIG.json] [--load STATE.json] [--log-level LEVEL]
"""

import argparse
import logging
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from config import load_config  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        argparse.Namespace: Parsed arguments.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--load", help="JSON state file to restore on startup")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity (default: WARNING)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = load_config(args.config)
    system = init_system(settings)
    if args.load:
        try:
            system.load_state(args.load)
            print(f"Loaded state from {args.load}.")
        except (OSError, ValueError) as exc:
            print(f"Could not load state ({exc}); starting fresh.")
    console = InputManager(system, DisplayManager())
    console.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
