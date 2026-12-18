"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config PATH] [--debug]
"""

import argparse
import logging
import os
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from persistence import load_parameters
from system import SystemManager, init_system


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to sys.argv[1:]).

    Returns:
        argparse.Namespace: Parsed options.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument(
        "--config",
        default=None,
        help=f"JSON parameter file (default: {config.PARAM_FILE} if present)",
    )
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def setup_logging(debug=False):
    """Configure root logging to stderr."""
    level = logging.DEBUG if debug else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv=None):
    """Run the interactive simulator.

    Args:
        argv: Optional argument list.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.debug)

    param_path = args.config or config.PARAM_FILE
    if args.config or os.path.exists(param_path):
        load_parameters(param_path)

    init_system()
    system = SystemManager()
    order_manager = OrderManager(system)
    display = DisplayManager()
    manager = InputManager(system, order_manager, display)

    try:
        manager.run()
    except KeyboardInterrupt:
        print()
    print("Simulator stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
