"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python main.py [--config CONFIG_JSON] [--snapshot SNAPSHOT_JSON] [--debug]
"""

import argparse
import logging
import os
import sys

from input_manager import InputManager
from system import init_system


def _configure_logging(debug):
    """Send log output to ``dispatch.log`` at the requested verbosity."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        filename="dispatch.log",
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Parse arguments, initialise the system and run the command loop.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code (0 on normal exit).
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator (8x8 grid).")
    parser.add_argument("--config", default="config.json",
                        help="JSON file with system parameters (optional)")
    parser.add_argument("--snapshot", default="dispatch_snapshot.json",
                        help="file written with the system state on exit")
    parser.add_argument("--debug", action="store_true",
                        help="enable verbose debug logging")
    args = parser.parse_args(argv)

    _configure_logging(args.debug)
    config_path = args.config if os.path.exists(args.config) else None
    system = init_system(config_path)
    manager = InputManager(system, snapshot_path=args.snapshot)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
