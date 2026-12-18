"""System-level state: funds, rider recruitment, clock and consistency checks."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

PARAMS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
}


def configure(settings: Dict[str, Any]) -> None:
    """Override system parameters from a configuration dictionary.

    Only known keys are applied; invalid values are ignored with a warning.

    Args:
        settings: Mapping of parameter name to integer value.
    """
    for key in PARAMS:
        if key in settings:
            try:
                PARAMS[key] = int(settings[key])
            except (TypeError, ValueError):
                logger.warning("Ignoring invalid value for %s: %r", key, settings[key])


def init_system() -> None:
    """Initialise all core global variables.

    Sets funds to the configured initial value, an empty rider list, rider
    ID counter 0, running state True, simulated time 0 and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("funds", PARAMS["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("current_time", 0)
    logger.info("System initialised with funds=%s", PARAMS["initial_funds"])


def get_riders() -> List[Rider]:
    """Return the rider list, creating it if missing."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


def get_orders() -> list:
    """Return the order list, creating it if missing."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


def get_funds() -> int:
    """Return the current system fund balance."""
    return int(globalvar.get_value("funds", 0))


def adjust_funds(delta: int) -> int:
    """Add ``delta`` (may be negative) to the fund balance and return the new balance."""
    new_value = get_funds() + int(delta)
    globalvar.set_value("funds", new_value)
    return new_value


def get_current_time() -> int:
    """Return the simulated time in ticks."""
    return int(globalvar.get_value("current_time", 0) or 0)


def is_running() -> bool:
    """Return True while the main loop should continue."""
    return bool(globalvar.get_value("running", False))


def stop() -> None:
    """Signal the main loop to terminate."""
    globalvar.set_value("running", False)


def count_idle_riders() -> int:
    """Return the number of riders in the idle state."""
    return sum(1 for rider in get_riders() if rider.state == 0)


def recruit_rider() -> Rider:
    """Create a new rider, deduct the recruitment cost and register it.

    Returns:
        The newly created Rider.
    """
    counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter)
    get_riders().append(rider)
    adjust_funds(-PARAMS["recruit_cost"])
    logger.info("Recruited rider %s; funds now %s", counter, get_funds())
    return rider


def maybe_recruit_rider(pending_count: int) -> Optional[Rider]:
    """Recruit a rider if funds allow and pending orders exceed idle riders.

    Args:
        pending_count: Number of orders waiting for assignment.

    Returns:
        The new Rider if one was recruited, otherwise None.
    """
    if get_funds() >= PARAMS["recruit_min_funds"] and pending_count > count_idle_riders():
        return recruit_rider()
    return None


def tick() -> int:
    """Advance the simulated clock by one tick and move every rider.

    Returns:
        The new simulated time.
    """
    now = get_current_time() + 1
    globalvar.set_value("current_time", now)
    for rider in list(get_riders()):
        rider.move()
    return now


def check_consistency() -> List[str]:
    """Check internal state consistency.

    Returns:
        A list of human-readable issue descriptions (empty if consistent).
    """
    issues: List[str] = []
    rider_ids = {rider.rider_id for rider in get_riders()}
    for rider in get_riders():
        active = rider.active_orders()
        if rider.state == 0 and active:
            issues.append(f"Rider {rider.rider_id} is idle but has active orders")
        if rider.state != 0 and not active:
            issues.append(f"Rider {rider.rider_id} is busy but has no active orders")
    for order in get_orders():
        if order.rider_id is not None and order.rider_id not in rider_ids:
            issues.append(f"Order {order.id} references unknown rider {order.rider_id}")
    return issues
