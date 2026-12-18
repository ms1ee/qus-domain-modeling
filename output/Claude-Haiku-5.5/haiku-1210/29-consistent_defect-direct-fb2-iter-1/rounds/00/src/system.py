"""System resource management: funds, riders, time, consistency and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_COMPLETED, Order
from rider import RIDER_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "spawn_x": 400,
    "spawn_y": 400,
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    The file may either be a flat mapping of parameter names or a mapping with
    a ``parameters`` key (as written by ``SystemManager.save_snapshot``).

    Args:
        path: Path to the JSON configuration file, or None for defaults.

    Returns:
        Dictionary of system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not path:
        return config
    if not os.path.exists(path):
        logger.info("Config file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s (%s); using defaults",
                       path, exc)
        return config
    params = data.get("parameters", data) if isinstance(data, dict) else {}
    for key in DEFAULT_CONFIG:
        if key not in params:
            continue
        value = params[key]
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
        else:
            logger.warning("Ignoring invalid config value %s=%r", key, value)
    if config["rider_speed"] <= 0:
        config["rider_speed"] = DEFAULT_CONFIG["rider_speed"]
    return config


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global state and return a ready ``SystemManager``.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        A configured ``SystemManager``.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("time", 0)
    return SystemManager(config)


class SystemManager:
    """Manages funds, riders, simulated time and system state."""

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Create the manager.

        Args:
            config: System parameters (see ``DEFAULT_CONFIG``).
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """All riders currently in the system."""
        return globalvar.get_value("riders", [])

    @property
    def time(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("time", 0))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Signal the main loop to stop."""
        globalvar.set_value("running", False)

    def next_rider_id(self) -> int:
        """Return a new unique rider ID."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def idle_riders(self) -> List[Rider]:
        """Return riders with no active orders."""
        return [r for r in self.riders if r.is_idle()]

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    def can_recruit(self, pending_count: int) -> bool:
        """Return True if a new rider should be recruited.

        Recruitment requires funds of at least the threshold and more pending
        orders than idle riders.
        """
        return (self.funds >= self.config["recruit_threshold"]
                and pending_count > len(self.idle_riders()))

    def recruit_rider(self) -> Rider:
        """Create a rider at the spawn point, deducting the recruitment cost.

        Returns:
            The newly created rider.
        """
        rider = Rider(self.next_rider_id(), x=self.config["spawn_x"],
                      y=self.config["spawn_y"],
                      speed=self.config["rider_speed"])
        globalvar.set_value("funds", self.funds - self.config["recruit_cost"])
        self.riders.append(rider)
        logger.info("Recruited rider R%s; funds now %s", rider.rider_id,
                    self.funds)
        return rider

    def dispatch_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Try to assign ``order`` to a rider, recruiting one if required.

        Args:
            order: The order to dispatch.

        Returns:
            Tuple ``(rider, recruited)``. ``rider`` is None if the order
            remains pending; ``recruited`` tells whether a rider was created.
        """
        pending = self.pending_orders()
        if order not in pending:
            pending.append(order)
        recruited = False
        if self.can_recruit(len(pending)):
            self.recruit_rider()
            recruited = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, recruited
        OrderManager.assign_order(order, rider)
        pending.remove(order)
        return rider, recruited

    def retry_pending(self) -> None:
        """Attempt to dispatch every pending order."""
        for order in list(self.pending_orders()):
            self.dispatch_order(order)

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            rider.move()
        self.retry_pending()
        self.check_consistency()

    def check_consistency(self) -> int:
        """Repair inconsistent rider states.

        Returns:
            Number of riders whose state was corrected.
        """
        repaired = 0
        for rider in self.riders:
            if rider.is_idle() and rider.state != RIDER_IDLE:
                logger.warning("Repairing rider R%s state to idle",
                               rider.rider_id)
                rider.state = RIDER_IDLE
                rider.reset_route()
                repaired += 1
            for order in rider.orders:
                if order.rider_id is not None and order.rider_id != rider.rider_id:
                    logger.error("Order %s rider mismatch", order.id)
        return repaired

    def save_snapshot(self, path: str) -> None:
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "parameters": self.config,
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in
                       globalvar.get_value("orders", [])],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("Snapshot saved to %s", path)

    def completed_order_count(self) -> int:
        """Return the number of completed orders."""
        return sum(1 for o in globalvar.get_value("orders", [])
                   if o.status == STATUS_COMPLETED)
