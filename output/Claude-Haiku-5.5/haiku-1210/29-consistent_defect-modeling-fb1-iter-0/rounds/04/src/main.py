"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]
"""

import logging
import sys
from typing import Optional, Sequence

from config import load_config
from display import DisplayManager
from globalvar import set_value
from input_manager import InputManager
from system import init_system


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Load configuration, initialise the system and run the CLI.

    Args:
        argv: Command-line arguments (excluding the program name). Defaults
            to ``sys.argv[1:]``.

    Returns:
        Process exit status.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else None
    try:
        config = load_config(config_path)
    except (OSError, ValueError) as exc:
        print(f"Warning: could not load configuration ({exc}); using defaults.")
        config = load_config(None)
    set_value("config", config)

    system = init_system()
    InputManager(system, DisplayManager()).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
