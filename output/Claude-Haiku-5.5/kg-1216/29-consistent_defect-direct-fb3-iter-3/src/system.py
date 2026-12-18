"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

# System parameters. These can be overridden by a JSON configuration file.
PARAMETERS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_fund_threshold": 300,
    "recruit_cost": 500,
}


def load_parameters(path: str) -> bool:
    """Override system parameters from a JSON configuration file.

    Args:
        path: Path to the JSON file. Either a flat object or an object with a
            "parameters" key is accepted.

    Returns:
        True if the file was read, False if it does not exist or is invalid.
    """
    if not os.path.exists(path):
        logger.warning("configuration file %s not found; using defaults", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s: %s", path, exc)
        return False
    source = data.get("parameters", data) if isinstance(data, dict) else {}
    for key in PARAMETERS:
        if key in source:
            try:
                PARAMETERS[key] = int(source[key])
            except (TypeError, ValueError):
                logger.error("invalid value for parameter %s", key)
    return True


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create the manager with a fresh OrderManager."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds")

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> List[Order]:
        """The full order history."""
        return globalvar.get_value("orders")

    @property
    def pending_orders(self) -> List[Order]:
        """Orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def shutdown(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("running", False)

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return riders whose state is idle."""
        return [r for r in self.riders if r.state == STATE_IDLE]

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def recruit_rider(self) -> Optional[Rider]:
        """Hire one rider if funds allow.

        The new Rider registers itself in the global rider list.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if self.funds < PARAMETERS["recruit_fund_threshold"]:
            logger.info("recruitment skipped: insufficient funds (%s)", self.funds)
            return None
        new_id = int(globalvar.get_value("rider_id_counter")) + 1
        globalvar.set_value("rider_id_counter", new_id)
        globalvar.set_value("funds", self.funds - PARAMETERS["recruit_cost"])
        rider = Rider(new_id)
        logger.info("recruited rider %s; funds now %s", new_id, self.funds)
        return rider

    def ensure_capacity(self) -> int:
        """Recruit riders while pending orders outnumber idle riders.

        Returns:
            Number of riders recruited during this call.
        """
        recruited = 0
        while len(self.pending_orders) > len(self.idle_riders()):
            if self.recruit_rider() is None:
                break
            recruited += 1
        return recruited

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def submit_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Dict[str, Any]:
        """Create an order, recruit if needed and dispatch it.

        Returns:
            Dictionary with keys "order", "new_rider_added" and "rider"
            (the rider assigned, or None if the order stays pending).
        """
        order = self.order_manager.create_order(res_x, res_y, cus_x, cus_y)
        new_rider = self.ensure_capacity() > 0
        self.order_manager.dispatch_pending()
        rider = self.get_rider(order.rider_id) if order.rider_id is not None else None
        return {"order": order, "new_rider_added": new_rider, "rider": rider}

    def step(self) -> None:
        """Advance the whole simulation by one tick.

        Each rider is moved independently. An exception in one rider is logged
        and that rider is resynchronised, so the rest of the system keeps running.
        """
        globalvar.set_value("tick", self.tick + 1)
        try:
            self.ensure_capacity()
            self.order_manager.dispatch_pending()
        except Exception:  # noqa: BLE001 - recovery must never stop the loop
            logger.exception("dispatch failed during tick %s", self.tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - per-rider error recovery
                logger.exception("rider %s failed during tick %s",
                                 rider.rider_id, self.tick)
                rider.special_case = False
                rider.resync_state()

    def check_consistency(self) -> List[str]:
        """Verify cross-module invariants and return any problems found.

        Returns:
            Human-readable problem descriptions; an empty list means healthy.
        """
        issues: List[str] = []
        rider_ids = {r.rider_id for r in self.riders}
        if len(rider_ids) != len(self.riders):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is in rider {rider.rider_id}'s list "
                        f"but is bound to rider {order.rider_id}")
        for order in self.orders:
            if order.status in ("assigned", "picked_up") and order.rider_id not in rider_ids:
                issues.append(f"order {order.id} is active but its rider does not exist")
        for order in self.pending_orders:
            if order.status != "pending":
                issues.append(f"order {order.id} in pending queue has status {order.status}")
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write parameters, riders, and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "parameters": dict(PARAMETERS),
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "tick": self.tick,
            "orders": [o.to_dict() for o in self.orders],
            "pending_order_ids": [o.id for o in self.pending_orders],
            "riders": [r.to_dict() for r in self.riders],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("state saved to %s", path)

    def load_state(self, path: str) -> None:
        """Restore the system from a file written by :meth:`save_state`.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the JSON content is malformed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        orders = [Order.from_dict(d) for d in data.get("orders", [])]
        by_id = {o.id: o for o in orders}
        riders = [Rider.from_dict(d, by_id) for d in data.get("riders", [])]
        pending = [by_id[i] for i in data.get("pending_order_ids", []) if i in by_id]
        globalvar.set_value("funds", int(data.get("funds", PARAMETERS["initial_funds"])))
        globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
        globalvar.set_value("tick", int(data.get("tick", 0)))
        globalvar.set_value("orders", orders)
        globalvar.set_value("pending_orders", pending)
        globalvar.set_value("riders", riders)
        logger.info("state loaded from %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and return a ready SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A SystemManager with funds 1000 (or the configured value), an empty
        rider list, rider ID counter 0, running state True and tick 0.
    """
    globalvar._init()
    Order.reset_id_counter()
    if config_path:
        load_parameters(config_path)
    globalvar.set_value("funds", PARAMETERS["initial_funds"])
    logger.info("system initialised with funds %s", PARAMETERS["initial_funds"])
    return SystemManager()
