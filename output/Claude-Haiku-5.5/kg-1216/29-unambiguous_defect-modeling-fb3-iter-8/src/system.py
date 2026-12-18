"""System resource management: funds, riders, simulated time and state.

``SystemManager`` owns the simulation state. Its attributes are backed by
the global variable store so that every module observes the same values.
``init_system`` resets the store and creates the manager.
"""

import json
import logging
import random
from typing import Any, Dict, List, Optional

import globalvar
from config import load_config
from order import OrderManager
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, the rider fleet, the clock and order management.

    Attributes:
        config: Configuration dictionary in use.
        recruitment_cost: Funds deducted for each recruited rider.
        rider_speed: Speed given to newly recruited riders.
        max_riders: Upper bound on fleet size.
        order_manager: Manager for order creation and assignment.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the manager and initialize global state.

        Args:
            config: Configuration dictionary. When None, the configuration
                file is loaded (or defaults are used).
        """
        cfg = dict(load_config() if config is None else config)
        self.config = cfg
        self.recruitment_cost = int(cfg["recruitment_cost"])
        self.rider_speed = int(cfg["rider_speed"])
        self.max_riders = int(cfg["max_riders"])
        self.initial_riders = int(cfg["initial_riders"])

        globalvar.set_value("funds", int(cfg["initial_funds"]))
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("current_tick", 0)
        globalvar.set_value("riders", [])
        globalvar.set_value("orders", [])

        if cfg.get("random_seed") is not None:
            random.seed(cfg["random_seed"])

        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """System fund balance (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running"))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick") or 0)

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list stored in the global variable store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def add_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new Rider, or None if funds are insufficient or the fleet is
            already at its maximum size.
        """
        if len(self.riders) >= self.max_riders:
            logger.info("Recruitment skipped: fleet at maximum size")
            return None
        if self.funds < self.recruitment_cost:
            logger.info("Recruitment skipped: insufficient funds")
            return None

        self.funds = self.funds - self.recruitment_cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter, speed=self.rider_speed)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def ensure_min_riders(self) -> None:
        """Recruit riders until the configured initial count is reached."""
        while len(self.riders) < self.initial_riders:
            if self.add_rider() is None:
                break

    def has_idle_rider(self) -> bool:
        """Return True if at least one rider is idle.

        Returns:
            True when an idle rider exists.
        """
        return any(rider.state == IDLE and not rider.orders
                    for rider in self.riders)

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Look up a rider by identifier.

        Args:
            rider_id: Identifier to search for.

        Returns:
            The matching Rider, or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the fleet.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.

        Raises:
            ValueError: If the rider does not exist or is busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"no rider with id {rider_id}")
        if rider.state != IDLE or rider.orders:
            raise ValueError(f"rider {rider_id} is busy and cannot be removed")
        self.riders.remove(rider)
        return True

    def tick(self, steps: int = 1) -> int:
        """Advance the simulation by one or more ticks.

        Each tick increments the clock and moves every rider. A failure in
        one rider is logged and that rider is recovered, so the rest of the
        simulation continues.

        Args:
            steps: Number of ticks to simulate (positive).

        Returns:
            The simulated time after the last tick.
        """
        for _ in range(max(1, int(steps))):
            self.current_tick = self.current_tick + 1
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recovery path
                    logger.exception("Error moving rider %d", rider.rider_id)
                    rider.recover()
        return self.current_tick

    def active_order_count(self) -> int:
        """Return the number of orders currently assigned to riders.

        Returns:
            Total active orders across all riders.
        """
        return sum(len(rider.orders) for rider in self.riders)

    def stop(self) -> None:
        """Request that the main loop terminates."""
        self.is_running = False

    def check_consistency(self) -> List[str]:
        """Verify internal state invariants.

        Returns:
            A list of human-readable problems. An empty list means the state
            is consistent.
        """
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider identifiers")
        if ids and self.rider_id_counter < max(ids):
            issues.append("rider id counter is behind existing riders")
        if len(self.riders) > self.max_riders:
            issues.append("fleet exceeds maximum size")

        known_orders = {order.id for order in self.order_manager.orders}
        for rider in self.riders:
            if rider.state not in STATE_NAMES:
                issues.append(f"rider {rider.rider_id} has invalid state")
            if not PathPlanner.is_road(rider.position):
                issues.append(f"rider {rider.rider_id} is off the road")
            if rider.state == IDLE and rider.path:
                issues.append(f"idle rider {rider.rider_id} has a route")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} not linked to rider "
                        f"{rider.rider_id}")
                if order.status == STATUS_COMPLETED:
                    issues.append(
                        f"completed order {order.id} still in rider list")
                if order.id not in known_orders:
                    issues.append(f"order {order.id} missing from history")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the system state to a JSON-compatible dictionary.

        Returns:
            Dictionary with parameters, riders and order history.
        """
        return {
            "current_tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "config": self.config,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in self.order_manager.orders],
        }

    def save(self, path: str) -> str:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def init_system(config: Optional[Dict[str, Any]] = None) -> None:
    """Initialize global state and create the system manager.

    Resets the global variable store, creates a SystemManager, stores it
    under the key ``"system"``, and recruits the initial riders.

    Args:
        config: Optional configuration dictionary. The configuration file is
            loaded when omitted.
    """
    globalvar._init()
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    manager.ensure_min_riders()
    logger.info("System initialized with %d rider(s)", len(manager.riders))
