"""Entry point for the food delivery order dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--log-file FILE]
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402
import display  # noqa: E402
import input_manager  # noqa: E402
import system  # noqa: E402

BANNER = """Food Delivery Order Dispatch System
Type 'help' for commands. Map: 800x800 units, 8x8 grid of 100x100 cells.
"""


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv (list[str] or None): Arguments; defaults to sys.argv.

    Returns:
        argparse.Namespace: Parsed options.
    """
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.
                                     RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=config.DEFAULT_CONFIG_FILE,
                        help="JSON file with system parameters")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="log file path")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the interactive dispatch simulator.

    Args:
        argv (list[str] or None): Command-line arguments.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    level = getattr(logging, str(args.log_level).upper(), logging.INFO)
    logging.basicConfig(
        filename=args.log_file,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    params = config.load_config(args.config)
    manager = system.init_system(params)
    display_manager = display.DisplayManager()
    commands = input_manager.InputManager(manager, display_manager)

    print(BANNER)
    print(f"Initial riders: {len(manager.riders)}, "
          f"funds: {manager.funds}")
    commands.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
