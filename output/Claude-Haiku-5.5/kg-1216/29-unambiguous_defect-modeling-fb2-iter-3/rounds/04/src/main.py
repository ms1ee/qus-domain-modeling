"""Entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. Each iteration of the main loop is one
simulated tick when the user enters an empty line (or uses ``tick n``).
"""

import logging
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch")

WELCOME_TEXT = """Food Delivery Order Dispatch System
Type 'help' for commands. Press Enter on an empty line to advance one tick."""


def setup_logging():
    """Configure file-based logging so the console stays clean."""
    level = getattr(logging, str(config.LOG_LEVEL).upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        filename=config.LOG_FILE,
        filemode="a",
        encoding="utf-8",
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main():
    """Run the interactive simulation loop.

    Returns:
        int: Process exit code.
    """
    config.load_config(config.CONFIG_FILE)
    setup_logging()
    try:
        import readline  # noqa: F401  (enables arrow-key history on Unix)
    except ImportError:
        pass

    system = init_system()
    display = DisplayManager(system)
    manager = InputManager(system, display)

    print(WELCOME_TEXT)
    while system.is_running:
        try:
            line = input(f"[tick {system.tick}] > ")
        except (EOFError, KeyboardInterrupt):
            print()
            system.stop()
            break
        try:
            output = manager.handle(line)
        except Exception:  # keep the loop alive on unexpected errors
            logger.exception("Unexpected error while handling input")
            output = "Unexpected internal error; state preserved. See log."
        if output:
            print(output)
    print("Simulation ended.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
