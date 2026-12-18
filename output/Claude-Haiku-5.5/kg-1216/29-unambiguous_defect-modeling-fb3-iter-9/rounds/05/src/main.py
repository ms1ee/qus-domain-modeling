"""Entry point for the food delivery dispatch command-line simulator.

Usage:
    python src/main.py [config.json]

The optional argument selects a JSON configuration file. Without it, the
configuration in ``src/config.json`` is used, or built-in defaults if that
file does not exist.
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from system import init_system  # noqa: E402


def _configure_logging() -> None:
    """Configure logging; the level can be set with DISPATCH_LOG_LEVEL."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
                        stream=sys.stderr)


def main(argv=None) -> int:
    """Run the interactive dispatch simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    _configure_logging()
    args = sys.argv[1:] if argv is None else list(argv)
    config_path = args[0] if args else None
    try:
        system = init_system(config_path)
    except (OSError, ValueError) as exc:
        print(f"Failed to initialise system: {exc}")
        return 1

    order_manager = OrderManager(system)
    display = DisplayManager()
    input_manager = InputManager(system, order_manager, display)
    try:
        input_manager.run()
    except Exception:  # noqa: BLE001 - last-resort guard
        logging.getLogger("dispatch").exception("Fatal error in main loop")
        return 1
    finally:
        try:
            system.save_state()
        except OSError as exc:
            print(f"Warning: could not save state on exit: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
