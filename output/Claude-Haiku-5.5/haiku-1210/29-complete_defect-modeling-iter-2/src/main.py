"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

An optional JSON configuration file overrides system parameters. If no path
is given, ``config.json`` in the current directory is used when present.
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system, load_config

DEFAULT_CONFIG_PATH = "config.json"


def main(argv=None):
    """Start the simulator.

    Args:
        argv: Optional list of command-line arguments (excluding program name).

    Returns:
        Process exit code (0 on normal exit).
    """
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config_path = argv[0] if argv else DEFAULT_CONFIG_PATH
    if os.path.isfile(config_path):
        if load_config(config_path):
            print(f"Loaded configuration from {config_path}.")
        else:
            print(f"Warning: configuration file {config_path} could not be applied.")
    elif argv:
        print(f"Warning: configuration file {config_path} not found; using defaults.")

    system = init_system()
    display = DisplayManager()
    manager = InputManager(system, display)

    print("=" * 60)
    print(" Food Delivery Order Dispatch System")
    print("=" * 60)
    manager.run()
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
