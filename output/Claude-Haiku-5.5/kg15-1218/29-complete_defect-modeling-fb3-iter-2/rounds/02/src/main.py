"""Entry point for the Food Delivery Order Dispatch System CLI.

Run with:  python src/main.py [--config config.json] [--state dispatch_state.json]
"""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import DEFAULT_STATE_PATH, init_system

DEFAULT_CONFIG_PATH = "config.json"
LOG_PATH = "dispatch.log"


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="JSON configuration file")
    parser.add_argument("--state", default=DEFAULT_STATE_PATH, help="state file written on exit")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity (written to dispatch.log)",
    )
    return parser.parse_args(argv)


def configure_logging(level: str) -> None:
    """Send log output to a file so the interactive console stays clean.

    Args:
        level: Logging level name.
    """
    logging.basicConfig(
        filename=LOG_PATH,
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Initialise the system and start the interactive command loop.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    configure_logging(args.log_level)
    logger = logging.getLogger("dispatch.main")
    try:
        system = init_system()
        system.load_config(args.config)
        display = DisplayManager(system)
        cli = InputManager(system, display, state_path=args.state)
        cli.run()
    except Exception:  # noqa: BLE001 - report fatal errors gracefully
        logger.exception("Fatal error")
        print("A fatal error occurred. See dispatch.log for details.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
