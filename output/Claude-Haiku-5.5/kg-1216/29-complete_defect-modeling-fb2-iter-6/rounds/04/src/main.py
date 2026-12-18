"""Entry point of the food delivery dispatch simulator."""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, initialize the system and run the command loop.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system_manager = init_system(args.config)
    display = DisplayManager()
    input_manager = InputManager(system_manager, display)
    try:
        input_manager.run()
    except KeyboardInterrupt:
        system_manager.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
