"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--state FILE] [--fresh] [--no-save] [--debug]
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import persistence  # noqa: E402
import system as system_module  # noqa: E402
from config import DEFAULT_STATE_FILE  # noqa: E402
from input_manager import InputManager  # noqa: E402

logger = logging.getLogger("dispatch")


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator (8x8 grid)."
    )
    parser.add_argument(
        "--state",
        default=DEFAULT_STATE_FILE,
        help="JSON file used to load and save the simulation state.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore any existing state file and start a new simulation.",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not write the state file when exiting.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging output.",
    )
    return parser


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code (0 on success).
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    manager = system_module.init_system()

    if not args.fresh:
        try:
            if persistence.load_state(args.state):
                print(f"Loaded saved state from {args.state}.")
        except (OSError, ValueError) as exc:
            logger.warning("Could not load state: %s", exc)
            print(f"Could not load saved state ({exc}); starting fresh.")
            manager = system_module.init_system()

    ui = InputManager(manager)
    exit_code = 0
    try:
        ui.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
    finally:
        if not args.no_save:
            try:
                persistence.save_state(args.state)
                print(f"State saved to {args.state}.")
            except OSError as exc:
                logger.error("Failed to save state: %s", exc)
                print(f"Error: could not save state: {exc}")
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
