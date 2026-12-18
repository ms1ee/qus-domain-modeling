"""Entry point for the food delivery dispatch simulator.

Run from the project root with::

    python src/main.py

The script initialises global state, prints a banner, and enters the
interactive command loop until the user quits.
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def configure_logging() -> None:
    """Configure console logging for the application (warnings and above)."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def main() -> int:
    """Run the interactive simulator.

    Returns:
        Process exit code (0 on normal exit).
    """
    configure_logging()
    manager = init_system()
    display = DisplayManager(manager.grid_map)
    InputManager(manager, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
