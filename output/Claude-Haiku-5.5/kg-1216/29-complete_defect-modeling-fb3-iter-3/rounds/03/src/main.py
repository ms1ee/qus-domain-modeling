"""Entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config config.json] [--debug] [--log-file PATH]
"""

import argparse
import logging
import os
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

DEFAULT_CONFIG_FILE = "config.json"


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery order dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging to stderr")
    parser.add_argument("--log-file", help="write log output to this file")
    return parser.parse_args(argv)


def configure_logging(debug: bool, log_file: Optional[str]) -> None:
    """Configure the root logger for console and optional file output."""
    level = logging.DEBUG if debug else logging.WARNING
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulator.

    Returns:
        Process exit code (0 on normal exit, 1 on startup failure).
    """
    args = parse_args(argv)
    configure_logging(args.debug, args.log_file)
    logger = logging.getLogger("main")

    config_path = args.config
    if config_path is None and os.path.exists(DEFAULT_CONFIG_FILE):
        config_path = DEFAULT_CONFIG_FILE

    try:
        system = init_system(config_path)
    except Exception:
        logger.exception("System initialisation failed")
        print("Failed to initialise the system. See log for details.")
        return 1

    manager = InputManager(system, OrderManager(), DisplayManager())
    print("=" * 60)
    print(" Food Delivery Order Dispatch System")
    print(f" Initial funds: {system.funds} | Riders: {len(system.riders)}")
    print("=" * 60)
    manager.run()
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
