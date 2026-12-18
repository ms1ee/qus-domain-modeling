"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py`` (optionally from any working directory).
An optional ``config.json`` in the working directory may override
``initial_funds``.
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from system import init_system, load_config  # noqa: E402

LOGGER = logging.getLogger("dispatch")
CONFIG_PATH = "config.json"


def main():
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit code (0 on normal exit).
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    config = load_config(CONFIG_PATH)
    if "initial_funds" in config:
        try:
            system.funds = int(config["initial_funds"])
        except (TypeError, ValueError):
            LOGGER.warning("Invalid initial_funds in %s; using default", CONFIG_PATH)

    order_manager = OrderManager()
    display = DisplayManager()
    try:
        InputManager(system, order_manager, display).run()
    except Exception:  # last-resort recovery, keeps the terminal clean
        LOGGER.exception("Fatal error in dispatch loop")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
