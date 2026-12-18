"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import sys

import system
from input_manager import InputManager


def setup_logging() -> None:
    """Configure logging to a file so the interactive output stays clean."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit code.
    """
    setup_logging()
    try:
        system.init_system()
        InputManager().run()
    except Exception as exc:  # last-resort error recovery
        logging.getLogger(__name__).exception("Fatal error")
        print(f"Fatal error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
