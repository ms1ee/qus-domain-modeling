"""Entry point for the Food Delivery Order Dispatch System simulator."""

import logging
import sys

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from persistence import load_config
from system import init_system

CONFIG_PATH = "config.json"


def apply_config(system, config):
    """Apply optional JSON overrides to the system manager.

    Args:
        system: SystemManager to update.
        config: Dictionary loaded from the configuration file.
    """
    if "initial_funds" in config:
        system.funds = int(config["initial_funds"])
    if "recruit_min_funds" in config:
        system.recruit_min_funds = int(config["recruit_min_funds"])
    if "recruit_cost" in config:
        system.recruit_cost = int(config["recruit_cost"])


def main():
    """Initialize the system and start the interactive command loop.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system()
        apply_config(system, load_config(CONFIG_PATH))
        order_manager = OrderManager()
        display = DisplayManager()
        planner = PathPlanner()
        input_manager = InputManager(system, order_manager, display, planner)
        input_manager.run()
    except Exception:  # last-resort recovery reporting
        logging.getLogger(__name__).exception("Fatal error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
