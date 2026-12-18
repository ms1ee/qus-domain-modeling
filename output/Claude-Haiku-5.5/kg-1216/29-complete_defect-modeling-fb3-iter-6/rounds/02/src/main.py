"""Entry point for the food delivery order dispatch simulator.

Run with ``python src/main.py``.
"""

import logging
import os
import sys
from typing import Optional

from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch.main")


def configure_logging() -> None:
    """Configure logging from the ``DISPATCH_LOG_LEVEL`` environment variable.

    Defaults to WARNING so the interactive output stays clean.
    """
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[list] = None) -> int:
    """Initialise the system and run the interactive command loop.

    Args:
        argv: Unused command line arguments, reserved for future options.

    Returns:
        Process exit code (0 on success, 1 on initialisation failure).
    """
    configure_logging()
    try:
        system = init_system()
    except Exception:  # Initialisation failures must be reported clearly.
        logger.exception("System initialisation failed")
        print("Fatal error: the dispatch system could not be initialised.")
        return 1
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
