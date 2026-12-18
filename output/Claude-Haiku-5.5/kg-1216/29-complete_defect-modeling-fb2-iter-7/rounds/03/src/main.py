"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py [--debug]``
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def setup_logging(debug: bool) -> None:
    """Configure application logging.

    Args:
        debug: When True, log at DEBUG level; otherwise WARNING.
    """
    level = logging.DEBUG if debug else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def save_state(path: str, state: dict) -> bool:
    """Persist the simulation state to a JSON file.

    Args:
        path: Destination file path.
        state: JSON-serialisable state dictionary.

    Returns:
        True on success, False if the file could not be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logging.getLogger("dispatch.main").error("Failed to save state: %s", exc)
        return False


def main(argv=None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)
    setup_logging(args.debug)

    system = init_system()
    from globalvar import get_value
    config = get_value("config") or {}

    display = DisplayManager()
    manager = InputManager(system, display)
    try:
        manager.run()
    finally:
        state_file = config.get("state_file")
        if state_file:
            if save_state(state_file, system.export_state()):
                print(f"State saved to {os.path.abspath(state_file)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
