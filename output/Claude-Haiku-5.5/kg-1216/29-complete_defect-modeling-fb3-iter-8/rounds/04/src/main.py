"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config CONFIG.json] [--save STATE.json]
                       [--log-level LEVEL]
"""

import argparse
import logging
import sys
from typing import Optional, Sequence

from config import load_config, save_state
from display import DisplayManager
from input_manager import InputManager
from system import init_system


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list, or None to use ``sys.argv``.

    Returns:
        Parsed namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--save", help="path to write a JSON state snapshot on exit")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity (default: WARNING)")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the simulator.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config = load_config(args.config)
    system = init_system(config)
    display = DisplayManager(system)
    manager = InputManager(system, display)
    try:
        manager.run()
    except KeyboardInterrupt:
        print()
    finally:
        if args.save:
            try:
                save_state(args.save, system)
            except OSError as exc:
                logging.getLogger(__name__).error("Could not save state: %s", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
