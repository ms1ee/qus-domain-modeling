"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py [--config FILE] [--debug] [--log-file FILE]``.
The main loop reads one command per iteration; the ``tick`` command advances
simulated time, each tick moving every rider once.
"""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

WELCOME = """Food Delivery Dispatch Simulator
Map: 800x800 units, 8x8 cells of 100x100. Type 'help' for commands."""


def configure_logging(debug: bool, log_file: Optional[str]) -> None:
    """Configure the root logger for console or file output."""
    level = logging.DEBUG if debug else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=log_file,
    )


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--log-file", default=None, help="write logs to this file")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    configure_logging(args.debug, args.log_file)
    logger = logging.getLogger("dispatch.main")

    try:
        import readline  # noqa: F401 - enables line editing and history when available
    except ImportError:
        pass

    system = init_system(args.config)
    order_manager = OrderManager(system)
    display = DisplayManager()
    manager = InputManager(system, order_manager, display)

    print(WELCOME)
    while system.is_running():
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            manager.handle_line(line)
        except Exception:  # noqa: BLE001 - keep the loop alive on any failure
            logger.exception("Unhandled error in command loop")
            print("An unexpected error occurred; the system continues running.")
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
