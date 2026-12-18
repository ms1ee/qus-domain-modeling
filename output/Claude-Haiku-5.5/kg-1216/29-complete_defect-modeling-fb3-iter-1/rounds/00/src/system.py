"""System-level state management.

Responsibilities:
    * Initialise global state and economic parameters.
    * Automatically recruit riders when funds reach the hire threshold.
    * Advance the simulation by one tick at a time.
    * Persist and restore a JSON configuration/state file.
    * Report consistency problems for error recovery.
"""

import json
import logging
import os
from typing import Any, Dict, List

import globalvar
from path_planner import PathPlanner
from rider import Rider
import order as order_service

logger = logging.getLogger(__name__)

CONFIG_KEYS = ("initial_funds", "hire_threshold", "hire_cost", "order_fee")
DEFAULT_STATE_FILE = "simulation_state.json"


def init_system() -> None:
    """Reset global state and prepare core parameters.

    Creates an empty rider list, a zeroed rider ID counter, the running flag
    set to True, the simulated tick set to zero and the path planner.
    """
    globalvar._init()
    globalvar.set_value("path_planner", PathPlanner())
    globalvar.set_value("funds", int(globalvar.get_value("initial_funds", 300)))
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))


def create_rider() -> Rider:
    """Create a new idle rider with an auto-incremented ID and register it.

    Returns:
        The newly created Rider.
    """
    counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter)
    globalvar.get_value("riders").append(rider)
    logger.info("Recruited rider %d", counter)
    return rider


def check_recruitment() -> bool:
    """Recruit a rider if system funds are at or above the hire threshold.

    The hire cost is deducted from funds when a rider is recruited.

    Returns:
        True if a new rider was added, otherwise False.
    """
    funds = int(globalvar.get_value("funds", 0))
    threshold = int(globalvar.get_value("hire_threshold", 300))
    if funds >= threshold:
        cost = int(globalvar.get_value("hire_cost", 300))
        globalvar.set_value("funds", funds - cost)
        create_rider()
        return True
    return False


def _assign_pending_orders() -> None:
    """Try to assign every pending order to a rider."""
    for order in globalvar.get_value("orders", []):
        if order.status == "pending":
            if order_service.assign_order(order) is None:
                break


def tick() -> None:
    """Advance the simulation by one unit of time.

    Order of operations: increment the clock, move every rider, recruit a
    rider if funds allow, and assign any pending orders.
    """
    if not globalvar.get_value("is_running", True):
        return
    now = int(globalvar.get_value("current_tick", 0)) + 1
    globalvar.set_value("current_tick", now)
    for rider in list(globalvar.get_value("riders", [])):
        try:
            rider.move()
        except Exception:  # error recovery: keep the rest of the simulation running
            logger.exception("Rider %d failed to move; resetting its route", rider.rider_id)
            rider._waypoints = None
    check_recruitment()
    _assign_pending_orders()


def check_consistency() -> List[str]:
    """Check internal state consistency and return a list of issues found.

    Returns:
        A list of human-readable problem descriptions (empty when healthy).
    """
    issues: List[str] = []
    riders = globalvar.get_value("riders", [])
    rider_ids = {r.rider_id for r in riders}
    for rider in riders:
        if rider.state != 0 and not rider.orders:
            issues.append(f"Rider {rider.rider_id} is busy but has no orders")
        if rider.state == 0 and rider.orders:
            issues.append(f"Rider {rider.rider_id} is idle but has orders")
    for order in globalvar.get_value("orders", []):
        if order.status not in ("completed", "pending") and order.rider_id not in rider_ids:
            issues.append(f"Order {order.id} references unknown rider {order.rider_id}")
    return issues


def save_state(path: str = DEFAULT_STATE_FILE) -> None:
    """Write configuration, riders and orders to a JSON file.

    Args:
        path: Destination file path.
    """
    data: Dict[str, Any] = {
        "config": {key: globalvar.get_value(key) for key in CONFIG_KEYS},
        "funds": globalvar.get_value("funds"),
        "current_tick": globalvar.get_value("current_tick"),
        "rider_id_counter": globalvar.get_value("rider_id_counter"),
        "order_id_counter": globalvar.get_value("order_id_counter"),
        "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)


def load_config(path: str) -> bool:
    """Load system parameters from a JSON configuration file.

    Only the keys in ``CONFIG_KEYS`` are read. Missing files are reported
    and the defaults are kept.

    Args:
        path: Path to the JSON file.

    Returns:
        True if the configuration was loaded, otherwise False.
    """
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return False
    config = data.get("config", data) if isinstance(data, dict) else {}
    for key in CONFIG_KEYS:
        if key in config:
            try:
                globalvar.set_value(key, int(config[key]))
            except (TypeError, ValueError):
                logger.error("Invalid value for %s in configuration; ignored", key)
    globalvar.set_value("funds", int(globalvar.get_value("initial_funds", 300)))
    logger.info("Configuration loaded from %s", path)
    return True


def shutdown() -> None:
    """Stop the main loop."""
    globalvar.set_value("is_running", False)
    logger.info("System shutdown requested")


class SystemManager:
    """Facade over the global simulation state.

    Attributes exposed as properties: funds, rider_id_counter, is_running,
    current_tick, riders.
    """

    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", False))

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_tick", 0))

    @property
    def riders(self) -> List[Rider]:
        """All riders currently managed by the system."""
        return list(globalvar.get_value("riders", []))

    def create_rider(self) -> Rider:
        """Create and register a new rider."""
        return create_rider()

    def check_recruitment(self) -> bool:
        """Recruit a rider if funds allow."""
        return check_recruitment()

    def tick(self) -> None:
        """Advance the simulation by one tick."""
        tick()

    def check_consistency(self) -> List[str]:
        """Return a list of consistency issues."""
        return check_consistency()

    def save_state(self, path: str = DEFAULT_STATE_FILE) -> None:
        """Persist the simulation state."""
        save_state(path)

    def load_config(self, path: str) -> bool:
        """Load configuration parameters."""
        return load_config(path)

    def shutdown(self) -> None:
        """Stop the main loop."""
        shutdown()
