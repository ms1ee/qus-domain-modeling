"""Entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [config.json]``.
"""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import init_system  # noqa: E402


def _configure_logging():
    """Configure logging from the DELIVERY_SIM_LOG environment variable.

    Returns:
        None
    """
    level_name = os.environ.get("DELIVERY_SIM_LOG", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv=None):
    """Run the simulator.

    Args:
        argv (list[str] | None): Command-line arguments. The optional first
            argument is a configuration file path.

    Returns:
        int: Process exit code.
    """
    argv = sys.argv if argv is None else argv
    _configure_logging()
    config_path = argv[1] if len(argv) > 1 else None
    system = init_system(config_path)
    print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 map)")
    print(f"Funds: {system.funds}  Riders: {len(system.riders)}")
    InputManager().run(system, DisplayManager())
    return 0


if __name__ == "__main__":
    sys.exit(main())
