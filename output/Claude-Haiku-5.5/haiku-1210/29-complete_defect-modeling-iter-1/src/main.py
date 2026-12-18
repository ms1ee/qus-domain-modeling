"""Entry point for the food delivery dispatch simulator.

Usage::

    python src/main.py [--config config.json] [--log-file dispatch.log]
                       [--log-level INFO]
"""

import argparse
import logging
import os
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import init_system

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_LOG_PATH = "dispatch.log"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def configure_logging(log_path: str, level_name: str) -> None:
    """Configure file logging and warning-level console logging.

    Args:
        log_path: File that receives detailed log output.
        level_name: Minimum level written to the log file.
    """
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(getattr(logging, level_name, logging.INFO))
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError as exc:
        sys.stderr.write(f"warning: cannot open log file {log_path}: {exc}\n")
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.WARNING)
    console.setFormatter(formatter)
    root.addHandler(console)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Command-line food delivery dispatch simulator.")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH,
                        help="JSON configuration file (optional)")
    parser.add_argument("--log-file", default=DEFAULT_LOG_PATH,
                        help="log file path")
    parser.add_argument("--log-level", default="INFO", choices=LOG_LEVELS,
                        help="log file verbosity")
    args = parser.parse_args(argv)

    configure_logging(args.log_file, args.log_level)
    config_path = args.config if os.path.isfile(args.config) else None
    system = init_system(config_path)
    manager = InputManager(system, DisplayManager())
    try:
        manager.run()
    finally:
        logging.getLogger(__name__).info("simulator stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
