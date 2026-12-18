"""Entry point for the Food Delivery Order Dispatch simulator."""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def main(argv=None):
    """Start the command-line dispatch simulator.

    Args:
        argv: Optional list of command-line arguments.  The first argument,
            if given, is a path to a JSON configuration file.

    Returns:
        int: Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = argv[0] if argv else None
    system = init_system(config_path)
    display = DisplayManager(system)
    InputManager(system, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
