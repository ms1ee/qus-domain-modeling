"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json] [--debug]
"""

import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system

DEFAULT_CONFIG_PATH = "config.json"


def configure_logging(debug: bool) -> None:
    """Configure root logging for console output.

    Args:
        debug: If True, enable DEBUG level; otherwise WARNING.
    """
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Initialize the system and run the interactive command loop.

    Args:
        argv: Command-line arguments without the program name.

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else list(argv)
    debug = "--debug" in args
    positional = [arg for arg in args if arg != "--debug"]
    configure_logging(debug)

    config_path = positional[0] if positional else DEFAULT_CONFIG_PATH
    init_system(config_path)
    system = SystemManager()
    display = DisplayManager()
    manager = InputManager(system, display)

    print("=" * 60)
    print(" Food Delivery Order Dispatch Simulator (8x8 grid, 800x800 units)")
    print("=" * 60)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
