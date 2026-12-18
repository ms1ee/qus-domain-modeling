"""Entry point for the Food Delivery Order Dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import sys

from input_manager import InputManager
from system import init_system

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def main():
    """Initialize the system, configure logging and start the command loop.

    Returns:
        int: Process exit code.
    """
    system = init_system()
    level_name = str(system.config.get("log_level", "WARNING")).upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level, format=LOG_FORMAT, stream=sys.stderr)
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
