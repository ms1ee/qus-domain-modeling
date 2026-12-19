"""System initialisation, funds, rider recruitment and state persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order_model import ACTIVE_STATUSES, STATUS_COMPLETED, STATUS_PENDING
from path_planner import MAP_SIZE
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")
STATE_PATH = os.path.join(PROJECT_ROOT, "dispatch_state.json")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 2000,
    "recruit_cost": 300,
    "max_riders": 12,
    "delivery_fee": 80,
    "operating_cost_per_busy_rider": 1,
}


def load_config(path: str = CONFIG_PATH) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to a JSON object containing integer parameters.

    Returns:
        A dictionary with every key from DEFAULT_CONFIG.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s; using defaults.", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
    return config


def init_system(config_path: str = CONFIG_PATH) -> "SystemManager":
    """Initialise global state and return the system manager.

    Sets funds, the empty rider list, the rider ID counter (0), the running
    state (True), the simulated tick (0), and loads configuration.

    Args:
        config_path: Optional path to the JSON configuration file.

    Returns:
        A ready-to-use SystemManager instance.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialised with funds=%s", config["initial_funds"])
    return SystemManager()


class SystemManager:
    """Manage funds, riders and system state on top of the global store."""

    @staticmethod
    def config() -> Dict[str, int]:
        """Return the active configuration dictionary."""
        return globalvar.get_value("config", DEFAULT_CONFIG) or DEFAULT_CONFIG

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the funds and return the balance."""
        new_balance = self.funds + int(amount)
        globalvar.set_value("funds", new_balance)
        return new_balance

    def deduct_funds(self, amount: int) -> int:
        """Subtract ``amount`` from the funds and return the new balance."""
        return self.add_funds(-int(amount))

    @staticmethod
    def riders() -> List[Rider]:
        """Return the live rider list."""
        return globalvar.get_value("riders", [])

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id``, or None."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def next_rider_id(self) -> int:
        """Increment and return the rider ID counter."""
        value = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", value)
        return value

    def can_recruit(self) -> bool:
        """Return True if funds and capacity allow recruiting a rider."""
        cfg = self.config()
        return (self.funds >= cfg["recruit_cost"]
                and len(self.riders()) < cfg["max_riders"])

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        rider = Rider(self.next_rider_id())
        self.riders().append(rider)
        self.deduct_funds(self.config()["recruit_cost"])
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def dismiss_rider(self, rider_id: int) -> bool:
        """Remove an idle rider without assigned orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders().remove(rider)
        logger.info("Dismissed rider %s", rider_id)
        return True

    def charge_operating_costs(self) -> int:
        """Charge the per-tick operating cost for each busy rider.

        Returns:
            The amount charged this tick.
        """
        busy = sum(1 for r in self.riders() if r.orders)
        if not busy:
            return 0
        cost = int(self.config().get("operating_cost_per_busy_rider", 0)) * busy
        if cost:
            self.deduct_funds(cost)
        return cost

    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (no changes made)."""
        issues: List[str] = []
        riders = self.riders()
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} is out of bounds")
            for order in rider.orders:
                if order.status == STATUS_COMPLETED:
                    issues.append(f"rider {rider.rider_id} holds completed order {order.id}")
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch")
        for order in globalvar.get_value("orders", []) or []:
            if order.status in ACTIVE_STATUSES and order.rider_id not in ids:
                issues.append(f"order {order.id} assigned to missing rider {order.rider_id}")
        return issues

    def recover(self) -> List[str]:
        """Repair inconsistent state and return a list of actions taken."""
        actions: List[str] = []
        riders = self.riders()
        seen = set()
        unique = []
        for rider in riders:
            if rider.rider_id in seen:
                actions.append(f"dropped duplicate rider {rider.rider_id}")
                continue
            seen.add(rider.rider_id)
            unique.append(rider)
        riders[:] = unique

        for rider in unique:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != STATUS_COMPLETED]
            if len(rider.orders) != before:
                actions.append(f"removed completed orders from rider {rider.rider_id}")
            if rider.state not in (0, 1, 2):
                rider.state = STATE_IDLE
                actions.append(f"reset invalid state of rider {rider.rider_id}")
            if rider.state != STATE_IDLE and not rider.orders:
                rider.state = STATE_IDLE
                rider.route = []
                rider.route_target = None
                actions.append(f"reset idle state of rider {rider.rider_id}")
            for order in rider.orders:
                order.rider_id = rider.rider_id

        for order in globalvar.get_value("orders", []) or []:
            if order.status not in ACTIVE_STATUSES:
                continue
            owner = self.get_rider(order.rider_id) if order.rider_id is not None else None
            if owner is None or order not in owner.orders:
                order.status = STATUS_PENDING
                order.rider_id = None
                actions.append(f"returned order {order.id} to pending queue")
        for action in actions:
            logger.warning("Recovery: %s", action)
        return actions

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "tick": int(globalvar.get_value("tick", 0)),
            "funds": self.funds,
            "config": self.config(),
            "riders": [r.to_dict() for r in self.riders()],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders", []) or [])],
        }

    def save_state(self, path: str = STATE_PATH) -> str:
        """Persist parameters, riders and order history as JSON.

        Args:
            path: Destination file.

        Returns:
            The path that was written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path
