"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--save FILE] [--debug]

Each iteration of the main loop represents one unit of simulated time (a
tick): the user's command is processed, then the system advances one tick.
"""

import argparse
import logging
import sys
from typing import List, Optional

from config import load_settings, save_state
from display import DisplayManager
from input_manager import InputManager
from system import SystemManager

logger = logging.getLogger("dispatch")

BANNER = """==============================================
 Food Delivery Order Dispatch System (simulator)
 Map: 800x800 units, 8x8 grid of 100-unit cells
 Type 'help' for commands, 'quit' to exit.
=============================================="""


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON settings file", default=None)
    parser.add_argument("--save", help="write final state to this JSON file", default=None)
    parser.add_argument("--debug", help="enable debug logging", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulation loop.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    settings = load_settings(args.config)
    system = SystemManager(
        initial_funds=settings["initial_funds"],
        recruit_threshold=settings["recruit_threshold"],
        recruit_cost=settings["recruit_cost"],
    )
    manager = InputManager(system, DisplayManager())
    print(BANNER)

    try:
        while system.is_running:
            try:
                line = input(f"[tick {system.current_tick}] > ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            manager.handle(line)
            if system.is_running:
                system.tick()
    except Exception:
        logger.exception("Fatal error in main loop")
        return 1
    finally:
        if args.save:
            save_state(args.save, system)
    return 0


if __name__ == "__main__":
    sys.exit(main())
