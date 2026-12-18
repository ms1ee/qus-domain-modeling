"""Entry point for the food delivery dispatch simulator command-line program.

Usage:
    python src/main.py [--debug]
"""

import logging
import sys

from display_manager import DisplayManager
from input_manager import InputManager
from system import init_system


def configure_logging(debug=False):
    """Configure the root logging handler for the application.

    Args:
        debug: When True, log at DEBUG level; otherwise WARNING.
    """
    level = logging.DEBUG if debug else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Run the interactive dispatch simulator.

    Args:
        argv: Optional list of command-line arguments (without program name).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    configure_logging(debug="--debug" in args)
    try:
        system = init_system()
    except Exception as exc:  # Report startup failures clearly.
        logging.getLogger("dispatch").exception("Initialisation failed")
        print(f"Failed to initialise the system: {exc}")
        return 1
    display = DisplayManager(system)
    manager = InputManager(system, display)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
