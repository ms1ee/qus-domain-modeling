"""Entry point for the Food Delivery Order Dispatch simulator.

Usage (from the project root):
    python src/main.py [--config FILE] [--save FILE] [--debug]
"""

import argparse
import logging
import sys
from typing import List, Optional

import system
from input_manager import InputManager


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace with attributes config, save and debug.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--save", help="write the final state to this JSON file on exit")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the simulator.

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
    system.init_system(args.config)
    manager = system.get_manager()
    interface = InputManager(manager)
    try:
        interface.run()
    finally:
        if args.save:
            try:
                manager.save_state(args.save)
                print(f"State saved to {args.save}")
            except OSError as exc:
                print(f"Error: could not save state: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
