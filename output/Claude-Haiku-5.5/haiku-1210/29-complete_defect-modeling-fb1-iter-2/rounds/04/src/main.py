"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config_file.json]
"""

from __future__ import annotations

import logging
import sys
from typing import List, Optional

from config import DEFAULT_CONFIG_PATH, load_config
from input_manager import InputManager
from system import init_system


def configure_logging() -> None:
    """Send log output to stderr at WARNING level by default."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the dispatch simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit status.
    """
    args = sys.argv[1:] if argv is None else list(argv)
    config_path = args[0] if args else DEFAULT_CONFIG_PATH
    configure_logging()
    load_config(config_path)
    system = init_system()
    shell = InputManager(system)
    try:
        shell.run()
    except KeyboardInterrupt:
        print("\nInterrupted; saving state.")
        system.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
