"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [--config config.json] [--log-file dispatch.log]
                       [--log-level WARNING]
"""

import argparse
import logging
import sys
from typing import Optional, Sequence

from app import DispatchApp
from system import init_system

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line options.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace with ``config``, ``log_file`` and ``log_level``.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters")
    parser.add_argument("--log-file", default=None,
                        help="write debug logs to this file")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity")
    return parser.parse_args(argv)


def configure_logging(level: str, log_file: Optional[str]) -> None:
    """Configure the root logger.

    Args:
        level: Logging level name.
        log_file: Optional file to receive log output; stderr otherwise.
    """
    handler: logging.Handler
    if log_file:
        handler = logging.FileHandler(log_file, encoding="utf-8")
    else:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level))


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the dispatch simulator.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    configure_logging(args.log_level, args.log_file)
    try:
        system = init_system(args.config)
    except Exception:  # noqa: BLE001 - report startup failure cleanly
        logging.exception("System initialisation failed")
        print("Failed to initialise the system. See log for details.")
        return 1
    app = DispatchApp(system)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
