"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [path/to/config.json]
"""

import sys

import system as system_module
from display import DisplayManager
from input_manager import InputManager


def main(argv=None):
    """Start the interactive simulator.

    Args:
        argv: Optional list of command-line arguments (excluding the program
            name). The first argument, if present, is the configuration path.

    Returns:
        int: Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else None

    manager = system_module.init_system(config_path)
    display = DisplayManager()
    console = InputManager(manager, display)
    try:
        console.run()
    finally:
        manager.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
