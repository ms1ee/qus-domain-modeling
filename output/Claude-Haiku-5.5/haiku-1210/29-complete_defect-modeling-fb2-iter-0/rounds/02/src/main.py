"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--debug]
"""

import argparse
import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system, load_config

DEFAULT_CONFIG_FILE = "config.json"
LOG_FILE = "dispatch.log"

logger = logging.getLogger("dispatch")


def configure_logging(level):
    """Configure logging to a file (falling back to a null handler).

    Args:
        level: Logging level such as ``logging.WARNING``.
    """
    handlers = []
    try:
        handlers.append(logging.FileHandler(LOG_FILE, encoding="utf-8"))
    except OSError:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to ``sys.argv[1:]``).

    Returns:
        The parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator (8x8 grid)."
    )
    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG_FILE,
        help="JSON file with system parameter overrides (optional).",
    )
    parser.add_argument(
        "--debug", action="store_true", help="Enable debug logging."
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional command-line arguments.

    Returns:
        Process exit code (0 on normal exit).
    """
    args = parse_args(argv)
    configure_logging(logging.DEBUG if args.debug else logging.WARNING)
    config_path = args.config
    if config_path == DEFAULT_CONFIG_FILE and not os.path.exists(config_path):
        config_path = None
    config = load_config(config_path)
    try:
        manager = init_system(config)
        console = InputManager(manager, DisplayManager())
        console.run()
    except Exception:  # Top-level safety net.
        logger.exception("Fatal error in dispatch simulator")
        print("A fatal error occurred. See dispatch.log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
