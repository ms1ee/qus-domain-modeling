"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [config.json]

The optional config file may set ``initial_funds``, ``recruit_cost`` and
``recruit_min_funds``. Log verbosity can be set with the environment variable
DISPATCH_LOG_LEVEL (e.g. DEBUG, INFO, WARNING).
"""

import logging
import os
import sys
from typing import Optional, Sequence

from input_manager import InputManager
from order import OrderManager
from system import init_system


def configure_logging() -> None:
    """Configure root logging from the DISPATCH_LOG_LEVEL environment variable."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Initialize the system and run the interactive command loop.

    Args:
        argv: Command-line arguments (without the program name).

    Returns:
        Process exit code.
    """
    configure_logging()
    args = list(argv) if argv is not None else sys.argv[1:]
    config_path = args[0] if args else None

    system_manager = init_system(config_path)
    order_manager = OrderManager(system_manager)
    InputManager(system_manager, order_manager).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
