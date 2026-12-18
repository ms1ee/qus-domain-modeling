"""System initialisation, rider resource management and simulation clock."""

import json
import logging
from typing import Dict, List, Optional

import config
import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


def init_system(config_path: Optional[str] = None) -> None:
    """Initialise global state and the first rider.

    Sets riders to an empty list, the rider ID counter to 0, the running
    state to True, the tick to 0 and funds to the configured initial value.
    Recruits a rider if funds reach the recruitment threshold.

    Args:
        config_path: Optional JSON file overriding system parameters.
    """
    if config_path:
        config.load_config(config_path)
    globalvar._init()
    globalvar.set_value("funds", config.get("initial_funds"))
    try_recruit_rider()
    logger.info("System initialised with funds=%s", get_funds())


def get_funds() -> int:
    """Return the current system funds."""
    return globalvar.get_value("funds") or 0


def add_funds(amount: int) -> None:
    """Add ``amount`` (may be negative) to the system funds."""
    globalvar.set_value("funds", get_funds() + int(amount))


def get_riders() -> List[Rider]:
    """Return the list of all riders."""
    return globalvar.get_value("riders") or []


def get_rider(rider_id: int) -> Optional[Rider]:
    """Return the rider with ``rider_id`` or None if it does not exist."""
    for rider in get_riders():
        if rider.rider_id == rider_id:
            return rider
    return None


def create_rider() -> Rider:
    """Create a new idle rider with an auto-incremented unique ID."""
    counter = (globalvar.get_value("rider_id_counter") or 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter)
    get_riders().append(rider)
    logger.info("Rider R%s recruited", counter)
    return rider


def try_recruit_rider() -> Optional[Rider]:
    """Recruit a rider when funds are at least the recruitment threshold.

    The recruitment cost is deducted from the funds.

    Returns:
        The new Rider, or None if funds are insufficient.
    """
    threshold = config.get("recruit_threshold")
    if get_funds() >= threshold:
        add_funds(-threshold)
        return create_rider()
    return None


def remove_rider(rider_id: int) -> bool:
    """Remove an idle rider from the system.

    Returns:
        True if the rider was removed, False otherwise.
    """
    rider = get_rider(rider_id)
    if rider is None or not rider.is_idle():
        return False
    get_riders().remove(rider)
    logger.info("Rider R%s removed", rider_id)
    return True


def current_tick() -> int:
    """Return the current simulated tick."""
    return globalvar.get_value("current_tick") or 0


def advance_tick() -> int:
    """Advance the simulation by one tick.

    Order of work in one tick: recruit riders if funds allow, assign pending
    orders, then move every rider.

    Returns:
        The new tick value.
    """
    globalvar.set_value("current_tick", current_tick() + 1)
    try_recruit_rider()
    OrderManager().assign_pending()
    for rider in list(get_riders()):
        try:
            rider.move()
        except Exception:  # keep the simulation alive on unexpected errors
            logger.exception("Rider R%s failed to move; resetting", rider.rider_id)
            rider.reset_to_idle()
    return current_tick()


def check_consistency(repair: bool = True) -> List[str]:
    """Check internal state consistency and optionally repair it.

    Args:
        repair: When True, inconsistent state is corrected in place.

    Returns:
        A list of human-readable descriptions of the problems found.
    """
    issues: List[str] = []
    if not isinstance(get_funds(), int):
        issues.append("funds is not an integer")
        if repair:
            globalvar.set_value("funds", 0)

    seen_ids = set()
    for rider in get_riders():
        if rider.rider_id in seen_ids:
            issues.append(f"duplicate rider id R{rider.rider_id}")
        seen_ids.add(rider.rider_id)
        if rider.state not in (0, 1, 2):
            issues.append(f"R{rider.rider_id} has invalid state {rider.state}")
            if repair:
                rider.reset_to_idle()
        if not rider.orders and rider.state != 0:
            issues.append(f"R{rider.rider_id} active without orders")
            if repair:
                rider.reset_to_idle()
        completed = [o for o in rider.orders if o.status == "completed"]
        if completed:
            issues.append(f"R{rider.rider_id} holds completed orders")
            if repair:
                rider.orders[:] = [o for o in rider.orders if o.status != "completed"]

    pending = globalvar.get_value("pending_orders") or []
    stale = [o for o in pending if o.status != "pending"]
    if stale:
        issues.append(f"{len(stale)} pending orders already processed")
        if repair:
            pending[:] = [o for o in pending if o.status == "pending"]

    for issue in issues:
        logger.warning("Consistency issue: %s", issue)
    return issues


def export_state() -> Dict:
    """Return the full system state as a JSON-serialisable dictionary."""
    return {
        "funds": get_funds(),
        "current_tick": current_tick(),
        "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
        "riders": [
            {
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "order_ids": [o.id for o in r.orders],
            }
            for r in get_riders()
        ],
        "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        "config": config.as_dict(),
    }


def save_state(path: str) -> bool:
    """Save the system state to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        True on success, False if the file could not be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(export_state(), handle, indent=2)
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Could not save state to '%s': %s", path, exc)
        return False
    logger.info("State saved to %s", path)
    return True
