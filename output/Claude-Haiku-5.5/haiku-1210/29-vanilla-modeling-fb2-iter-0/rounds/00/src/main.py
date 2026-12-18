"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import sys

from input_manager import InputManager
from system import init_system


def configure_logging(level: int = logging.WARNING) -> None:
    """Configure application-wide logging.

    Args:
        level: Minimum level of messages to emit.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None) -> int:
    """Initialise the system and run the interactive command loop.

    Args:
        argv: Optional list of command-line arguments (unused).

    Returns:
        Process exit code.
    """
    configure_logging()
    system = init_system()
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
