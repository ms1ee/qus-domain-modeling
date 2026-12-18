"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config path/to/config.json] [--log-level LEVEL]
"""

import argparse
import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

logger = logging.getLogger(__name__)


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity (default: WARNING)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code (0 on normal exit, 1 on unrecoverable failure).
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(args.config)
        manager = InputManager(system, OrderManager(), DisplayManager())
        manager.run()
    except Exception:
        logger.exception("Fatal error in dispatch simulator")
        print("A fatal error occurred. See the log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
