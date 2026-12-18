"""Entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--log-level LEVEL] [--log-file FILE]
"""

import argparse
import logging
import sys
from typing import List, Optional

import config
from display import DisplayManager
from input_manager import InputManager
from system import init_system


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list; defaults to ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator."
    )
    parser.add_argument(
        "--config",
        default=config.CONFIG_PATH,
        help="JSON file with system parameters (optional).",
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: WARNING).",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        help="Optional file to write log output to.",
    )
    return parser.parse_args(argv)


def setup_logging(level: str, log_file: Optional[str] = None) -> None:
    """Configure root logging.

    Args:
        level: Logging level name.
        log_file: Optional log file path; logs go to stderr otherwise.
    """
    handlers = None
    if log_file:
        handlers = [logging.FileHandler(log_file, encoding="utf-8")]
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the dispatch simulator.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.log_level, args.log_file)
    config.load_params(args.config)
    system = init_system()
    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    except Exception:  # Last-resort recovery for unexpected failures.
        logging.getLogger(__name__).exception("Fatal error")
        return 1
    finally:
        system.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
