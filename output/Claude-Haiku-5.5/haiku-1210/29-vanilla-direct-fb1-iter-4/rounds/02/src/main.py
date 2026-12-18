"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config CONFIG_FILE] [--debug]
"""

import argparse
import logging
import sys

import config
from display_manager import DisplayManager
from input_manager import InputManager
from system import init_system


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator (CLI)."
    )
    parser.add_argument("--config", default=None,
                        help="JSON file overriding system parameters")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Configure logging, initialise the system and start the CLI.

    Returns:
        Process exit code (0 on normal exit, 1 on start-up failure).
    """
    args = parse_args(argv)
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(args.config)
    except ValueError as exc:
        print(f"Start-up failed: {exc}", file=sys.stderr)
        return 1
    InputManager(system, DisplayManager()).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
