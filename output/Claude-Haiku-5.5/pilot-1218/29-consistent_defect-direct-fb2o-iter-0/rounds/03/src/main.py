"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py`` (add ``--debug`` to log to the console).
"""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def configure_logging(debug: bool) -> None:
    """Configure logging to ``dispatch.log`` (or the console in debug mode)."""
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    if debug:
        logging.basicConfig(level=logging.DEBUG, format=fmt)
    else:
        logging.basicConfig(filename="dispatch.log", level=logging.INFO, format=fmt)


def main() -> int:
    """Initialise the system and run the interactive loop.

    Returns:
        Process exit code.
    """
    configure_logging("--debug" in sys.argv[1:])
    system = init_system()
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
