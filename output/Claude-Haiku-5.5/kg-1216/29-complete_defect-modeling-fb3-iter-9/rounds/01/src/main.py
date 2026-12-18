"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with:  python src/main.py
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def main() -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit status.
    """
    logging.basicConfig(
        level=os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    display = DisplayManager(system)
    manager = InputManager(system, display)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
