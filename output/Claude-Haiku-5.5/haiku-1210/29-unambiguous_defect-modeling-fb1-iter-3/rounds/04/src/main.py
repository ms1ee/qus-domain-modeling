"""Entry point for the Food Delivery Order Dispatch simulator (command line)."""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402

try:  # Enables arrow-key editing and history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Map: 8x8 grid, 800x800 units."
)


def parse_args(argv=None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed argument namespace with ``config`` and ``save`` attributes.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", default=None, help="Path to a JSON config file.")
    parser.add_argument(
        "--save", default=None, help="Path to write the final JSON system state on exit."
    )
    parser.add_argument(
        "--log-level", default="WARNING", help="Logging level (DEBUG, INFO, WARNING...)."
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system(args.config)
    manager = InputManager(system, DisplayManager())
    print(BANNER)
    while system.is_running:
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            system.shutdown()
            break
        output = manager.handle(line)
        if output:
            print(output)

    if args.save:
        try:
            system.save_state(args.save)
            print(f"State saved to {args.save}")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
