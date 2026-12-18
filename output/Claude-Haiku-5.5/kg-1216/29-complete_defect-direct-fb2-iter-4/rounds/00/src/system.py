"""System initialisation, configuration loading and the SystemManager facade."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import config_value, get_value, set_value
from order_model import STATUS_COMPLETED
from rider import IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_FILE = "config.json"
DEFAULT_CONFIG: Dict[str, Any] = {
    "map_size": 800,
    "cell_size": 100,
    "grid_dim": 8,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_speed": 50,
    "max_orders_per_rider": 3,
    "max_ticks_per_order": 5000,
    "initial_funds": 0,
    "state_file": "dispatch_state.json",
}


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Only keys known in ``DEFAULT_CONFIG`` with valid types are accepted;
    invalid entries are logged and ignored.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary of accepted overrides (possibly empty).
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not load configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return {}

    result: Dict[str, Any] = {}
    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default, str):
            if isinstance(value, str):
                result[key] = value
            else:
                logger.warning("Config key %s must be a string", key)
        elif isinstance(default, int) and not isinstance(default, bool):
            if isinstance(value, bool) or not isinstance(value, int):
                logger.warning("Config key %s must be an integer", key)
            elif key == "initial_funds" or value > 0:
                result[key] = value
            else:
                logger.warning("Config key %s must be positive", key)
    return result


def init_system(config_path: Optional[str] = None) -> None:
    """Initialise global state and configuration for a new session.

    Sets the rider list to empty, the rider ID counter to 0, the running
    state to True, the funds to the configured initial value and the tick
    counter to 0.

    Args:
        config_path: Optional path to a JSON configuration file. When None,
            ``config.json`` in the current directory is used if it exists.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    if config_path is None:
        config_path = os.path.join(os.getcwd(), DEFAULT_CONFIG_FILE)
    if os.path.isfile(config_path):
        config.update(load_config(config_path))
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    set_value("running", True)
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("tick", 0)
    set_value("orders", [])
    set_value("pending_orders", [])
    set_value("order_id_counter", 0)
    logger.info("System initialised with %d configuration keys", len(config))


class SystemManager:
    """Manages system funds, rider resources and the simulation clock."""

    # ------------------------------------------------------------------
    # Funds and recruitment
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the system funds.

        Returns:
            The new fund balance.
        """
        self.funds = self.funds + int(amount)
        return self.funds

    def check_recruitment(self) -> int:
        """Recruit riders while funds are at or above the threshold.

        Each recruited rider costs ``recruit_cost`` from the funds.

        Returns:
            The number of riders recruited.
        """
        threshold = int(config_value("recruit_threshold", 300))
        cost = int(config_value("recruit_cost", 300))
        count = 0
        while self.funds >= threshold:
            self.recruit_rider()
            self.funds = self.funds - cost
            count += 1
        return count

    def recruit_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The newly created Rider.
        """
        rider_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider_id)
        return rider

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list stored in the global state."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider (one without orders) from the system.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    # ------------------------------------------------------------------
    # Clock and lifecycle
    # ------------------------------------------------------------------
    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Returns:
            The new tick value.
        """
        set_value("tick", int(get_value("tick", 0)) + 1)
        for rider in list(self.riders):
            rider.move()
        return int(get_value("tick", 0))

    def is_running(self) -> bool:
        """Return the main loop control flag."""
        return bool(get_value("running", False))

    def shutdown(self) -> None:
        """Clear the running flag so the main loop exits."""
        set_value("running", False)

    # ------------------------------------------------------------------
    # Consistency, recovery and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Check the global state and return a list of problems found."""
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} is idle but holds orders")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.status == STATUS_COMPLETED:
                    issues.append(f"rider {rider.rider_id} holds completed order {order.id}")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"rider {rider.rider_id} is outside the map")
        for order in get_value("pending_orders") or []:
            if order.status == STATUS_COMPLETED:
                issues.append(f"completed order {order.id} is still pending")
        return issues

    def recover(self) -> List[str]:
        """Repair inconsistent state and return descriptions of the repairs."""
        repairs: List[str] = []
        for rider in self.riders:
            before = rider.state
            rider.repair()
            if rider.state != before:
                repairs.append(f"rider {rider.rider_id} state reset to {rider.state_name}")
        pending = get_value("pending_orders") or []
        cleaned = [o for o in pending if o.status != STATUS_COMPLETED]
        if len(cleaned) != len(pending):
            repairs.append("removed completed orders from the pending queue")
            set_value("pending_orders", cleaned)
        return repairs

    def snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of the current system state."""
        orders = get_value("orders") or []
        pending = get_value("pending_orders") or []
        return {
            "tick": int(get_value("tick", 0)),
            "funds": self.funds,
            "recruit_threshold": int(config_value("recruit_threshold", 300)),
            "rider_count": len(self.riders),
            "riders": [r.to_dict() for r in self.riders],
            "pending_orders": [o.id for o in pending],
            "active_orders": [o.id for o in orders if o.status != STATUS_COMPLETED],
        }

    def save_state(self, path: Optional[str] = None) -> Optional[str]:
        """Persist parameters, riders and order history as JSON.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path written, or None when writing failed.
        """
        path = path or str(config_value("state_file", "dispatch_state.json"))
        data = {
            "tick": int(get_value("tick", 0)),
            "funds": self.funds,
            "config": get_value("config", {}),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.summary() for o in (get_value("orders") or [])],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return None
        logger.info("State saved to %s", path)
        return path
