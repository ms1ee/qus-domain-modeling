"""Entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--debug]
"""

import argparse
import logging
import os
import sys
from typing import List, Optional

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)


def parse_arguments(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Command-line food delivery dispatch simulator."
    )
    parser.add_argument("--config", default=None,
                        help="path to a JSON file with system parameters")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Start the simulator and run the interactive loop.

    Returns:
        Process exit code.
    """
    args = parse_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        import readline  # noqa: F401  # enables arrow-key history where available
    except ImportError:
        pass

    from display import DisplayManager
    from input_manager import InputManager
    from system import init_system

    system = init_system(args.config)
    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    except KeyboardInterrupt:
        system.shutdown()
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
