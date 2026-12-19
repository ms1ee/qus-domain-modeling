"""System initialization, funds management, rider recruitment and state checks."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order_model import ACTIVE_STATUSES, STATUS_COMPLETED, STATUS_REJECTED
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"
STATE_FILE = "state.json"
DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 5000,
    "rider_cost": 1000,
    "max_riders": 10,
}


def load_config(path: str = CONFIG_FILE) -> Dict[str, int]:
    """Load system parameters from a JSON configuration file.

    Missing or invalid entries fall back to DEFAULT_CONFIG.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of validated system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to read config %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object; using defaults", path)
        return config
    for key, default in DEFAULT_CONFIG.items():
        value = data.get(key, default)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
        else:
            logger.warning("Invalid config value for %s: %r; using %s",
                           key, value, default)
    return config


def recruit_rider() -> Optional[Rider]:
    """Recruit a new rider if the rider cap and funds allow it.

    The Rider constructor registers the new rider in the global rider list.

    Returns:
        The new Rider, or None if recruitment was not possible.
    """
    riders: List[Rider] = globalvar.get_value("riders", []) or []
    max_riders = int(globalvar.get_value("max_riders", 10))
    if len(riders) >= max_riders:
        logger.info("Rider cap %s reached; no recruitment", max_riders)
        return None
    cost = int(globalvar.get_value("rider_cost", 1000))
    funds = int(globalvar.get_value("funds", 0))
    if funds < cost:
        logger.warning("Insufficient funds (%s) to recruit a rider (cost %s)",
                       funds, cost)
        return None
    globalvar.set_value("funds", funds - cost)
    rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
    globalvar.set_value("rider_id_counter", rider_id)
    rider = Rider(rider_id)
    logger.info("Recruited rider %s for %s", rider_id, cost)
    return rider


def has_idle_rider() -> bool:
    """Return True when at least one rider has no assigned orders."""
    return any(not r.orders and r.state == IDLE
               for r in globalvar.get_value("riders", []) or [])


class SystemManager:
    """Core manager for funds, riders and the simulation clock."""

    def __init__(self, config: Dict[str, int]) -> None:
        """Create the manager.

        Args:
            config: Validated system parameters.
        """
        self.config = config

    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return globalvar.get_value("riders", []) or []

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0))

    def shutdown(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def recruit(self) -> Optional[Rider]:
        """Recruit a rider if possible (see recruit_rider)."""
        return recruit_rider()

    def tick(self, steps: int = 1) -> int:
        """Advance the simulation by ``steps`` ticks.

        Each rider is moved once per tick with conflict avoidance enabled
        (other riders' cells are passed as occupied). An exception inside one
        rider is logged and the rider is recovered, leaving the others
        unaffected.

        Args:
            steps: Number of ticks to simulate.

        Returns:
            The simulated tick after advancing.
        """
        for _ in range(steps):
            globalvar.set_value("current_tick", self.current_tick + 1)
            for rider in list(self.riders):
                try:
                    occupied = {r.location for r in self.riders if r is not rider}
                    rider.move(occupied)
                except Exception:  # noqa: BLE001 - recovery path
                    logger.exception("Error moving rider %s; recovering",
                                     rider.rider_id)
                    rider.recover()
        return self.current_tick

    def check_consistency(self, repair: bool = True) -> List[str]:
        """Verify rider/order/funds consistency and optionally repair it.

        Args:
            repair: When True, inconsistent records are corrected.

        Returns:
            Human readable descriptions of every issue found.
        """
        issues: List[str] = []
        if self.funds < 0:
            issues.append(f"negative funds: {self.funds}")
        by_id = {r.rider_id: r for r in self.riders}
        for rider in self.riders:
            for order in list(rider.orders):
                if order.status == STATUS_COMPLETED:
                    issues.append(f"rider {rider.rider_id} holds completed order {order.id}")
                    if repair:
                        rider.orders.remove(order)
                elif order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} listed under wrong rider {rider.rider_id}")
                    if repair:
                        rider.orders.remove(order)
            if rider.current_order is not None and rider.current_order not in rider.orders:
                issues.append(f"rider {rider.rider_id} current order is not in its list")
                if repair:
                    rider.recover()
        for order in globalvar.get_value("orders", []) or []:
            if order.status in ACTIVE_STATUSES:
                rider = by_id.get(order.rider_id)
                if rider is None or order not in rider.orders:
                    issues.append(f"order {order.id} is active but not tracked by a rider")
                    if repair:
                        order.status = STATUS_REJECTED
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the whole system state."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", []) or []],
        }

    def save_state(self, path: str = STATE_FILE) -> bool:
        """Persist the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if writing failed.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
            logger.info("System state saved to %s", path)
            return True
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False


def init_system(config_path: str = CONFIG_FILE) -> SystemManager:
    """Initialize global variables and return the system manager.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        A configured SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("rider_cost", config["rider_cost"])
    globalvar.set_value("max_riders", config["max_riders"])
    logger.info("System initialized with config %s", config)
    return SystemManager(config)
