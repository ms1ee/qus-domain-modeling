"""Entry point for the food delivery dispatch simulator.

Run from the project root with:
    python src/main.py [--config config.json] [--debug]
"""

import argparse
import logging
import sys

import system
from input_manager import InputManager

logger = logging.getLogger("main")


def main(argv=None) -> int:
    """Parse arguments, initialise the system and start the command loop.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    try:
        system.init_system(args.config or system.DEFAULT_CONFIG_PATH)
    except Exception:  # noqa: BLE001
        logger.exception("System initialisation failed")
        return 1

    manager = InputManager(system.get_system_manager(), system.get_order_manager())
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
