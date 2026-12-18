"""Entry point for the Food Delivery Order Dispatch System simulator.

Run from the project root with::

    python src/main.py
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, load_config

CONFIG_PATH = "config.json"
LOG_PATH = "dispatch.log"


def configure_logging() -> None:
    """Configure file-based logging for debugging and diagnostics."""
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Build the system components and run the interactive loop.

    Returns:
        The process exit code.
    """
    configure_logging()
    try:
        config = load_config(CONFIG_PATH)
        system = SystemManager(config)
        order_manager = OrderManager(system)
        display = DisplayManager()
        cli = InputManager(system, order_manager, display)
        cli.run()
    except Exception:  # Top-level safety net.
        logging.exception("Fatal error in dispatch simulator")
        print("A fatal error occurred. See dispatch.log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
