"""System management: funds, rider recruitment, dispatch and simulated time.

``init_system`` resets the global store and returns a ``SystemManager`` that
owns the main simulation operations.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_CREATED
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_PARAMS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_fund_threshold": 300,
    "recruit_cost": 500,
}


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global state and return the system manager.

    Args:
        config_path: Optional JSON file overriding system parameters. Only
            keys present in ``DEFAULT_PARAMS`` are applied.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    params: Dict[str, int] = dict(DEFAULT_PARAMS)
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            for key in DEFAULT_PARAMS:
                if key in data and isinstance(data[key], int):
                    params[key] = data[key]
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read config %s: %s", config_path, exc)
    globalvar.set_value("params", params)
    globalvar.set_value("funds", int(params["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    logger.info("System initialised with params %s", params)
    return SystemManager()


class SystemManager:
    """Coordinates funds, riders, orders and the simulation loop."""

    def __init__(self) -> None:
        """Create the manager bound to the global store."""
        self.order_manager = OrderManager()

    # ----- basic state accessors -------------------------------------------------
    @property
    def params(self) -> Dict[str, int]:
        """System parameter dictionary."""
        return globalvar.get_value("params", dict(DEFAULT_PARAMS))

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def idle_riders(self) -> List[Rider]:
        """Return riders with no active orders."""
        return [r for r in self.riders if r.is_idle()]

    # ----- rider management ------------------------------------------------------
    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if funds allow.

        Returns:
            The new Rider, or None when funds are below the threshold.
        """
        if self.funds < int(self.params["recruit_fund_threshold"]):
            return None
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        self.funds = self.funds - int(self.params["recruit_cost"])
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s", counter, self.funds)
        return rider

    def maybe_recruit(self) -> Optional[Rider]:
        """Recruit a rider when funds >= threshold and pending orders exceed idle riders."""
        pending = len(self.order_manager.pending_orders())
        if self.funds >= int(self.params["recruit_fund_threshold"]) and pending > len(
            self.idle_riders()
        ):
            return self.recruit_rider()
        return None

    def remove_rider(self, rider_id: int) -> None:
        """Remove an idle rider from the system.

        Raises:
            ValueError: If the rider does not exist or still has active orders.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.active_orders():
                    raise ValueError(f"Rider #{rider_id} still has active orders")
                self.riders.remove(rider)
                return
        raise ValueError(f"Rider #{rider_id} does not exist")

    # ----- dispatch and simulation -----------------------------------------------
    def dispatch(self) -> List[Dict[str, Any]]:
        """Assign pending orders to riders, recruiting when required.

        Returns:
            Assignment records with keys ``order``, ``rider`` and ``new_rider``.
        """
        records: List[Dict[str, Any]] = []
        while self.order_manager.pending_orders():
            order = self.order_manager.pending_orders()[0]
            recruited = self.maybe_recruit()
            rider = self.order_manager.assign_order(order)
            if rider is None:
                break
            records.append(
                {"order": order, "rider": rider, "new_rider": recruited is not None}
            )
        return records

    def submit_order(
        self, restaurant: Any, customer: Any
    ) -> Dict[str, Any]:
        """Create an order and dispatch it immediately if possible.

        Args:
            restaurant: ``(x, y)`` restaurant coordinates.
            customer: ``(x, y)`` customer coordinates.

        Returns:
            Dictionary with keys ``order``, ``rider`` (or None) and ``new_rider``.
        """
        order = self.order_manager.create_order(restaurant, customer)
        records = self.dispatch()
        for record in records:
            if record["order"] is order:
                return {
                    "order": order,
                    "rider": record["rider"],
                    "new_rider": record["new_rider"],
                }
        return {"order": order, "rider": None, "new_rider": False}

    def tick(self) -> List[Dict[str, Any]]:
        """Advance the simulation by one tick.

        Returns:
            Assignment records created during this tick.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        records = self.dispatch()
        for rider in list(self.riders):
            rider.move()
        return records

    def run_ticks(self, count: int) -> List[Dict[str, Any]]:
        """Advance the simulation by ``count`` ticks."""
        records: List[Dict[str, Any]] = []
        for _ in range(max(0, count)):
            records.extend(self.tick())
        return records

    def active_orders(self) -> List[Any]:
        """Return all orders that are not yet completed."""
        return self.order_manager.active_orders()

    def verify_state(self) -> List[str]:
        """Run consistency checks and return a list of problems found."""
        problems: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("Duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state == STATE_IDLE and any(
                o.status not in (STATUS_ASSIGNED, STATUS_COMPLETED)
                for o in rider.active_orders()
            ):
                problems.append(f"Rider #{rider.rider_id} is idle with in-progress orders")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                problems.append(f"Rider #{rider.rider_id} is outside the map")
        for order in self.order_manager.pending_orders():
            if order.status != STATUS_CREATED:
                problems.append(f"Pending order {order.id} has status {order.status}")
        return problems

    def to_dict(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "params": dict(self.params),
            "funds": self.funds,
            "tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }

    def save_state(self, path: str) -> None:
        """Persist the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
