"""System initialisation, resource management and simulation clock."""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from config import load_config, save_json
from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for funds, riders, orders and simulated time.

    Global values are stored through the globalvar module so that all modules
    share one state. Properties below read and write those values.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the manager and apply configuration values.

        Args:
            config: Optional configuration dictionary; loaded from the default
                file when omitted.
        """
        self.config = config if config is not None else load_config()
        set_value("funds", int(self.config["initial_funds"]))
        self.order_manager = OrderManager(self)

    # ------------------------------------------------------------------ #
    # Global state accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """System fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return get_value("riders")

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running", True))

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        set_value("simulated_time", int(value))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        set_value("is_running", False)

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def idle_rider_count(self) -> int:
        """Number of riders without active orders."""
        return sum(1 for rider in self.riders if rider.is_available())

    def can_recruit(self) -> bool:
        """True when funds meet the recruitment threshold."""
        return self.funds >= int(self.config["recruit_threshold"])

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider and charge the recruitment cost.

        Returns:
            The new Rider, or None if the funds are insufficient.
        """
        if not self.can_recruit():
            logger.warning("Recruitment refused: funds %s below threshold",
                           self.funds)
            return None
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.funds = self.funds - int(self.config["recruit_cost"])
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s",
                    rider.rider_id, self.funds)
        return rider

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------ #
    # Orders and simulation
    # ------------------------------------------------------------------ #
    def submit_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order and dispatch pending orders to riders.

        Returns:
            A dict with keys ``order``, ``rider`` (None if not assigned) and
            ``new_rider`` (True if a rider was recruited for this order).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        assignments = self.order_manager.dispatch_pending()
        for assigned_order, rider, created in assignments:
            if assigned_order is order:
                return {"order": order, "rider": rider, "new_rider": created}
        return {"order": order, "rider": None, "new_rider": False}

    def tick(self, count: int = 1) -> None:
        """Advance the simulation by ``count`` units of time.

        Each tick increments the simulated clock, moves every rider and
        records completed deliveries.
        """
        for _ in range(count):
            self.simulated_time = self.simulated_time + 1
            for rider in list(self.riders):
                rider.move()
            self.order_manager.sync_completed()
            self.order_manager.dispatch_pending()

    def check_consistency(self) -> List[str]:
        """Verify internal invariants and return a list of problems found."""
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        if ids and max(ids) > self.rider_id_counter:
            issues.append("rider ID counter is behind issued IDs")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state")
            if rider.state == 0 and rider.current_order is not None:
                issues.append(f"rider {rider.rider_id} idle with active order")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"rider {rider.rider_id} outside the map")
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "config": self.config,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file."""
        save_json(self.to_dict(), path)
        logger.info("State saved to %s", path)


def init_system(config: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global variables and return a ready SystemManager.

    Args:
        config: Optional configuration dictionary.

    Returns:
        The initialised SystemManager.
    """
    _init()
    return SystemManager(config)
