"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py`` from the project root.
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system

LOG_PATH = "dispatch.log"


def setup_logging(log_path=LOG_PATH):
    """Configure file-based debug logging for the application.

    Args:
        log_path: Path of the log file. Logging is skipped if it cannot be
            opened.
    """
    logger = logging.getLogger("fooddispatch")
    logger.setLevel(logging.DEBUG)
    try:
        handler = logging.FileHandler(log_path, encoding="utf-8")
    except OSError:
        return
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)


def main(argv=None):
    """Start the interactive simulator.

    Args:
        argv: Optional list of command-line arguments; the first element, if
            present, is a path to a configuration file.

    Returns:
        Process exit code (0 on normal exit).
    """
    argv = sys.argv[1:] if argv is None else argv
    setup_logging(os.environ.get("DISPATCH_LOG", LOG_PATH))
    config_path = argv[0] if argv else None
    system = init_system(config_path)
    display = DisplayManager(system)
    InputManager(system, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
