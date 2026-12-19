"""Entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config FILE] [--debug] [--log-file FILE]``.
"""

import argparse
import logging
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import persistence  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import DEFAULT_STATE_FILE, InputManager  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

DEFAULT_CONFIG_FILE = "dispatch_config.json"


def parse_args(argv):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=DEFAULT_CONFIG_FILE,
                        help="JSON file with system parameters")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    parser.add_argument("--log-file", default=None,
                        help="write logs to this file instead of stderr")
    return parser.parse_args(argv)


def configure_logging(debug, log_file):
    """Configure the root logger."""
    level = logging.DEBUG if debug else logging.WARNING
    if log_file:
        handler = logging.FileHandler(log_file, encoding="utf-8")
    else:
        handler = logging.StreamHandler(sys.stderr)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[handler])


def main(argv=None):
    """Run the simulator and return a process exit code."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    configure_logging(args.debug, args.log_file)

    system = init_system()
    persistence.load_config(args.config)
    logger.info("Dispatch simulator started")

    try:
        InputManager(system, DisplayManager(),
                     state_path=DEFAULT_STATE_FILE).run()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
    except Exception:
        logger.exception("Fatal error in simulator")
        print("Fatal error. See log for details.")
        return 1
    logger.info("Dispatch simulator stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
