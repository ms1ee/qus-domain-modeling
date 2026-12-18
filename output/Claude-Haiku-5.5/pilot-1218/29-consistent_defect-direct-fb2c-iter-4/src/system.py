"""System-level state management: funds, rider pool, tick loop and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

# System parameters; may be overridden by a JSON configuration file.
CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


def init_system() -> "SystemManager":
    """Initialize global variables and return a ``SystemManager``.

    Sets system funds, empty rider list, rider ID counter, running state,
    simulated tick and empty order list.

    Returns:
        A ``SystemManager`` bound to the initialized global state.
    """
    globalvar._init()
    globalvar.set_value("funds", CONFIG["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialized with funds=%d", CONFIG["initial_funds"])
    return SystemManager()


def load_config(path: str) -> bool:
    """Load system parameters from a JSON file.

    Only known integer keys in ``CONFIG`` are applied.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read and applied, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return False
    for key in CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            CONFIG[key] = value
    return True


class SystemManager:
    """Facade over the global system state (funds, riders, orders, tick)."""

    # ----- state accessors -------------------------------------------------

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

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
    def orders(self) -> List[Order]:
        """All orders created so far, including completed ones."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    # ----- rider management ------------------------------------------------

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def idle_rider_count(self) -> int:
        """Count riders that are idle and have no active orders."""
        return sum(1 for r in self.riders
                   if r.state == IDLE and not r.active_orders())

    def pending_order_count(self) -> int:
        """Count orders not yet assigned to any rider."""
        return sum(1 for o in self.orders if o.status == "pending")

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Creating a ``Rider`` registers it in the global rider list.

        Returns:
            The newly created ``Rider``.
        """
        counter = int(globalvar.get_value("rider_counter", 0) or 0) + 1
        globalvar.set_value("rider_counter", counter)
        rider = Rider(counter)
        self.funds = self.funds - CONFIG["recruit_cost"]
        logger.info("Recruited rider R%d; funds now %d", counter, self.funds)
        return rider

    def maybe_recruit(self, pending_orders: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Args:
            pending_orders: Number of orders waiting for a rider.

        Returns:
            The new rider if one was recruited, otherwise None.
        """
        if (self.funds >= CONFIG["recruit_threshold"]
                and pending_orders > self.idle_rider_count()):
            return self.recruit_rider()
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove a rider that has no active orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if removed, False if the rider does not exist.

        Raises:
            ValueError: If the rider still has active orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        if rider.active_orders():
            raise ValueError(f"rider R{rider_id} still has active orders")
        self.riders.remove(rider)
        logger.info("Removed rider R%d", rider_id)
        return True

    # ----- simulation ------------------------------------------------------

    def advance_tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Order: increment tick, dispatch pending orders, then move every rider
        one step. Exceptions in a single rider are logged and recovered
        without stopping the whole simulation.

        Returns:
            Orders completed during this tick.
        """
        from order import dispatch_pending_orders  # local import avoids cycle

        new_tick = self.tick + 1
        globalvar.set_value("tick", new_tick)
        try:
            dispatch_pending_orders(self)
        except Exception:  # pragma: no cover - defensive recovery
            logger.exception("Dispatch failed at tick %d", new_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider R%d failed at tick %d",
                                 rider.rider_id, new_tick)
                rider.reset_after_error()
        return [o for o in self.orders if o.completed_tick == new_tick]

    # ----- persistence -----------------------------------------------------

    def save_state(self, path: str) -> None:
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "config": dict(CONFIG),
            "funds": self.funds,
            "tick": self.tick,
            "rider_counter": globalvar.get_value("rider_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path: str) -> None:
        """Restore riders, orders and counters from a JSON file.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is invalid.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON: {exc}") from exc
        try:
            orders = [Order.from_dict(item) for item in data.get("orders", [])]
            by_id = {o.id: o for o in orders}
            globalvar.set_value("riders", [])
            riders: List[Rider] = []
            for item in data.get("riders", []):
                rider = Rider(int(item["rider_id"]))
                rider.x = int(item["x"])
                rider.y = int(item["y"])
                rider.speed = int(item.get("speed", rider.speed))
                rider.state = int(item["state"])
                rider.special_case = bool(item.get("special_case", False))
                rider.orders = [by_id[i] for i in item.get("order_ids", [])
                                if i in by_id]
                rider.log = list(item.get("log", []))
                riders.append(rider)
            funds = int(data["funds"])
            tick = int(data["tick"])
            rider_counter = int(data["rider_counter"])
            order_counter = int(data["order_counter"])
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise ValueError(f"malformed state file: {exc}") from exc

        globalvar.set_value("funds", funds)
        globalvar.set_value("tick", tick)
        globalvar.set_value("rider_counter", rider_counter)
        globalvar.set_value("order_counter", order_counter)
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders)
        logger.info("State loaded from %s", path)
