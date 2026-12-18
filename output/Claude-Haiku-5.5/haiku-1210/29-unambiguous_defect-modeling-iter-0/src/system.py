"""Core system manager: funds, rider lifecycle, ticks and persistence."""

import copy
import json
import logging

import globalvar
from config import DEFAULT_CONFIG, load_config
from grid_map import GridMap
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"


class SystemManager:
    """Owns funds, riders, orders, the map and the simulation clock.

    Attributes:
        config (dict): Effective configuration parameters.
        funds (int): Current system balance; may be negative.
        rider_id_counter (int): Last issued rider identifier.
        is_running (bool): Controls the main loop.
        recruitment_cost (int): Funds deducted per recruited rider.
        tick (int): Current simulated time.
        grid_map (GridMap): The street grid.
        planner (PathPlanner): Route planner over the grid.
        order_manager (OrderManager): Order bookkeeping.
    """

    def __init__(self, config=None):
        """Create the system and install global state.

        Args:
            config (dict | None): Configuration; defaults are used if None.
        """
        self.config = copy.deepcopy(config if config is not None else DEFAULT_CONFIG)
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.recruitment_cost = int(self.config["recruitment_cost"])
        self.tick = 0
        self.grid_map = GridMap()
        self.planner = PathPlanner(self.grid_map)
        self.order_manager = OrderManager()
        globalvar.set_value("riders", [])
        globalvar.set_value("tick", 0)
        globalvar.set_value("config", self.config)

    @property
    def riders(self):
        """list[Rider]: The live rider list stored in the global store."""
        return globalvar.get_value("riders")

    def get_rider(self, rider_id):
        """Look up a rider by identifier.

        Args:
            rider_id (int): Identifier to find.

        Returns:
            Rider | None: The matching rider or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self):
        """Check whether a new rider can be afforded and is within capacity.

        Returns:
            bool: True if recruitment is allowed.
        """
        max_riders = int(self.config.get("max_riders", 20))
        return len(self.riders) < max_riders and self.funds >= self.recruitment_cost

    def recruit_rider(self):
        """Recruit a new rider and deduct the recruitment cost.

        Returns:
            Rider | None: The new rider, or None if recruitment is not allowed.
        """
        if not self.can_recruit():
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def remove_rider(self, rider_id):
        """Dismiss an idle rider with no assigned orders.

        Args:
            rider_id (int): Identifier of the rider to remove.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def assign_order(self, order):
        """Dispatch an order through the order manager.

        Args:
            order (Order): The order to dispatch.

        Returns:
            tuple[Rider | None, bool]: Assigned rider and whether one was recruited.
        """
        return self.order_manager.assign_order(order, self)

    def step(self):
        """Advance the simulation by one tick.

        Riders move in ascending identifier order, then completed orders are
        settled (delivery fees credited).

        Returns:
            int: The new tick value.
        """
        self.tick += 1
        globalvar.set_value("tick", self.tick)
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            try:
                rider.move()
            except Exception:  # Error recovery: keep the simulation running.
                logger.exception("Rider %d failed to move; resetting", rider.rider_id)
                rider.state = 0
                rider.path = []
        self._settle_orders()
        return self.tick

    def _settle_orders(self):
        """Credit the delivery fee for each newly completed order.

        Returns:
            None
        """
        fee = int(self.config.get("delivery_fee", 60))
        for order in self.order_manager.order_list:
            if order.is_completed and not order.settled:
                order.settled = True
                self.funds += fee

    def status_snapshot(self):
        """Build a snapshot of the current system state.

        Returns:
            dict: Funds, tick, and per-rider information.
        """
        return {
            "funds": self.funds,
            "tick": self.tick,
            "rider_count": len(self.riders),
            "riders": [r.to_dict() for r in self.riders],
        }

    def stop(self):
        """Request the main loop to terminate.

        Returns:
            None
        """
        self.is_running = False

    def export_state(self, path):
        """Persist configuration, riders and order history as JSON.

        Args:
            path (str): Destination file path.

        Returns:
            None

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.order_list],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State exported to %s", path)


def init_system(config_path=CONFIG_FILE):
    """Initialize global state and create the system manager.

    Args:
        config_path (str): Optional JSON configuration file path.

    Returns:
        SystemManager: The initialized system.
    """
    globalvar._init()
    config = load_config(config_path)
    return SystemManager(config)
