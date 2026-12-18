"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import sys

from input_manager import InputManager
from system import SystemManager, init_system


def setup_logging() -> None:
    """Configure logging to stderr; warnings and above by default."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit code (0 on normal exit).
    """
    setup_logging()
    init_system()
    system = SystemManager()
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
