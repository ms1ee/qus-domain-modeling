"""Entry point for the Food Delivery Order Dispatch simulator.

Run from the ``src`` directory (or with ``src`` on ``PYTHONPATH``):

    python main.py
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from order_model import MAP_SIZE
from system import init_system

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOG_PATH = "dispatch.log"


def configure_logging(log_path=LOG_PATH):
    """Configure file logging for debugging and diagnostics.

    Args:
        log_path (str): Destination of the log file.
    """
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Start the interactive simulator.

    Args:
        argv (list[str] | None): Unused; reserved for future options.

    Returns:
        int: Process exit status.
    """
    configure_logging()
    system = init_system(CONFIG_PATH)
    display = DisplayManager(map_size=MAP_SIZE)
    manager = InputManager(system, display)
    print("=" * 60)
    print("Food Delivery Order Dispatch System")
    print(f"Map: {MAP_SIZE}x{MAP_SIZE} units, 100-unit grid cells")
    print("=" * 60)
    try:
        manager.run()
    except Exception:  # noqa: BLE001 - last-resort guard
        logging.exception("Fatal error in main loop")
        print("A fatal error occurred. See dispatch.log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
