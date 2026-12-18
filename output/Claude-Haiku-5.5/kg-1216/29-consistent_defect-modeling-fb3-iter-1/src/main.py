"""Entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--debug]
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def configure_logging(debug=False):
    """Configure the root logger for console output.

    Args:
        debug: When True, log at DEBUG level; otherwise WARNING.

    Returns:
        None
    """
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Run the command-line simulator.

    Args:
        argv: Optional list of command-line arguments (without program name).

    Returns:
        int: Process exit status.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    configure_logging(debug="--debug" in args)
    system = init_system()
    cli = InputManager(system, DisplayManager(map_size=16))
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
