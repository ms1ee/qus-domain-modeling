"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]
"""

import logging
import os
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system

LOG_FILE = "dispatch.log"
DEFAULT_CONFIG = "config.json"


def configure_logging() -> None:
    """Configure file logging. The level can be set with LOG_LEVEL."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        filename=LOG_FILE,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the simulator.

    Args:
        argv: Command-line arguments without the program name.

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else argv
    if args:
        config_path = args[0]
    elif os.path.exists(DEFAULT_CONFIG):
        config_path = DEFAULT_CONFIG
    else:
        config_path = None

    configure_logging()
    logging.getLogger(__name__).info("Starting simulator")
    system = init_system(config_path)
    manager = InputManager(system, DisplayManager())
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
