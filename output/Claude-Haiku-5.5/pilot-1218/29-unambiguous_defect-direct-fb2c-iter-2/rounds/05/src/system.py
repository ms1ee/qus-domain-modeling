"""System-level state management: funds, rider roster and simulated time."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

from globalvar import _init, get_value, set_value
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_FUNDS = 10000
DEFAULT_RECRUIT_COST = 500
DEFAULT_MAX_RIDERS = 12


def init_system() -> None:
    """Reset global state and set the default system parameters.

    Initialises: system funds, empty rider list, rider ID counter, running
    flag, simulated tick counter, order list and order ID counter.
    """
    _init()
    set_value("funds", DEFAULT_FUNDS)
    set_value("recruit_cost", DEFAULT_RECRUIT_COST)
    set_value("max_riders", DEFAULT_MAX_RIDERS)
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    set_value("orders", [])
    set_value("order_counter", 0)


class SystemManager:
    """Manages funds, the rider roster, the main loop flag and ticks."""

    def __init__(self) -> None:
        """Attach to the global state, initialising it if necessary."""
        if get_value("riders") is None:
            init_system()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    def _set_funds(self, amount: int) -> None:
        set_value("funds", int(amount))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should continue."""
        return bool(get_value("running", False))

    @property
    def tick(self) -> int:
        """Current simulated time in ticks."""
        return int(get_value("tick", 0))

    @property
    def recruit_cost(self) -> int:
        """Fixed cost deducted for each recruited rider."""
        return int(get_value("recruit_cost", DEFAULT_RECRUIT_COST))

    @property
    def max_riders(self) -> int:
        """Maximum number of riders the system can employ."""
        return int(get_value("max_riders", DEFAULT_MAX_RIDERS))

    # ------------------------------------------------------------------
    # Rider management (CRUD)
    # ------------------------------------------------------------------
    def can_recruit(self) -> bool:
        """Return True if funds and capacity allow recruiting a rider."""
        return self.funds >= self.recruit_cost and len(self.riders) < self.max_riders

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The new :class:`Rider`, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        new_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self._set_funds(self.funds - self.recruit_cost)
        logger.info("Recruited rider %d (funds now %d)", new_id, self.funds)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Dismiss an idle rider that has no assigned orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != IDLE:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    # ------------------------------------------------------------------
    # Main loop control
    # ------------------------------------------------------------------
    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        set_value("running", False)

    def advance_tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        Exceptions raised by an individual rider are logged and the rider is
        reset, so one failure does not stop the whole simulation.

        Returns:
            The new tick value.
        """
        set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %d failed at tick %d; resetting",
                                 rider.rider_id, self.tick)
                rider.recover()
        self.consistency_check()
        return self.tick

    def consistency_check(self) -> List[str]:
        """Verify and repair the rider/order state.

        Repairs performed:
            * Completed orders are removed from rider queues.
            * Riders with a non-idle state but no orders are reset to idle.
            * Order ``rider_id`` values are synchronised with their rider.

        Returns:
            Human-readable descriptions of the issues found and fixed.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            finished = [o for o in rider.orders if o.status == "completed"]
            if finished:
                rider.orders = [o for o in rider.orders if o.status != "completed"]
                issues.append(f"rider {rider.rider_id}: removed {len(finished)} completed order(s)")
            if not rider.orders and rider.state != IDLE:
                rider.recover()
                issues.append(f"rider {rider.rider_id}: reset to idle without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    order.rider_id = rider.rider_id
                    issues.append(f"order {order.id}: rider link repaired")
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def parameters(self) -> Dict[str, Any]:
        """Return the configurable system parameters."""
        return {
            "funds": self.funds,
            "recruit_cost": self.recruit_cost,
            "max_riders": self.max_riders,
        }

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        orders = get_value("orders", []) or []
        return {
            "parameters": self.parameters(),
            "tick": self.tick,
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.snapshot()
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("System state saved to %s", path)

    def load_parameters(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        Missing or invalid files are reported and ignored so that the
        built-in defaults remain in effect.

        Args:
            path: Configuration file path.

        Returns:
            True if the parameters were loaded.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            params = data.get("parameters", data)
            if "funds" in params:
                set_value("funds", int(params["funds"]))
            if "recruit_cost" in params:
                cost = int(params["recruit_cost"])
                if cost < 0:
                    raise ValueError("recruit_cost must be non-negative")
                set_value("recruit_cost", cost)
            if "max_riders" in params:
                limit = int(params["max_riders"])
                if limit < 1:
                    raise ValueError("max_riders must be at least 1")
                set_value("max_riders", limit)
            logger.info("Loaded configuration from %s", path)
            return True
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            logger.error("Failed to load configuration %s: %s", path, exc)
            return False
