"""Entry point for the Food Delivery Order Dispatch simulator.

Main loop: each iteration reads one command from the user. Simulated time
advances in units of one tick through the ``tick`` command (which calls
``SystemManager.tick`` once per unit), and every tick moves all riders.
"""

import logging
import sys

from config import LOG_FILE
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system


def setup_logging(log_file: str = LOG_FILE) -> None:
    """Configure file logging for debugging and auditing."""
    try:
        logging.basicConfig(
            filename=log_file,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            encoding="utf-8",
        )
    except OSError:
        logging.basicConfig(stream=sys.stderr, level=logging.WARNING)


def main() -> int:
    """Run the interactive dispatch simulator.

    Returns:
        Process exit code.
    """
    setup_logging()
    system = init_system()
    order_manager = OrderManager(system)
    display = DisplayManager()
    manager = InputManager(system, order_manager, display)

    print("Food Delivery Order Dispatch System")
    print("Type 'help' for a list of commands, 'quit' to exit.")
    while system.running:
        line = manager.read_line()
        if not manager.handle(line):
            system.running = False
    return 0


if __name__ == "__main__":
    sys.exit(main())
