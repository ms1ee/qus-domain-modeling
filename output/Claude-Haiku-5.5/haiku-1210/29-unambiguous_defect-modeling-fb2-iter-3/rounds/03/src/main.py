"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

LOG_FILE = "dispatch.log"


def configure_logging() -> None:
    """Send debug and error output to a log file."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit code (0 on normal exit).
    """
    configure_logging()
    system = init_system()
    order_manager = OrderManager(system)
    display = DisplayManager()
    InputManager(system, order_manager, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
