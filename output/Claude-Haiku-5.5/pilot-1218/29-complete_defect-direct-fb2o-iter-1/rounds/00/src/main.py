"""Entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config path/to/config.json] [--debug]
                       [--log-file path]
"""

import argparse
import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system, load_config  # noqa: E402


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--log-file", help="Write log output to this file")
    return parser.parse_args(argv)


def setup_logging(debug=False, log_file=None):
    """Configure the root logger for console or file output."""
    level = logging.DEBUG if debug else logging.WARNING
    handlers = []
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    else:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def main(argv=None):
    """Run the interactive simulator.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.debug, args.log_file)
    config = load_config(args.config) if args.config else {}
    system = init_system(config)
    display = DisplayManager()
    interface = InputManager(system, display)
    try:
        interface.run()
    except Exception:  # last-resort recovery, logged for debugging
        logging.getLogger(__name__).exception("Fatal error in main loop")
        print("A fatal error occurred. See the log for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
