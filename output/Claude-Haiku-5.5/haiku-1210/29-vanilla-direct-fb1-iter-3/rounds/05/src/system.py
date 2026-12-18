"""System-level resource management: funds, riders, ticks and persistence."""

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional

import globalvar
from grid import RIDER_SPEED
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_min_funds": 300,
    "rider_speed": RIDER_SPEED,
}


def load_config_file(path: str) -> Dict[str, int]:
    """Load integer system parameters from a JSON file.

    Unknown keys and non-integer values are ignored with a warning.
    A missing or malformed file yields an empty dictionary.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary of valid overrides.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults", path)
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Config file %s must contain a JSON object", path)
        return {}
    overrides: Dict[str, int] = {}
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("Ignoring invalid value for %s: %r", key, value)
            continue
        overrides[key] = value
    return overrides


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Create the manager with merged default and override configuration.

        Args:
            config: Optional parameter overrides.
        """
        self.config: Dict[str, int] = {**DEFAULT_CONFIG, **(config or {})}
        self.orders = OrderManager()
        self.planner = PathPlanner()

    # ----------------------------------------------------------------- state
    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds") or 0)

    @property
    def riders(self) -> List[Rider]:
        """All riders currently managed by the system."""
        return list(globalvar.get_value("riders") or [])

    @property
    def current_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_time") or 0)

    def idle_riders(self) -> List[Rider]:
        """Return riders that have no state and no orders."""
        return [rider for rider in self.riders if rider.is_idle]

    def rider_by_id(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    # -------------------------------------------------------------- riders
    def _create_rider(self) -> Rider:
        """Create a rider, deduct the recruitment cost and register it."""
        new_id = int(globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        globalvar.get_value("riders").append(rider)
        globalvar.set_value("funds", self.funds - self.config["recruit_cost"])
        logger.info("Recruited rider %s", new_id)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            The list of newly recruited riders.
        """
        recruited: List[Rider] = []
        while (
            self.funds >= self.config["recruit_min_funds"]
            and len(self.orders.pending_orders()) > len(self.idle_riders())
        ):
            recruited.append(self._create_rider())
        return recruited

    # -------------------------------------------------------------- orders
    def submit_order(
        self, res_x: int, res_y: int, cus_x: int, cus_y: int
    ) -> Dict[str, Any]:
        """Create an order, recruit if necessary and assign it.

        Returns:
            A dictionary with keys: restaurant, customer, order_id,
            new_rider, rider_id, assigned, route, speed, eta_ticks.

        Raises:
            TypeError, ValueError: On invalid coordinates.
        """
        order = self.orders.create_order(res_x, res_y, cus_x, cus_y)
        recruited = self.recruit_if_needed()
        self.orders.assign_pending_orders()
        result: Dict[str, Any] = {
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "order_id": order.id,
            "new_rider": bool(recruited),
            "rider_id": order.rider_id,
            "assigned": order.rider_id is not None,
            "route": [],
            "speed": None,
            "eta_ticks": None,
        }
        if order.rider_id is not None:
            rider = self.rider_by_id(order.rider_id)
            if rider is not None:
                stops = [order.res_pos, order.cus_pos]
                waypoints = self.planner.plan_multi(rider.position, stops)
                length = self.planner.path_length(rider.position, waypoints)
                result["route"] = [rider.position] + waypoints
                result["speed"] = rider.speed
                result["eta_ticks"] = math.ceil(length / rider.speed) if rider.speed else None
        return result

    # ------------------------------------------------------------- clock
    def tick(self) -> None:
        """Advance the simulation by one tick."""
        globalvar.set_value("current_time", self.current_time + 1)
        self.recruit_if_needed()
        self.orders.assign_pending_orders()
        for rider in self.riders:
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider %s failed to move; resetting", rider.rider_id)
                rider._reset_to_idle()

    def run_ticks(self, count: int) -> int:
        """Run ``count`` ticks and return how many were executed."""
        executed = 0
        for _ in range(max(count, 0)):
            self.tick()
            executed += 1
        return executed

    # ------------------------------------------------------- consistency
    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if none)."""
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("Funds is not an integer")
        for rider in self.riders:
            if rider.state != 0 and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            if rider.state == 0 and any(o.status in ("picking_up", "delivering") for o in rider.orders):
                issues.append(f"Rider {rider.rider_id} is idle with active orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order {order.id} is listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
                if order.status == "completed":
                    issues.append(f"Completed order {order.id} still in rider {rider.rider_id}")
        return issues

    # ------------------------------------------------------- persistence
    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "current_time": self.current_time,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "config": self.config,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state_name,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders.all_orders()],
            "order_history": list(globalvar.get_value("order_history") or []),
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and return a configured SystemManager.

    Args:
        config_path: Optional JSON configuration file. Missing files are
            ignored and default parameters are used.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    overrides = load_config_file(config_path) if config_path and os.path.exists(config_path) else {}
    manager = SystemManager(overrides)
    globalvar.set_value("funds", manager.config["initial_funds"])
    globalvar.set_value("rider_speed", manager.config["rider_speed"])
    return manager
