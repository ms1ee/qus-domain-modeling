"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [--config PATH] [--debug]
"""

import argparse
import logging
import sys
from typing import List, Optional

from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line options.

    Args:
        argv: Argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def configure_logging(debug: bool) -> None:
    """Configure root logging for the application.

    Args:
        debug: When True, log at DEBUG level; otherwise WARNING.
    """
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Initialise the system and run the interactive command loop.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code (0 on success, 1 on initialisation failure).
    """
    args = parse_args(argv)
    configure_logging(args.debug)
    try:
        system = init_system(args.config)
    except Exception:
        logger.exception("System initialisation failed")
        print("Fatal error: the system could not be initialised.")
        return 1
    InputManager(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
