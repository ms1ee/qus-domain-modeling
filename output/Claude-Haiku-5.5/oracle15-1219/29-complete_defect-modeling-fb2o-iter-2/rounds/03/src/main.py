"""Entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``.
"""

import logging
import sys

from input_manager import InputManager
from system import init_system


def setup_logging(log_file="dispatch.log"):
    """Configure file-based logging so the console stays clean.

    Args:
        log_file (str): Path of the log file.
    """
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Initialise the system and start the interactive command loop.

    Args:
        argv (list[str] | None): Unused; reserved for future options.

    Returns:
        int: Process exit code.
    """
    setup_logging()
    try:
        manager = init_system()
    except Exception as exc:  # Report startup failure clearly.
        logging.getLogger(__name__).exception("System initialisation failed")
        print(f"Failed to initialise the system: {exc}")
        return 1
    InputManager(manager).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
