"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with ``python src/main.py`` or
``python -m src.main``.
"""

import argparse
import logging
import os
import sys
from typing import List, Optional

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402

BANNER = """==============================================
 Food Delivery Order Dispatch System (8x8 grid)
 Type 'help' for commands, 'quit' to exit.
=============================================="""


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace with ``config`` and ``debug`` attributes.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON config file")
    parser.add_argument(
        "--debug", action="store_true", help="enable debug logging to stderr"
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Start the interactive simulator.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system(args.config)
    display = DisplayManager(system)
    manager = InputManager(system, display)
    print(BANNER)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
