"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config PATH] [--save PATH] [--debug]
"""

import argparse
import logging
import sys

from config import load_config
from input_manager import InputManager
from system import init_system


def parse_arguments(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of argument strings.

    Returns:
        Parsed argparse namespace.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--save", help="path to write the final JSON snapshot")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the interactive simulator.

    Args:
        argv: Optional list of argument strings.

    Returns:
        Process exit code.
    """
    args = parse_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config(args.config)
    system = init_system(config)
    cli = InputManager(system)
    try:
        cli.run()
    except KeyboardInterrupt:
        print()
    finally:
        if args.save:
            try:
                system.save_state(args.save)
                print(f"State saved to {args.save}")
            except OSError as exc:
                print(f"Could not save state: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
