"""Entry point for the food delivery dispatch simulator.

Run with: python src/main.py [--config path/to/config.json] [--debug]
"""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit code (0 on normal exit, 1 on unexpected failure).
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(args.config)
        display = DisplayManager(system)
        InputManager(system, display).run()
    except Exception as exc:  # noqa: BLE001 - top-level safety net
        logging.getLogger("dispatch.main").exception("Fatal error")
        print(f"Fatal error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
