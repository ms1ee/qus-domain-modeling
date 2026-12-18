"""System management: funds, rider lifecycle, consistency and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from config import BASE_DIR, DEFAULT_CONFIG, load_config
from rider import IDLE, PICKING_UP, Rider

LOGGER = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders and global running state."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create a manager bound to a configuration dictionary."""
        self.config: Dict[str, Any] = dict(config or DEFAULT_CONFIG)

    # ------------------------------------------------------------------
    # Funds
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the fund balance.

        Returns:
            The new balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders")

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented id."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(
            counter,
            x=self.config["spawn_x"],
            y=self.config["spawn_y"],
            speed=self.config["rider_speed"],
        )
        self.riders.append(rider)
        LOGGER.info("Rider %d recruited", counter)
        return rider

    def try_recruit(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the recruitment threshold.

        The hiring cost is deducted from the funds when a rider is created.

        Returns:
            The new rider, or None if funds are below the threshold.
        """
        if self.funds < self.config["recruit_threshold"]:
            return None
        self.add_funds(-self.config["rider_hire_cost"])
        return self.create_rider()

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders.

        Raises:
            ValueError: If the rider is busy or does not exist.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"Rider #{rider_id} does not exist")
        if rider.orders or rider.state != IDLE:
            raise ValueError(f"Rider #{rider_id} is busy and cannot be removed")
        self.riders.remove(rider)
        return True

    # ------------------------------------------------------------------
    # Settlement and state
    # ------------------------------------------------------------------
    def settle_completed_orders(self) -> int:
        """Pay riders for newly completed orders.

        Returns:
            Number of orders settled in this call.
        """
        unsettled = globalvar.get_value("unsettled_orders")
        count = 0
        while unsettled:
            order = unsettled.pop(0)
            if not order.paid:
                order.paid = True
                self.add_funds(-self.config["rider_payout"])
                count += 1
        return count

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent system state.

        Returns:
            Human readable descriptions of the problems found and repaired.
        """
        issues: List[str] = []
        for rider in self.riders:
            active = [o for o in rider.orders if o.status != "completed"]
            if len(active) != len(rider.orders):
                issues.append(f"Rider #{rider.rider_id}: removed completed orders")
                rider.orders[:] = active
            if not rider.orders and rider.state != IDLE:
                issues.append(f"Rider #{rider.rider_id}: idle without orders, reset")
                rider.reset_to_idle()
            if rider.state in (PICKING_UP, 2) and rider.goal is None:
                issues.append(f"Rider #{rider.rider_id}: missing goal, reset")
                rider.reset_to_idle()
        pending = globalvar.get_value("pending_orders")
        stale = [o for o in pending if o.status != "pending"]
        for order in stale:
            issues.append(f"Order #{order.id}: stale pending entry removed")
            pending.remove(order)
        for issue in issues:
            LOGGER.warning(issue)
        return issues

    def is_running(self) -> bool:
        """Return the global running flag."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "tick": globalvar.get_value("tick", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders")],
            "pending_order_ids": [o.id for o in globalvar.get_value("pending_orders")],
            "config": self.config,
        }

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file. Defaults to the configured state file.

        Returns:
            The path that was written.
        """
        target = path or self.config["state_file"]
        if not os.path.isabs(target):
            target = os.path.join(os.getcwd(), target)
        tmp_path = target + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        os.replace(tmp_path, target)
        LOGGER.info("State saved to %s", target)
        return target


def init_system(config: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global state and return a ``SystemManager``.

    Sets the rider list to empty, the rider id counter to 0, the running
    state to True, funds to 0 and the simulated tick to 0.

    Args:
        config: Optional configuration; loaded from file when omitted.

    Returns:
        The initialised ``SystemManager``.
    """
    cfg = dict(config) if config else load_config()
    globalvar._init()
    globalvar.set_value("config", cfg)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("funds", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("unsettled_orders", [])
    globalvar.set_value("order_id_counter", 0)
    return SystemManager(cfg)
