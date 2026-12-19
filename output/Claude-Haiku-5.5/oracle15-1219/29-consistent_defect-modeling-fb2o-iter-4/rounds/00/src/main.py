"""Entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import os
import sys

import system
from display_manager import DisplayManager
from input_manager import InputManager
from order import OrderManager

CONFIG_FILE = "config.json"
LOG_FILE = "dispatch.log"


def configure_logging() -> None:
    """Send debug and error logs to a file so the console stays clean."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit code.
    """
    configure_logging()
    try:
        manager = system.init_system()
        if os.path.exists(CONFIG_FILE):
            try:
                system.load_config(CONFIG_FILE)
            except (OSError, ValueError) as exc:
                print(f"Warning: could not load {CONFIG_FILE}: {exc}")
        orders = OrderManager(manager)
        display = DisplayManager(manager)
        console = InputManager(manager, orders, display)
        console.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
    except Exception as exc:  # last-resort guard
        logging.getLogger("dispatch.main").exception("Fatal error")
        print(f"Fatal error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
