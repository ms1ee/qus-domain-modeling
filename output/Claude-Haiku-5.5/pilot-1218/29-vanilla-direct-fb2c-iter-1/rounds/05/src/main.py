"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--save-file state.json]
                       [--log-level WARNING]
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from input_manager import InputManager  # noqa: E402
from system import SystemManager, load_config  # noqa: E402

logger = logging.getLogger("dispatch")


def parse_args(argv=None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--save-file",
                        help="JSON file to write system state to on quit")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity (stderr)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        import readline  # noqa: F401  (enables line editing and history)
    except ImportError:
        pass

    overrides = {}
    if args.config:
        try:
            overrides = load_config(args.config)
        except (OSError, ValueError) as exc:
            logger.warning("Could not load config %s: %s; using defaults",
                           args.config, exc)
            overrides = {}

    system = SystemManager(overrides)
    interface = InputManager(system, save_path=args.save_file)
    try:
        interface.run()
    except Exception:
        logger.exception("Fatal error in main loop")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
