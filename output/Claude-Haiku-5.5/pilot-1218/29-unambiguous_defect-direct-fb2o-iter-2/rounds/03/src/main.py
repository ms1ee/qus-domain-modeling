"""Entry point for the food delivery dispatch simulator.

Run from the project root with ``python -m src.main`` or directly with
``python src/main.py``.
"""

import argparse
import logging
import sys

try:
    from .system import init_system
    from .persistence import load_state
    from .input_manager import InputManager
except ImportError:  # pragma: no cover - executed when run as top-level module
    from system import init_system
    from persistence import load_state
    from input_manager import InputManager


def parse_arguments(argv=None):
    """Parse command-line options.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        The parsed argparse namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--load", metavar="FILE", help="load a saved state file at startup")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Initialise the system and run the interactive loop.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    init_system()
    if args.load:
        try:
            summary = load_state(args.load)
            print(f"Loaded {summary['riders']} rider(s) and {summary['orders']} order(s).")
        except (OSError, ValueError) as exc:
            print(f"Could not load state: {exc}. Starting fresh.")
            init_system()
    InputManager().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
