"""System initialisation, funds management, rider recruitment and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

try:
    from . import globalvar
    from .order import OrderManager
    from .order_model import STATUS_COMPLETED
    from .path_planner import MAP_SIZE
    from .rider import STATE_IDLE, STATE_NAMES, Rider
except ImportError:  # executed as a top-level module (src/ on sys.path)
    import globalvar
    from order import OrderManager
    from order_model import STATUS_COMPLETED
    from path_planner import MAP_SIZE
    from rider import STATE_IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)

PARAMS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    # Speed of recruited riders (PRD section 2.1: 10 units/tick).
    "rider_speed": 10,
}


def load_config(path: str) -> None:
    """Load system parameter overrides from a JSON configuration file.

    Only keys present in ``PARAMS`` are applied; unknown keys are ignored
    with a warning.

    Args:
        path: Path to a JSON file containing a JSON object.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if key not in PARAMS:
            logger.warning("ignoring unknown configuration key %r", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"configuration value for {key!r} must be an integer")
        minimum = 1 if key == "rider_speed" else 0
        if value < minimum:
            raise ValueError(f"configuration value for {key!r} must be >= {minimum}")
        PARAMS[key] = value


class SystemManager:
    """Core manager for funds, the rider list and the simulation clock.

    Attributes:
        order_manager: OrderManager handling orders and assignment.
    """

    def __init__(self) -> None:
        """Set the initial system state (funds, riders, counters, clock)."""
        globalvar.set_value("funds", PARAMS["initial_funds"])
        globalvar.set_value("riders", [])
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("running", True)
        globalvar.set_value("tick", 0)
        self.order_manager = OrderManager(self)

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("running", False)

    def idle_count(self) -> int:
        """Return the number of riders with no active orders."""
        return sum(1 for rider in self.riders if rider.state == STATE_IDLE)

    def create_rider(self) -> Rider:
        """Create a new recruited rider with an auto-incremented ID at (400, 400).

        Returns:
            The newly created Rider, already added to the rider list.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=PARAMS["rider_speed"])
        self.riders.append(rider)
        logger.info("rider %d created", counter)
        return rider

    def try_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit one rider if funds allow and demand exceeds idle capacity.

        Trigger: funds >= recruit threshold and pending orders > idle riders.
        Cost: ``recruit_cost`` deducted from funds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < PARAMS["recruit_threshold"]:
            return None
        if pending_count <= self.idle_count():
            return None
        globalvar.set_value("funds", self.funds - PARAMS["recruit_cost"])
        return self.create_rider()

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Every rider moves once, then pending orders are dispatched.
        """
        if not self.running:
            return
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()
        self.order_manager.process_pending()

    def check_consistency(self) -> List[str]:
        """Check the system state and repair simple inconsistencies.

        Returns:
            Human-readable descriptions of issues found (empty if none).
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        rider_ids = {rider.rider_id for rider in self.riders}
        for rider in self.riders:
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider #{rider.rider_id} out of map bounds; clamped")
                rider.x = min(max(rider.x, 0), MAP_SIZE)
                rider.y = min(max(rider.y, 0), MAP_SIZE)
            if rider.state not in STATE_NAMES:
                issues.append(f"rider #{rider.rider_id} has invalid state; reset to idle")
                rider.state = STATE_IDLE
            has_active = bool(rider.active_orders())
            if has_active and rider.state == STATE_IDLE:
                issues.append(f"rider #{rider.rider_id} has active orders but is idle; resynced")
                rider.sync_orders()
            if not has_active and rider.state != STATE_IDLE:
                issues.append(f"rider #{rider.rider_id} has no active orders but is busy; reset to idle")
                rider.state = STATE_IDLE
                rider.path = []
        for order in self.order_manager.orders:
            if (
                order.status != STATUS_COMPLETED
                and order.rider_id is not None
                and order.rider_id not in rider_ids
            ):
                issues.append(f"order #{order.id} references unknown rider #{order.rider_id}")
        for issue in issues:
            logger.warning("consistency: %s", issue)
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of parameters, riders and orders."""
        return {
            "parameters": dict(PARAMS),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
            "pending_order_ids": [order.id for order in self.order_manager.pending],
        }

    def save(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional JSON configuration file overriding parameters.

    Returns:
        The initialised SystemManager.

    Raises:
        OSError: If the configuration file cannot be read.
        ValueError: If the configuration file is invalid.
    """
    globalvar._init()
    if config_path:
        load_config(config_path)
    return SystemManager()
