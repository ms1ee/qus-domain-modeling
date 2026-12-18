"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--save state.json]
                       [--log-file dispatch.log] [--log-level WARNING]
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Optional

import persistence
from display import DisplayManager
from input_manager import InputManager
from system import init_system


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="config.json",
                        help="JSON file with system parameter overrides")
    parser.add_argument("--save", default=None,
                        help="Write riders and order history to this JSON file on exit")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="Log file path (keeps the console clean)")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """Run the interactive simulator.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
        filemode="a",
    )
    logger = logging.getLogger("main")

    config = persistence.load_config(args.config)
    system = init_system(config)
    display = DisplayManager(system)
    manager = InputManager(system, display)
    logger.info("Simulator started with overrides %s", config)

    try:
        manager.run()
    except KeyboardInterrupt:
        print()
    except Exception:  # noqa: BLE001 - last-resort error handling
        logger.exception("Fatal error in main loop")
        print("A fatal error occurred. See the log file for details.")
        return 1
    finally:
        if args.save:
            persistence.save_state(system, args.save)
        logger.info("Simulator stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
