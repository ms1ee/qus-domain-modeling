"""Entry point for the food delivery dispatch simulator."""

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

logger = logging.getLogger("dispatch")

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Use 'tick' to advance simulated time."
)


def main():
    """Run the interactive command loop.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        import readline  # noqa: F401
    except ImportError:
        pass

    system = init_system()
    manager = InputManager(system, OrderManager(), DisplayManager())
    print(BANNER)
    try:
        while system.is_running:
            try:
                line = input("dispatch> ")
            except EOFError:
                print()
                break
            try:
                output = manager.handle(line)
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception:
                logger.exception("Unexpected error for command %r", line)
                output = ("Internal error: the command failed; "
                          "system state has been checked and preserved.")
            if output:
                print(output)
            repaired = system.repair_state()
            if repaired:
                logger.warning("Repaired %d inconsistent state(s).",
                               repaired)
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
