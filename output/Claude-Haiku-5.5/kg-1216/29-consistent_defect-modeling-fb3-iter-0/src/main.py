"""Entry point for the Food Delivery Order Dispatch simulator.

Run with ``python src/main.py``.
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system

LOG_FILE = "dispatch.log"


def _enable_history() -> None:
    """Enable arrow-key line history when the platform provides readline."""
    try:
        import readline  # noqa: F401  (imported for its side effects)
    except ImportError:
        pass


def main() -> int:
    """Initialise the system and run the interactive command loop.

    Returns:
        Process exit status.
    """
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _enable_history()
    init_system()
    system = SystemManager()
    display = DisplayManager(system)
    manager = InputManager(system, display)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
