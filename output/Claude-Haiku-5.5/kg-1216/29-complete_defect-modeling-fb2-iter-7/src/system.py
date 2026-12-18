"""System manager: funds, rider lifecycle, simulation clock and persistence."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from config import DEFAULT_CONFIG, load_config
from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Owns the funds, the rider list, the order manager and the clock.

    Funds, rider ID counter, running state and tick are stored in the global
    variable store so that every module observes the same values.
    """

    def __init__(self) -> None:
        """Create the manager with a fresh OrderManager."""
        self.order_manager = OrderManager()
        self.last_assignments: List[Any] = []

    # ------------------------------------------------------------------
    # Global-backed properties
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(get_value("rider_id_counter", 0) or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(get_value("running_state", True))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        set_value("running_state", bool(value))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(get_value("tick", 0) or 0)

    @tick.setter
    def tick(self, value: int) -> None:
        set_value("tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    # ------------------------------------------------------------------
    # Configuration and funds
    # ------------------------------------------------------------------
    def get_config(self, key: str, default: Any = None) -> Any:
        """Return a configuration parameter, falling back to defaults."""
        config = get_value("config") or {}
        return config.get(key, DEFAULT_CONFIG.get(key, default))

    def add_funds(self, amount: int) -> int:
        """Add (or subtract, if negative) funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.
        """
        self.funds = self.funds + int(amount)
        return self.funds

    def recruit_rider_if_eligible(self) -> Optional[Rider]:
        """Recruit a new rider when funds reach the recruitment threshold.

        The recruitment cost is deducted from the funds, so one rider is
        recruited for each threshold crossing.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        threshold = int(self.get_config("recruit_threshold", 300))
        if self.funds >= threshold:
            cost = int(self.get_config("recruit_cost", threshold))
            self.funds = self.funds - cost
            rider = self.create_rider()
            logger.info("Recruited rider #%s (funds now %s)", rider.rider_id, self.funds)
            return rider
        return None

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a rider with an auto-incremented unique ID."""
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if removed, False if the rider is missing or still busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        if rider.orders or rider.state != STATE_IDLE:
            logger.warning("Rider #%s is busy and cannot be removed", rider_id)
            return False
        self.riders.remove(rider)
        return True

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick_once(self) -> List[Any]:
        """Advance the simulation by one tick.

        Every rider moves (avoiding waypoints held by moving riders), completed
        orders are recorded, and pending orders are dispatched.

        Returns:
            Orders delivered during this tick.
        """
        self.tick = self.tick + 1
        completed: List[Any] = []
        for rider in list(self.riders):
            occupied = {
                other.position for other in self.riders
                if other is not rider and other.state != STATE_IDLE
            }
            completed.extend(rider.move(occupied=occupied))
        self.order_manager.record_completions(completed)
        self.last_assignments = self.order_manager.dispatch_pending()
        return completed

    def stop(self) -> None:
        """Request the main loop to stop."""
        self.running_state = False

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if none)."""
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("Duplicate rider IDs detected")
        if ids and max(ids) > self.rider_id_counter:
            issues.append("Rider ID counter is behind existing riders")
        for rider in self.riders:
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"Rider #{rider.rider_id} is idle but holds orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"Rider #{rider.rider_id} is busy without orders")
        return issues

    def export_state(self) -> Dict[str, Any]:
        """Return the full simulation state as a JSON-serialisable dict."""
        return {
            "tick": self.tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "config": get_value("config") or {},
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }


def init_system() -> SystemManager:
    """Initialise global state, load configuration and create the system.

    Returns:
        A ready-to-use SystemManager.
    """
    _init()
    set_value("config", load_config())
    logger.info("System initialised")
    return SystemManager()
