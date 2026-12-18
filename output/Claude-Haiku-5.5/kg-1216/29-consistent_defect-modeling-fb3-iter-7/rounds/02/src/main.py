"""Entry point for the food delivery dispatch simulator.

Run with: python src/main.py
"""

import logging
import sys

import system
from display import DisplayManager
from input_manager import InputManager

CONFIG_PATH = "config.json"


def main():
    """Configure logging, initialise the system and start the command loop.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = system.load_config_file(CONFIG_PATH)
    manager = system.init_system(config)
    display = DisplayManager(manager.grid_map)
    cli = InputManager(manager, display)
    try:
        cli.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
