"""System-level state: funds, rider recruitment, time ticks, consistency and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import ACTIVE_STATUSES, COMPLETED, GRID_SIZE, PENDING
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "rider_speed": 10,
    "initial_rider_x": 435,
    "initial_rider_y": 385,
    "max_ticks_per_run": 10000,
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored; invalid values are replaced by defaults.

    Args:
        path: Path to a JSON configuration file, or None for defaults only.

    Returns:
        Dictionary of system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Configuration file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return config
    for key in DEFAULT_CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
    return config


def init_system(config: Optional[Dict[str, int]] = None) -> "SystemManager":
    """Initialise global state and return the system manager.

    Sets funds to 1000 (or the configured value), an empty rider list, the
    rider id counter to 0, the running flag to True and the tick to 0.

    Args:
        config: Optional parameter overrides.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    merged = dict(DEFAULT_CONFIG)
    if config:
        merged.update(config)
    globalvar.set_value("config", merged)
    globalvar.set_value("system_funds", merged["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds %d", merged["initial_funds"])
    return SystemManager()


class SystemManager:
    """Coordinates funds, riders, orders and simulated time."""

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    # ----- accessors -------------------------------------------------------
    @property
    def config(self) -> Dict[str, int]:
        """System configuration parameters."""
        return globalvar.get_value("config", DEFAULT_CONFIG)

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("system_funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("system_funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """All riders in the system."""
        return globalvar.get_value("riders", [])

    @property
    def orders(self) -> list:
        """All orders ever created."""
        return globalvar.get_value("orders", [])

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle and have no orders."""
        return sum(1 for r in self.riders if r.state == IDLE and not r.orders)

    # ----- recruitment -----------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented id and add it to the list."""
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        cfg = self.config
        rider = Rider(
            rider_id,
            speed=cfg["rider_speed"],
            x=cfg["initial_rider_x"],
            y=cfg["initial_rider_y"],
        )
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider_id)
        return rider

    def maybe_recruit(self) -> Optional[Rider]:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        cfg = self.config
        pending = self.order_manager.pending_count()
        idle = self.idle_rider_count()
        if self.funds >= cfg["recruit_threshold"] and pending > idle:
            rider = self.create_rider()
            self.funds = self.funds - cfg["recruit_cost"]
            return rider
        return None

    # ----- dispatching -----------------------------------------------------
    def dispatch_order(self, order) -> Tuple[Optional[Rider], bool]:
        """Recruit if needed, then assign ``order`` to the closest rider.

        Returns:
            Tuple ``(rider, recruited)``; rider is None if the order stays pending.
        """
        recruited = self.maybe_recruit() is not None
        rider = self.order_manager.assign_order(order)
        return rider, recruited

    def dispatch_pending(self) -> int:
        """Try to dispatch every pending order.

        Returns:
            Number of orders that were assigned.
        """
        assigned = 0
        for order in self.order_manager.pending_orders():
            rider, _ = self.dispatch_order(order)
            if rider is None:
                break
            assigned += 1
        return assigned

    # ----- time ------------------------------------------------------------
    def advance_tick(self) -> None:
        """Advance simulated time by one tick and move every rider."""
        self.dispatch_pending()
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            rider.move()

    def _busy(self) -> bool:
        """True while any rider still has assigned orders."""
        return any(r.orders for r in self.riders)

    def run_until_idle(self, max_ticks: Optional[int] = None) -> int:
        """Advance time until all riders finish their orders or the limit is reached.

        Args:
            max_ticks: Maximum ticks to simulate (defaults to configuration).

        Returns:
            Number of ticks simulated.
        """
        limit = max_ticks if max_ticks is not None else int(self.config["max_ticks_per_run"])
        ticks = 0
        self.dispatch_pending()
        while ticks < limit and self._busy():
            self.advance_tick()
            ticks += 1
        return ticks

    # ----- consistency -----------------------------------------------------
    def check_consistency(self, recover: bool = False) -> List[str]:
        """Check internal state for inconsistencies.

        Args:
            recover: When True, attempt to repair problems in place.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues: List[str] = []
        assigned_ids = set()
        for rider in self.riders:
            if not (0 <= rider.x <= GRID_SIZE and 0 <= rider.y <= GRID_SIZE):
                issues.append(f"Rider #{rider.rider_id} is outside the map at {rider.position}")
            for order in rider.orders:
                assigned_ids.add(order.id)
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order #{order.id} is in rider #{rider.rider_id}'s list "
                        f"but records rider #{order.rider_id}"
                    )
                if order.status == COMPLETED:
                    issues.append(f"Completed order #{order.id} is still on rider #{rider.rider_id}")
                    if recover:
                        rider.orders.remove(order)
                        issues.append(f"Recovered: removed order #{order.id} from rider #{rider.rider_id}")
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                issues.append(f"Rider #{rider.rider_id} is busy without orders")
                if recover:
                    rider.state = IDLE
                    rider.path = []
                    issues.append(f"Recovered: rider #{rider.rider_id} set to idle")
        for order in self.orders:
            if order.status in ACTIVE_STATUSES and order.id not in assigned_ids:
                issues.append(f"Order #{order.id} is {order.status} but not in any rider's list")
                if recover:
                    order.status = PENDING
                    order.rider_id = None
                    issues.append(f"Recovered: order #{order.id} returned to pending")
        for issue in issues:
            logger.warning(issue)
        return issues

    # ----- persistence -----------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write configuration, riders, orders and history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state_name,
                    "orders": [o.id for o in r.orders],
                    "total_distance": r.total_distance,
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders],
        }
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)
