"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--log-level LEVEL] [--log-file FILE]
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to sys.argv).

    Returns:
        The parsed argparse namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity (default: WARNING)",
    )
    parser.add_argument("--log-file", help="write logs to this file instead of stderr")
    return parser.parse_args(argv)


def configure_logging(level, log_file=None):
    """Configure the root logger.

    Args:
        level: Logging level name.
        log_file: Optional file path for log output.
    """
    handler_kwargs = {"level": getattr(logging, level)}
    if log_file:
        handler_kwargs["filename"] = log_file
        handler_kwargs["filemode"] = "a"
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        **handler_kwargs,
    )


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit status.
    """
    args = parse_args(argv)
    configure_logging(args.log_level, args.log_file)
    try:
        system = init_system(args.config)
        manager = InputManager(system, DisplayManager())
        manager.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
    except Exception:  # pylint: disable=broad-except
        logging.exception("Fatal error in dispatch simulator")
        print("A fatal error occurred. See the log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
