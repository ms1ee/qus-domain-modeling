"""Entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--log-level INFO]
"""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system, load_config


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity (default WARNING)")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Optional argument list (defaults to sys.argv).

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config(args.config) if args.config else None

    system = init_system(config)
    orders = OrderManager()
    display = DisplayManager()
    cli = InputManager(system, orders, display)

    try:
        cli.run()
    except KeyboardInterrupt:
        print()
    finally:
        system.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
