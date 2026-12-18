"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--save FILE] [--log-level LEVEL]
                       [--log-file FILE]
"""

import argparse
import logging
import sys

from config import load_settings
from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv (list[str] | None): Arguments to parse (default sys.argv).

    Returns:
        argparse.Namespace: Parsed options.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file overriding system parameters")
    parser.add_argument("--save", help="JSON file to write state to on exit")
    parser.add_argument(
        "--log-level", default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default WARNING)",
    )
    parser.add_argument(
        "--log-file", default="dispatch.log",
        help="Log file path (default dispatch.log)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run the dispatch simulator.

    Args:
        argv (list[str] | None): Command-line arguments (default sys.argv).

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )

    if args.config:
        try:
            load_settings(args.config)
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration ({exc}); using defaults.")

    init_system()
    system = SystemManager()
    display = DisplayManager()
    manager = InputManager(system, display)

    print("Food Delivery Dispatch Simulator - 8x8 grid, 800x800 units")
    try:
        manager.run()
    finally:
        if args.save:
            try:
                system.save_state(args.save)
                print(f"State saved to {args.save}")
            except OSError as exc:
                print(f"Could not save state: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
