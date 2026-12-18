"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [path/to/config.json]
"""

import logging
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import config  # noqa: E402
import system  # noqa: E402
from app import App  # noqa: E402


def setup_logging():
    """Configure file logging; fall back to warnings on stderr."""
    try:
        logging.basicConfig(
            filename=config.PARAMS["log_file"],
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list. The first element may be a path to a
            JSON configuration file.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else config.DEFAULT_CONFIG_PATH
    config.load_config(config_path)
    setup_logging()
    system.init_system()
    App().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
