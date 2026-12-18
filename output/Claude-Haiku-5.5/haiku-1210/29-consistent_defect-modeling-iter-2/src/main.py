"""Entry point of the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [config.json]
"""

import logging
import sys
from typing import List, Optional

from input_manager import InputManager
from system import init_system


def main(argv: Optional[List[str]] = None) -> int:
    """Initialize the system, optionally load a config file and start the CLI.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = sys.argv[1:] if argv is None else argv
    manager = init_system()

    if args:
        try:
            manager.load_config(args[0])
        except (OSError, ValueError) as exc:
            print(f"Could not load configuration '{args[0]}': {exc}. "
                  "Using default parameters.")

    InputManager(manager).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
