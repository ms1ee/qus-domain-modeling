"""Entry point for the food delivery dispatch simulator.

Run from the repository root with::

    python src/main.py [--config config.json] [--log-level INFO]
"""

import argparse
import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch.main")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        The parsed :class:`argparse.Namespace`.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator."
    )
    parser.add_argument(
        "--config", default=None, help="path to a JSON configuration file"
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity written to stderr",
    )
    return parser.parse_args(argv)


def configure_logging(level_name):
    """Configure root logging to write to stderr.

    Args:
        level_name: Name of the logging level, e.g. ``"INFO"``.
    """
    logging.basicConfig(
        level=getattr(logging, level_name),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code (0 on normal exit, 1 on startup failure).
    """
    args = parse_args(argv)
    configure_logging(args.log_level)
    try:
        system = init_system(args.config)
    except Exception:  # noqa: BLE001 - report any startup failure
        logger.exception("failed to initialise the system")
        return 1
    manager = InputManager(system, DisplayManager())
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
