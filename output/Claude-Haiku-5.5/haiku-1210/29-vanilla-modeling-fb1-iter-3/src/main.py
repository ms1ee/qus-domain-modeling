"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv.

    Returns:
        argparse.Namespace: Parsed arguments.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameter overrides")
    parser.add_argument(
        "--log-level",
        default=config.LOG_LEVEL,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity (default: %(default)s)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run the simulator.

    Args:
        argv (list[str] | None): Command-line arguments.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    if args.config:
        try:
            config.load_config_file(args.config)
        except (OSError, ValueError) as exc:
            print(f"Error: could not load configuration: {exc}")
            return 1
    manager = InputManager(system, OrderManager(), DisplayManager())
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
