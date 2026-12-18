"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

If no configuration file is given, ``config.json`` in the project root is
used when present; otherwise built-in defaults apply.
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import persistence  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402

DEFAULT_CONFIG = os.path.join(os.path.dirname(SRC_DIR), "config.json")


def main(argv=None) -> int:
    """Run the command-line simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else list(argv)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = args[0] if args else DEFAULT_CONFIG

    system = init_system()
    persistence.load_config(config_path)
    display = DisplayManager(system)
    InputManager(system, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
