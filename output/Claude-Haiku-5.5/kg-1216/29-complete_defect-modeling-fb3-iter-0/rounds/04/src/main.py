"""Command-line entry point for the Food Delivery Order Dispatch System.

Usage:
    python src/main.py [--config config.json] [--log-level WARNING]
"""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace with ``config`` and ``log_level``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="config.json",
                        help="JSON file with system parameter overrides")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Initialise the system and run the interactive command loop.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_system(args.config)
    manager = InputManager(display=DisplayManager())
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
