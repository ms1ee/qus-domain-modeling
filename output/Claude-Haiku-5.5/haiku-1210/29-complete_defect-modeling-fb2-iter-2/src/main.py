"""Entry point of the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [config.json]

The program initialises the system, then runs the command loop. Every
'tick' command advances the simulated clock by one unit of time, during
which riders move, assignments are made and recruitment is checked.
"""

from __future__ import annotations

import logging
import sys

from config import DEFAULT_CONFIG_PATH
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system

LOG_FILE = "dispatch.log"


def setup_logging() -> None:
    """Configure logging to a file, falling back to stderr warnings only."""
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    try:
        logging.basicConfig(filename=LOG_FILE, level=logging.INFO, format=fmt,
                            filemode="a")
    except OSError:
        logging.basicConfig(level=logging.WARNING, format=fmt)


def main(argv=None) -> int:
    """Run the simulator.

    Args:
        argv: Optional list of command-line arguments (excluding program name).

    Returns:
        Process exit code (0 on normal exit).
    """
    setup_logging()
    args = list(argv) if argv is not None else sys.argv[1:]
    config_path = args[0] if args else DEFAULT_CONFIG_PATH
    try:
        init_system(config_path)
        manager = InputManager(SystemManager(), OrderManager())
        manager.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")
    except Exception:
        logging.getLogger(__name__).exception("Fatal error")
        print("A fatal error occurred. See the log file for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
