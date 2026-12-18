"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [config.json]

The optional configuration file customizes system parameters. On exit the
system state is saved to ``dispatch_state.json`` in the working directory.
"""

import logging
import os
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system

STATE_FILE = "dispatch_state.json"


def configure_logging() -> None:
    """Configure logging; the level can be set with DISPATCH_LOG_LEVEL."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive dispatch simulator.

    Args:
        argv: Command-line arguments excluding the program name.

    Returns:
        Process exit code.
    """
    configure_logging()
    args = sys.argv[1:] if argv is None else argv
    config_path = args[0] if args else None

    system = init_system(config_path)
    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    finally:
        try:
            system.save_state(STATE_FILE)
        except OSError as exc:
            logging.getLogger(__name__).error("could not save state: %s", exc)
            print(f"Warning: could not save state to {STATE_FILE}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
