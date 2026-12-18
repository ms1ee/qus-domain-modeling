"""Program entry point for the food delivery dispatch simulator.

Run from the repository root with::

    python src/main.py
"""

import logging
import sys
from typing import List, Optional

import globalvar
from config import load_config
from display import DisplayManager
from input_manager import InputManager
from system import init_system

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(level_name: str) -> None:
    """Configure the root logger.

    Args:
        level_name: Logging level name such as "WARNING" or "DEBUG".
    """
    level = getattr(logging, str(level_name).upper(), logging.WARNING)
    if not isinstance(level, int):
        level = logging.WARNING
    logging.basicConfig(level=level, format=LOG_FORMAT)


def main(argv: Optional[List[str]] = None) -> int:
    """Initialize the system and run the interactive command loop.

    Args:
        argv: Command-line arguments (unused; reserved for future options).

    Returns:
        Process exit code.
    """
    config = load_config()
    configure_logging(config.get("log_level", "WARNING"))
    init_system(config)

    system = globalvar.get_value("system")
    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    except Exception:  # noqa: BLE001 - last-resort recovery
        logging.getLogger(__name__).exception("Fatal error in main loop")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
