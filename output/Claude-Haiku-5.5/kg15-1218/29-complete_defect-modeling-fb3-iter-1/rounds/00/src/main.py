"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [--config CONFIG.json] [--log-level LEVEL] [--log-file PATH]
"""

import argparse
import logging
import sys
from typing import List, Optional

import system
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file overriding system parameters")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity (default: WARNING)")
    parser.add_argument("--log-file", help="Optional file for log output")
    return parser.parse_args(argv)


def setup_logging(level: str, log_file: Optional[str]) -> None:
    """Configure root logging to stderr and optionally to a file."""
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the simulator.

    Returns:
        Process exit code (0 on normal exit, 1 on unrecoverable error).
    """
    args = parse_args(argv)
    setup_logging(args.log_level, args.log_file)
    logger = logging.getLogger("main")
    try:
        system.init_system(args.config)
        manager = InputManager(order_manager=OrderManager(), display=DisplayManager())
        manager.run()
    except KeyboardInterrupt:
        print()
        return 0
    except Exception:  # unrecoverable failure
        logger.exception("Fatal error in dispatch simulator")
        print("A fatal error occurred. See the log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
