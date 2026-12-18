"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

If no configuration path is given and ``config.json`` exists in the working
directory, it is loaded automatically. Logs are written to ``dispatch.log``.
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402

LOG_FILE = "dispatch.log"
DEFAULT_CONFIG = "config.json"


def _setup_logging() -> None:
    """Configure file logging for debugging."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _enable_line_history() -> None:
    """Enable arrow-key line history where the readline module is available."""
    try:
        import readline  # noqa: F401
    except ImportError:
        pass


def main(argv=None) -> int:
    """Run the dispatch simulator.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    _setup_logging()
    _enable_line_history()
    if args:
        config_path = args[0]
    elif os.path.exists(DEFAULT_CONFIG):
        config_path = DEFAULT_CONFIG
    else:
        config_path = None
    system = init_system(config_path)
    input_manager = InputManager(system, DisplayManager())
    input_manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
