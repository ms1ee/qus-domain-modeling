"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config path/to/config.json]
"""

from __future__ import annotations

import logging
import sys
from typing import List, Optional

from display_manager import DisplayManager
from input_manager import InputManager
from system import init_system


def main(argv: Optional[List[str]] = None) -> int:
    """Start the simulator.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system = init_system()

    if "--config" in args:
        index = args.index("--config")
        if index + 1 >= len(args):
            print("Error: --config requires a file path.")
            return 2
        try:
            system.load_config(args[index + 1])
        except (OSError, ValueError) as exc:
            print(f"Error: could not load configuration: {exc}")
            return 2

    display = DisplayManager(system)
    manager = InputManager(system, display)
    try:
        manager.run()
    except Exception:  # noqa: BLE001 - last-resort error reporting
        logging.getLogger(__name__).exception("Unexpected fatal error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
