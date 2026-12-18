"""Entry point for the Food Delivery Order Dispatch System simulator.

Run from the project root with::

    python src/main.py
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import STATE_FILE, init_system

logger = logging.getLogger(__name__)


def configure_logging():
    """Configure root logging for console debugging output."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main():
    """Initialise the system, run the interactive loop and save state on exit.

    Returns:
        Process exit code.
    """
    configure_logging()
    system = init_system()
    display = DisplayManager(system)
    manager = InputManager(system, display)
    try:
        manager.run()
    finally:
        try:
            system.save_state(STATE_FILE)
        except OSError:
            logger.exception("Failed to save state to %s", STATE_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
