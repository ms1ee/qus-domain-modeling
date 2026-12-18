"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]
"""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system


def main(argv=None) -> int:
    """Initialise the system and run the interactive command loop.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = sys.argv[1:] if argv is None else list(argv)
    config_path = args[0] if args else None
    try:
        system = init_system(config_path)
    except Exception:
        logging.getLogger(__name__).exception("System initialisation failed")
        return 1
    manager = InputManager(system=system, display=DisplayManager())
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
