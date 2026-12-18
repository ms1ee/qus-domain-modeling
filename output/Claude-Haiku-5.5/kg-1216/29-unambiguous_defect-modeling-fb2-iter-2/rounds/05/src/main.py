"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py [--config FILE] [--log-level LEVEL]``
"""

import argparse
import logging
import sys

import system as system_module
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import OrderManager

logger = logging.getLogger("dispatch")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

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
    parser.add_argument("--log-file", help="optional file to receive log output")
    return parser.parse_args(argv)


def setup_logging(level, log_file=None):
    """Configure the root logger for console (and optional file) output."""
    handlers = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None):
    """Run the interactive simulation loop.

    Each loop iteration reads one command. Empty input advances simulated
    time by one tick, as does the ``tick`` command.

    Returns:
        Process exit status (0 on normal exit).
    """
    args = parse_args(argv)
    setup_logging(args.log_level, args.log_file)

    try:
        system_manager = system_module.init_system(args.config)
    except Exception:
        logger.exception("System initialisation failed")
        print("Failed to initialise the system.")
        return 1

    order_manager = OrderManager()
    input_manager = InputManager(system_manager, order_manager, DisplayManager())

    print("Food Delivery Dispatch Simulator")
    print(f"Initial funds: {system_manager.funds}. Type 'help' for commands.")
    print(HELP_TEXT)

    while system_manager.running_state:
        try:
            line = input_manager.read_command()
        except (EOFError, KeyboardInterrupt):
            print()
            system_manager.stop()
            break
        try:
            input_manager.handle(line)
        except Exception:
            logger.exception("Unhandled error in main loop")
            print("An internal error occurred; the simulator continues running.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
