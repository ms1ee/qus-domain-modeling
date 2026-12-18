"""Entry point for the Food Delivery Order Dispatch System simulator.

Run with:  python src/main.py
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def configure_logging(level: int = logging.WARNING) -> None:
    """Configure console logging for debugging and diagnostics.

    Args:
        level: Minimum logging level emitted to stderr.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stderr,
    )


def main(argv=None) -> int:
    """Start the simulator and run the interactive command loop.

    Args:
        argv: Optional list of command-line arguments. ``--debug`` enables
            verbose logging.

    Returns:
        Process exit status.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    configure_logging(logging.DEBUG if "--debug" in args else logging.WARNING)
    try:
        system = init_system()
        display = DisplayManager()
        manager = InputManager(system, display)
        manager.run()
    except Exception:  # top-level safety net
        logging.getLogger(__name__).exception("Fatal error in dispatch simulator")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
