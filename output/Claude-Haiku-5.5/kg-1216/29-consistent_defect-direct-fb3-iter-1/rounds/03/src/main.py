"""Entry point for the Food Delivery Order Dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system

CONFIG_PATH = "config.json"
LOG_PATH = "dispatch.log"


def setup_logging():
    """Configure file logging; level can be set with DISPATCH_LOG_LEVEL."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        filename=LOG_PATH,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Initialise the system and run the interactive command loop.

    Args:
        argv: Unused argument list placeholder for future options.

    Returns:
        Process exit code.
    """
    setup_logging()
    init_system()
    system = SystemManager()

    if os.path.exists(CONFIG_PATH):
        try:
            system.load_config(CONFIG_PATH)
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load {CONFIG_PATH}: {exc}. Using defaults.")
            logging.getLogger(__name__).warning("Config load failed: %s", exc)

    order_manager = OrderManager(system)
    display = DisplayManager()
    cli = InputManager(system, order_manager, display)
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
