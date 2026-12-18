"""Entry point for the food delivery dispatch simulator.

Run with: python src/main.py
Optional files (relative to the project root):
  config.json        - overrides for system parameters
  data/state.json    - written on exit
  logs/dispatch.log  - debug and error log
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from input_manager import InputManager  # noqa: E402
from system import init_system, load_config_file_path  # noqa: E402

PROJECT_ROOT = os.path.dirname(_SRC_DIR)
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")
STATE_PATH = os.path.join(PROJECT_ROOT, "data", "state.json")
LOG_PATH = os.path.join(PROJECT_ROOT, "logs", "dispatch.log")


def setup_logging() -> None:
    """Configure file logging; fall back to stderr if the file is unavailable."""
    handlers: list = []
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        handlers.append(logging.FileHandler(LOG_PATH, encoding="utf-8"))
    except OSError:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Unused; present for future command-line options.

    Returns:
        Process exit code.
    """
    setup_logging()
    logger = logging.getLogger("main")
    system = init_system()
    if os.path.exists(CONFIG_PATH):
        if system.load_config(CONFIG_PATH):
            logger.info("Loaded configuration from %s", CONFIG_PATH)
    try:
        InputManager(system).run()
    finally:
        try:
            system.save_state(STATE_PATH)
            print(f"State saved to {STATE_PATH}")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            print(f"Warning: could not save state: {exc}")
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
