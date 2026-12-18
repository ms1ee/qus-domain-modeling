"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]
"""

from __future__ import annotations

import logging
import sys
from typing import List, Optional

from input_manager import InputManager
from system import DEFAULT_CONFIG_PATH, init_system


def configure_logging() -> None:
    """Send diagnostic logs to dispatch.log so the console stays clean."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Initialise the system and run the interactive loop.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else DEFAULT_CONFIG_PATH
    configure_logging()
    try:
        system = init_system(config_path)
    except Exception as exc:  # recovery: fall back to defaults
        logging.exception("Initialisation failed: %s", exc)
        system = init_system(None)
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
