"""Entry point for the food delivery order dispatch simulator.

Usage:
    python src/main.py [--config path/to/config.json] [--log-level LEVEL]
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Optional

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Command-line food delivery dispatch simulator (8x8 grid)."
    )
    parser.add_argument("--config", help="JSON file that overrides system parameters")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity written to stderr (default: WARNING)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """Run the simulator.

    Returns:
        Process exit code (0 on normal exit).
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.config:
        try:
            config.load_config(args.config)
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load config ({exc}); using default parameters.",
                  file=sys.stderr)

    system = init_system()
    console = InputManager(system, OrderManager(), DisplayManager())
    try:
        console.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
