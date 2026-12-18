"""System manager: funds, rider recruitment, simulation clock and persistence.

Economy rules:
    * Placing an order adds ``order_fee`` to the system funds.
    * When funds reach ``recruit_threshold`` a new rider is hired and
      ``rider_hire_cost`` is deducted (funds may therefore become negative
      through other payments).
    * Each delivered order deducts ``delivery_pay`` from the funds.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

from globalvar import DEFAULT_PARAMS, get_value, set_value, _init
from grid_map import GridMap
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import IDLE, STATE_NAMES, Rider

logger = logging.getLogger("dispatch.system")

CONFIG_KEYS = tuple(DEFAULT_PARAMS)


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock.

    Attributes:
        funds: Current system funds (integer, may be negative).
        riders: List of active riders.
        rider_id_counter: Last issued rider identifier.
        running: Main loop control flag.
        current_tick: Simulated time in ticks.
        grid_map: The 8x8 grid.
        planner: Path planner used for route calculations.
        order_manager: Order creation, assignment and completion.
    """

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create the system with empty rider list and initial funds."""
        self.funds = int(get_value("initial_funds", 0))
        self.riders: List[Rider] = []
        set_value("riders", self.riders)
        self.rider_id_counter = 0
        self.running = True
        self.current_tick = 0
        set_value("current_tick", 0)
        self.grid_map = GridMap()
        self.planner = planner if planner is not None else PathPlanner(self.grid_map)
        self.order_manager = OrderManager(self.planner)

    def next_rider_id(self) -> int:
        """Increment and return the rider ID counter."""
        self.rider_id_counter += 1
        return self.rider_id_counter

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id``, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def spawn_rider(self, x: Optional[int] = None, y: Optional[int] = None) -> Rider:
        """Create a new idle rider and add it to the rider list.

        Args:
            x: Optional initial X coordinate; the Rider default is used if None.
            y: Optional initial Y coordinate; the Rider default is used if None.

        Returns:
            The created Rider.
        """
        rider_id = self.next_rider_id()
        if x is None or y is None:
            rider = Rider(rider_id)
        else:
            rider = Rider(rider_id, x=x, y=y)
        self.riders.append(rider)
        logger.info("rider %s recruited", rider.rider_id)
        return rider

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the funds and return the total."""
        self.funds += int(amount)
        return self.funds

    def check_recruitment(self) -> Optional[Rider]:
        """Hire a rider if funds have reached the recruitment threshold.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < int(get_value("recruit_threshold", 300)):
            return None
        self.funds -= int(get_value("rider_hire_cost", 300))
        return self.spawn_rider()

    def place_order(self, restaurant: Any, customer: Any) -> Dict[str, Any]:
        """Create an order from user input and try to dispatch it.

        Args:
            restaurant: ``(x, y)`` restaurant position in 0-800.
            customer: ``(x, y)`` customer position in 0-800.

        Returns:
            Dict with keys ``order``, ``rider`` (or None if still pending),
            ``new_rider`` (Rider hired during this call, or None).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(restaurant, customer)
        self.add_funds(int(get_value("order_fee", 200)))
        new_rider = self.check_recruitment()
        self.order_manager.assign_pending()
        rider = self.get_rider(order.rider_id) if order.rider_id is not None else None
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Moves every rider, settles newly delivered orders, checks recruitment
        and assigns pending orders. Exceptions raised by a rider are logged and
        the rider state is recovered instead of stopping the simulation.

        Returns:
            Orders delivered during this tick.
        """
        self.current_tick += 1
        set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation running
                logger.exception("error while moving rider %s", rider.rider_id)
                rider.recover_state()
        completed = self.order_manager.collect_completed()
        pay = int(get_value("delivery_pay", 40))
        for _ in completed:
            self.add_funds(-pay)
        self.check_recruitment()
        self.order_manager.assign_pending()
        return completed

    def check_consistency(self) -> List[str]:
        """Check internal state consistency.

        Returns:
            Human readable descriptions of any problems found (empty if none).
        """
        problems: List[str] = []
        seen_ids = set()
        max_orders = int(get_value("max_orders_per_rider", 3))
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                problems.append(f"rider {rider.rider_id} is idle but has orders")
            if rider.state != IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} is busy without orders")
            if len(rider.orders) > max_orders:
                problems.append(f"rider {rider.rider_id} exceeds order limit")
        for order in self.order_manager.active_orders():
            if order.rider_id is None:
                continue
            rider = self.get_rider(order.rider_id)
            if rider is None or order not in rider.orders:
                problems.append(f"order {order.id} is not held by rider {order.rider_id}")
        if self.rider_id_counter < len(self.riders):
            problems.append("rider id counter is behind the rider count")
        return problems

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "parameters": {key: get_value(key) for key in CONFIG_KEYS},
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)
        return path


def load_config(path: Optional[str]) -> bool:
    """Load system parameters from a JSON configuration file.

    The file may contain a ``"parameters"`` object or the parameters at the
    top level. Unknown keys are ignored.

    Args:
        path: Path to the JSON file. Missing files are ignored.

    Returns:
        True if the configuration was loaded, False otherwise.
    """
    if not path or not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        params = data.get("parameters", data) if isinstance(data, dict) else None
        if not isinstance(params, dict):
            raise ValueError("configuration must be a JSON object")
        for key in CONFIG_KEYS:
            if key in params:
                value = int(params[key])
                if value < 0:
                    raise ValueError(f"{key} must not be negative")
                set_value(key, value)
        logger.info("configuration loaded from %s", path)
        return True
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("could not load configuration %s: %s", path, exc)
        return False


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and create the system manager.

    Resets the global variable store, applies the optional configuration file
    and creates a SystemManager with an empty rider list.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    _init()
    load_config(config_path)
    system = SystemManager()
    set_value("system", system)
    return system
