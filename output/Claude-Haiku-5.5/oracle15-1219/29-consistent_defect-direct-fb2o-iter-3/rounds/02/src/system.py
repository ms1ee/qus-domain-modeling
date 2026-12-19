"""System management: funds, rider recruitment, dispatch and persistence."""

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from globalvar import get_value, set_value
from order import OrderManager
from order_model import Order, manhattan_distance
from path_planner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
}


def init_system() -> None:
    """Reset all global variables to their startup defaults.

    Sets system funds to 1000, an empty rider list, rider id counter 0,
    the running flag to True, tick 0 and resets the order id sequence.

    Returns:
        None
    """
    globalvar._init()
    set_value("system_funds", 1000)
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("system_running", True)
    set_value("orders", [])
    set_value("tick", 0)
    Order.reset_id_sequence(1)
    logger.info("System initialised")


def load_config(path: str) -> Dict[str, int]:
    """Load system parameter overrides from a JSON file.

    Unknown keys and non-integer values are ignored. A missing or invalid
    file yields an empty dictionary so defaults are used.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of recognised overrides.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(raw, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return {}
    overrides: Dict[str, int] = {}
    for key in DEFAULT_CONFIG:
        value = raw.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            overrides[key] = value
    return overrides


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self, config: Optional[Dict[str, int]] = None):
        """Create the manager and apply configuration.

        Args:
            config: Optional parameter overrides (see DEFAULT_CONFIG).
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config:
            for key, value in config.items():
                if key in DEFAULT_CONFIG:
                    self.config[key] = value
        self.order_manager = OrderManager()
        self.planner = PathPlanner()
        set_value("system_funds", self.config["initial_funds"])

    # ----- funds and state -------------------------------------------------
    def get_funds(self) -> int:
        """Return the current system fund balance."""
        return get_value("system_funds", 0)

    def _add_funds(self, delta: int) -> None:
        set_value("system_funds", self.get_funds() + delta)

    def is_running(self) -> bool:
        """Return the main-loop control flag."""
        return bool(get_value("system_running", False))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        set_value("system_running", False)

    def current_tick(self) -> int:
        """Return the current simulated time."""
        return get_value("tick", 0)

    # ----- riders ----------------------------------------------------------
    def riders(self) -> List[Rider]:
        """Return the list of riders in service."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def count_idle_riders(self) -> int:
        """Return the number of riders that are idle and hold no orders."""
        return sum(1 for rider in self.riders() if rider.is_idle())

    def create_rider(self) -> Rider:
        """Recruit a new rider at its initial position and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        counter = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self.config["rider_speed"])
        rider.state = IDLE
        self.riders().append(rider)
        self._add_funds(-self.config["recruit_cost"])
        logger.info("Recruited rider %s; funds now %s", counter, self.get_funds())
        return rider

    # ----- dispatch --------------------------------------------------------
    def dispatch_pending(self) -> int:
        """Assign pending orders, recruiting riders when required.

        A rider is recruited while the number of pending orders exceeds the
        number of idle riders and funds are at least the recruitment
        threshold.

        Returns:
            The number of riders recruited during this call.
        """
        recruited = 0
        for order in self.order_manager.pending_orders():
            pending_count = len(self.order_manager.pending_orders())
            while (pending_count > self.count_idle_riders()
                   and self.get_funds() >= self.config["recruit_min_funds"]):
                self.create_rider()
                recruited += 1
            if self.order_manager.assign_order(order) is None:
                break
        return recruited

    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order, dispatch it and describe the result.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            Dictionary with keys ``order``, ``rider`` (Rider or None),
            ``new_rider`` (bool), ``route`` (list of points) and ``eta``
            (ticks or None).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self.dispatch_pending()
        rider = self.get_rider(order.rider_id) if order.rider_id is not None else None
        route = self.route_for(rider, order) if rider is not None else []
        eta = self.estimate_ticks(rider, order) if rider is not None else None
        return {
            "order": order,
            "rider": rider,
            "new_rider": recruited > 0,
            "route": route,
            "eta": eta,
        }

    def estimate_ticks(self, rider: Rider, order: Order) -> int:
        """Estimate ticks for a rider to pick up and deliver an order."""
        total = manhattan_distance(rider.position, order.res_pos) + order.distance
        return math.ceil(total / rider.speed) if rider.speed > 0 else 0

    def route_for(self, rider: Rider, order: Order) -> List[tuple]:
        """Return the planned route from the rider through restaurant to customer."""
        return self.planner.plan_route(rider.position, [order.res_pos, order.cus_pos])

    # ----- simulation ------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments the clock, dispatches any pending orders, then moves
        every rider. A rider that raises an exception is reset to idle so
        the rest of the system keeps running.

        Returns:
            None
        """
        set_value("tick", self.current_tick() + 1)
        if self.order_manager.pending_orders():
            self.dispatch_pending()
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Rider %s failed during move; resetting to idle", rider.rider_id)
                rider.state = IDLE
                rider.special_case = False

    # ----- persistence -----------------------------------------------------
    def save_state(self, path: str) -> None:
        """Save configuration, funds, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "system_funds": self.get_funds(),
            "rider_id_counter": get_value("rider_id_counter", 0),
            "tick": self.current_tick(),
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "total_distance": r.total_distance,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders()
            ],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path: str) -> None:
        """Restore state from a JSON file written by :meth:`save_state`.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is malformed.
        """
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            by_id = {o.id: o for o in orders}
            riders: List[Rider] = []
            for rd in data.get("riders", []):
                rider = Rider(rd["rider_id"], rd["x"], rd["y"], rd["speed"])
                rider.state = rd["state"]
                rider.special_case = rd.get("special_case", False)
                rider.total_distance = rd.get("total_distance", 0)
                rider.orders = [by_id[i] for i in rd.get("order_ids", []) if i in by_id]
                rider.log = list(rd.get("log", []))
                riders.append(rider)
            funds = int(data["system_funds"])
            counter = int(data.get("rider_id_counter", 0))
            tick = int(data.get("tick", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid state file {path}: {exc}") from exc

        set_value("orders", orders)
        set_value("riders", riders)
        set_value("system_funds", funds)
        set_value("rider_id_counter", counter)
        set_value("tick", tick)
        Order.reset_id_sequence(max((o.id for o in orders), default=0) + 1)
        logger.info("State loaded from %s", path)
