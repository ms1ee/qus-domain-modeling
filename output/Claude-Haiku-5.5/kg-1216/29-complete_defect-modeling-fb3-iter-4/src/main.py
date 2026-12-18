"""Entry point for the Food Delivery Order Dispatch System simulator."""

import argparse
import logging
import sys

import config
import system
from display import DisplayManager
from input_manager import InputManager

try:  # enables arrow-key history on platforms that support readline
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    pass


def main(argv=None) -> int:
    """Parse arguments, initialise the system and run the command loop.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config.load_config(args.config)

    manager = system.init_system()
    display = DisplayManager(manager)
    interface = InputManager(manager, display)
    try:
        interface.run()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
