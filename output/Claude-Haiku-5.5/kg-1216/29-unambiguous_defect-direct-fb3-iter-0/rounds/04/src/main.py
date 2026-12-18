"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py

Each iteration of the main loop is one simulated tick: the user command is
executed first, then every rider moves one step.
"""

import logging
import os
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

logger = logging.getLogger("dispatch")

WELCOME = ("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)\n"
           "Type 'help' for commands, 'quit' to exit.")


def configure_logging():
    """Configure logging from the DISPATCH_LOG_LEVEL environment variable."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def enable_history():
    """Enable line editing and command history when readline is available."""
    try:
        import readline  # noqa: F401  (imported for its side effects)
    except ImportError:
        logger.debug("readline not available; command history disabled")


def main():
    """Run the interactive simulation loop.

    Returns:
        Process exit code.
    """
    configure_logging()
    enable_history()

    system = init_system()
    order_manager = OrderManager(system)
    display = DisplayManager()
    commands = InputManager(system, order_manager, display)

    print(WELCOME)
    while globalvar.get_value("running", True):
        try:
            line = input("dispatch> ")
        except EOFError:
            line = "quit"
        except KeyboardInterrupt:
            print()
            line = "quit"

        try:
            output = commands.handle(line)
        except Exception:  # noqa: BLE001 - keep the loop alive
            logger.exception("Unhandled error while processing command")
            output = "Internal error; the system state was preserved."
        if output:
            print(output)

        if not system.running:
            break

        try:
            system.tick()
        except Exception:  # noqa: BLE001
            logger.exception("Error during simulation tick")

    print("Simulation ended.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
