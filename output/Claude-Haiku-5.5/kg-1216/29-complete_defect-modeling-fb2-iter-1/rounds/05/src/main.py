"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--debug]
"""

import argparse
import logging
import sys
from typing import List, Optional

from config import load_config
from display import DisplayManager
from input_manager import InputManager
from system import init_system


def setup_logging(config: dict, debug: bool) -> None:
    """Configure logging to a file (and stderr in debug mode).

    Args:
        config: Configuration dictionary with log_file and log_level.
        debug: Enable DEBUG output on stderr.
    """
    level = logging.DEBUG if debug else getattr(
        logging, str(config.get("log_level", "WARNING")).upper(), logging.WARNING
    )
    handlers: List[logging.Handler] = []
    try:
        handlers.append(logging.FileHandler(str(config["log_file"]), encoding="utf-8"))
    except OSError:
        handlers.append(logging.StreamHandler(sys.stderr))
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list; defaults to sys.argv.

    Returns:
        Parsed arguments.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="print debug logs to stderr")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive dispatch simulator.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    config = load_config(args.config)
    setup_logging(config, args.debug)
    system = init_system(config)
    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
