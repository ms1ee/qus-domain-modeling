"""Entry point for the Food Delivery Order Dispatch simulator.

Run with ``python src/main.py`` from the project root.
"""

import logging
import os
import sys

import config
from input_manager import InputManager
from system import SystemManager, init_system

LOG_FILE = "dispatch.log"
CONFIG_FILE = "config.json"


def setup_logging() -> None:
    """Configure file logging for debugging and error tracking."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


def main() -> int:
    """Initialize the system and start the interactive command loop.

    Returns:
        Process exit code.
    """
    setup_logging()
    if os.path.exists(CONFIG_FILE):
        config.load_file(CONFIG_FILE)
    init_system()
    manager = SystemManager()
    InputManager(manager).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
