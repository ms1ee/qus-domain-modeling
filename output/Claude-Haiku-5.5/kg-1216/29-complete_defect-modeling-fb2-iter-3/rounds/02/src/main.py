"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch")

DEFAULT_CONFIG_PATH = "config.json"


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list; defaults to ``sys.argv[1:]``.

    Returns:
        The parsed namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery order dispatch simulator")
    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG_PATH,
        help="path to a JSON configuration file (missing file uses defaults)",
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(args.config)
    except Exception:
        logger.exception("Failed to initialise the system")
        return 1

    display = DisplayManager(system.grid)
    manager = InputManager(system, display)
    try:
        manager.run()
    finally:
        try:
            saved_to = system.save_state()
            print(f"System state saved to {saved_to}")
        except OSError as exc:
            logger.error("Could not save system state: %s", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
