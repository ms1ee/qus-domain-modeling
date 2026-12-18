"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config path/to/config.json] [--log-level LEVEL]
"""

import argparse
import logging
import sys

from input_manager import InputManager
from system import init_system


def parse_args(argv=None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Initialize the system and run the interactive loop.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(args.config)
        InputManager(system).run()
    except Exception:
        logging.getLogger(__name__).exception("Fatal error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
