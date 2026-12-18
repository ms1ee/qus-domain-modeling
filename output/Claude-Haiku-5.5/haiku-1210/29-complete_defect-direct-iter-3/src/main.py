"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

The optional argument selects a JSON configuration file. When omitted,
``config.json`` in the current directory is used if present; otherwise the
built-in defaults apply. Set the ``DISPATCH_LOG_LEVEL`` environment
variable (e.g. DEBUG, INFO) for verbose logging to stderr.
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

DEFAULT_CONFIG_PATH = "config.json"


def configure_logging():
    """Configure the root logger from the DISPATCH_LOG_LEVEL variable."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv=None):
    """Run the dispatch simulator.

    Args:
        argv: Optional list of command-line arguments (excluding the
            program name). Defaults to ``sys.argv[1:]``.

    Returns:
        Process exit status (0 on normal exit).
    """
    args = list(sys.argv[1:] if argv is None else argv)
    configure_logging()
    config_path = args[0] if args else DEFAULT_CONFIG_PATH
    system = init_system(config_path)
    order_manager = OrderManager(system)
    display = DisplayManager()
    manager = InputManager(system, order_manager, display)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
