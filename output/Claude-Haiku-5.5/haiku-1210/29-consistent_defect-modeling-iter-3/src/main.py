"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--log-level WARNING]
                       [--log-file path]
"""

import argparse
import logging
import sys

import config
import system
from input_manager import InputManager


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of argument strings.

    Returns:
        The parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="path to JSON configuration file")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity")
    parser.add_argument("--log-file", default=None,
                        help="optional file to write log output to")
    return parser.parse_args(argv)


def main(argv=None):
    """Configure logging, initialise the system and run the command loop.

    Args:
        argv: Optional list of argument strings.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )
    config.load_settings(args.config)
    manager = system.init_system()
    InputManager(manager).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
