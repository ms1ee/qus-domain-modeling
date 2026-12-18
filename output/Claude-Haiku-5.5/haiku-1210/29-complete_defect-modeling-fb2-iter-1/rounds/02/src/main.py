"""Entry point for the Food Delivery Order Dispatch System command-line tool.

Usage:
    python src/main.py [--debug]
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def configure_logging(debug):
    """Configure root logging.

    Args:
        debug: When True, log DEBUG messages; otherwise WARNING and above.
    """
    level = logging.DEBUG if debug else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv=None):
    """Run the interactive dispatch simulator.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    configure_logging("--debug" in args)
    try:
        system = init_system()
    except Exception:  # Start-up failure is reported and exits cleanly.
        logging.exception("System initialisation failed")
        return 1
    display = DisplayManager(system.grid)
    InputManager(system, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
