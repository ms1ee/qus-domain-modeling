"""Entry point for the food delivery order dispatch simulator.

Run with::

    python src/main.py [--config config.json] [--debug]
"""

import argparse
import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import config  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv (list | None): Arguments to parse (defaults to sys.argv).

    Returns:
        argparse.Namespace: Parsed options.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=config.CONFIG_FILE,
                        help="path to the JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser.parse_args(argv)


def main(argv=None):
    """Initialise the system and run the interactive command loop.

    Args:
        argv (list | None): Command-line arguments.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config.load_config(args.config)
    init_system()

    system = SystemManager()
    orders = OrderManager()
    display = DisplayManager()
    interface = InputManager(system, orders, display)
    try:
        interface.run()
    except Exception:  # pylint: disable=broad-except
        logger.exception("Fatal error in main loop")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
