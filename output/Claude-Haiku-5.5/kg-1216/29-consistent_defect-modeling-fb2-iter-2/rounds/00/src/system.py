"""System manager: funds, rider pool, recruitment, ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_PENDING, Order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A dict containing every key in DEFAULT_CONFIG.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s; using defaults", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
    return config


def init_system(config_path: str = DEFAULT_CONFIG_PATH) -> "SystemManager":
    """Initialise global state and return a ready :class:`SystemManager`.

    Resets the global variables, loads configuration and sets the initial
    funds, empty rider list, rider ID counter at 0 and running state True.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        The initialised system manager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running_state", True)
    globalvar.set_value("current_tick", 0)
    logger.info("system initialised with funds %s", config["initial_funds"])
    return SystemManager(config)


class SystemManager:
    """Core coordinator of the dispatch simulation.

    Funds, riders, the rider ID counter, the running flag and the current tick
    live in the global store (see :mod:`globalvar`) and are exposed here as
    properties.

    Attributes:
        config: Active configuration parameters.
        order_manager: The :class:`OrderManager` handling all orders.
        path_planner: The :class:`PathPlanner` used for route estimates.
    """

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()

    # ----- global state accessors -------------------------------------
    @property
    def funds(self) -> int:
        """System fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of all riders."""
        return globalvar.get_value("riders")

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", False))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running_state", bool(value))

    @property
    def current_tick(self) -> int:
        """Number of ticks simulated so far."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    # ----- rider management -------------------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and have no active orders."""
        return [
            rider
            for rider in self.riders
            if rider.state == STATE_IDLE and not rider.active_orders()
        ]

    def should_recruit(self, pending_count: int) -> bool:
        """Decide whether a new rider must be recruited.

        Recruitment requires funds of at least ``recruit_threshold`` and more
        pending orders than idle riders.
        """
        threshold = self.config["recruit_threshold"]
        return self.funds >= threshold and pending_count > len(self.idle_riders())

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created :class:`Rider`.
        """
        new_id = self.rider_id_counter + 1
        self.rider_id_counter = new_id
        rider = Rider(new_id)
        self.riders.append(rider)
        self.funds = self.funds - self.config["recruit_cost"]
        logger.info("recruited rider %s; funds now %s", new_id, self.funds)
        return rider

    # ----- order flow -------------------------------------------------
    def _try_assign(self, order: Order) -> tuple:
        """Recruit if needed, then assign ``order`` to the best rider.

        Returns:
            A tuple ``(rider_or_none, new_rider_added)``.
        """
        pending_count = len(self.order_manager.pending_orders())
        new_rider = False
        if self.should_recruit(pending_count):
            self.recruit_rider()
            new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, new_rider
        self.order_manager.assign_order(order, rider)
        return rider, new_rider

    def submit_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order from raw coordinates and try to assign it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            A dict with keys ``order``, ``restaurant``, ``customer``,
            ``new_rider``, ``rider`` (or None) and ``rider_id`` (or None).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        rider, new_rider = self._try_assign(order)
        return {
            "order": order,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "new_rider": new_rider,
            "rider": rider,
            "rider_id": rider.rider_id if rider else None,
        }

    def retry_pending_orders(self) -> List[Order]:
        """Try to assign every pending order; return those newly assigned."""
        assigned: List[Order] = []
        for order in list(self.order_manager.pending_orders()):
            if order.status != STATUS_PENDING:
                continue
            rider, _ = self._try_assign(order)
            if rider is not None:
                assigned.append(order)
        return assigned

    # ----- time -------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Moves every rider, retries pending orders and runs a consistency check.
        A failure in one rider is logged and does not stop the others.
        """
        if not self.running_state:
            return
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("rider %s failed at tick %s", rider.rider_id, self.current_tick)
        self.retry_pending_orders()
        self.check_consistency()

    def run_ticks(self, count: int) -> None:
        """Advance the simulation by ``count`` ticks."""
        for _ in range(max(0, count)):
            self.tick()

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running_state = False

    # ----- consistency and recovery -----------------------------------
    def check_consistency(self) -> List[str]:
        """Validate and repair basic invariants of the system state.

        Repairs riders that are marked busy but have no active orders, and
        reports orders that point to unknown riders.

        Returns:
            A list of human-readable issue descriptions (empty when consistent).
        """
        issues: List[str] = []
        rider_ids = {rider.rider_id for rider in self.riders}
        if len(rider_ids) != len(self.riders):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.active_orders():
                issues.append(f"rider {rider.rider_id} was busy with no orders; reset to idle")
                rider.state = STATE_IDLE
                rider.special_case = False
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is listed under rider {rider.rider_id} but belongs to {order.rider_id}")
        for order in self.order_manager.orders:
            if order.status != STATUS_PENDING and order.rider_id not in rider_ids:
                issues.append(f"order {order.id} refers to unknown rider {order.rider_id}")
        for issue in issues:
            logger.warning("consistency: %s", issue)
        return issues

    # ----- persistence ------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dict."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("state saved to %s", path)
