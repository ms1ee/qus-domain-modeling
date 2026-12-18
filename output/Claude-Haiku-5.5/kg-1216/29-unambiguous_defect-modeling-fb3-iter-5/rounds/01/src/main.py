"""Entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``.  Each loop iteration processes one command and
then advances the simulation by one tick.
"""

import logging
import sys

import constants
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system

WELCOME = (
    "=== Food Delivery Dispatch Simulator ===\n"
    "Map: 8x8 grid, 800x800 units. Restaurants/customers are placed on streets.\n"
    "Type 'help' for commands."
)


def setup_logging():
    """Configure file logging; fall back silently if the log file is unwritable."""
    try:
        logging.basicConfig(
            filename=constants.LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


def main():
    """Run the interactive simulation loop.

    Returns:
        int: Process exit code.
    """
    setup_logging()
    init_system()
    system = SystemManager()
    order_manager = OrderManager()
    display = DisplayManager()
    input_manager = InputManager(system, order_manager, display)
    logger = logging.getLogger("dispatch.main")

    print(WELCOME)
    while system.is_running:
        try:
            line = input_manager.read_command()
        except (EOFError, KeyboardInterrupt):
            print()
            system.stop()
            break
        try:
            response = input_manager.dispatch(line) if line else ""
        except Exception:  # pylint: disable=broad-except
            logger.exception("Unhandled error in command loop")
            response = "Unexpected error; the system state has been preserved."
        if response:
            print(response)
        if system.is_running:
            try:
                system.tick()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unhandled error during tick")

    saved = system.save_state()
    print("State saved to config.json." if saved else "Could not save state; see dispatch.log.")
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
