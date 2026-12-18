"""System manager: funds, rider recruitment, simulation clock and persistence."""

import json
import logging

import config
import globalvar
from grid import MAP_SIZE
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global variables and the simulation state.

    Sets the system funds, empty rider list, rider ID counter, running state
    and simulated clock, using the configuration defaults or ``config.json``.
    """
    globalvar._init()
    cfg = config.load_config()
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", cfg["initial_funds"])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", cfg["initial_funds"])


def get_funds():
    """Return the current system fund balance."""
    return globalvar.get_value("funds")


def recruit_rider():
    """Recruit a new rider if the rider limit and funds allow.

    Returns:
        Rider | None: The new rider, or None if recruitment was not possible.
    """
    riders = globalvar.get_value("riders")
    cost = config.setting("recruitment_cost")
    if len(riders) >= config.setting("max_riders"):
        logger.warning("Recruitment refused: rider limit reached")
        return None
    funds = globalvar.get_value("funds")
    if funds < cost:
        logger.warning("Recruitment refused: insufficient funds (%s)", funds)
        return None
    new_id = globalvar.get_value("rider_id_counter") + 1
    rider = Rider(new_id)
    globalvar.set_value("rider_id_counter", new_id)
    riders.append(rider)
    globalvar.set_value("funds", funds - cost)
    logger.info("Recruited rider %s; funds now %s", new_id, funds - cost)
    return rider


def has_spare_capacity():
    """Return True if at least one rider can accept another order."""
    max_load = config.setting("max_orders_per_rider")
    return any(len(r.orders) < max_load for r in globalvar.get_value("riders"))


def ensure_rider_available():
    """Recruit a rider when none has spare capacity.

    Returns:
        bool: True if a new rider was added.
    """
    if globalvar.get_value("riders") and has_spare_capacity():
        return False
    return recruit_rider() is not None


def tick():
    """Advance the simulation by one unit of time.

    Every rider's ``move()`` is executed. Exceptions raised by a rider are
    logged and the rider is reset to idle so the system keeps running.
    Operational upkeep is deducted from the funds.

    Returns:
        tuple[int, list[tuple[int, dict]]]: The new tick number and the list
        of ``(rider_id, log_entry)`` pairs produced during this tick.
    """
    tick_value = globalvar.get_value("current_tick") + 1
    globalvar.set_value("current_tick", tick_value)
    riders = globalvar.get_value("riders")
    events = []
    for rider in list(riders):
        before = len(rider.log)
        try:
            rider.move()
        except Exception:  # pragma: no cover - recovery path
            logger.exception("Rider %s failed; resetting state", rider.rider_id)
            rider._reset_to_idle()
        for entry in rider.log[before:]:
            events.append((rider.rider_id, entry))
    upkeep = config.setting("upkeep_per_rider_per_tick") * len(riders)
    globalvar.set_value("funds", globalvar.get_value("funds") - upkeep)
    return tick_value, events


def check_consistency():
    """Verify and repair the system state.

    Returns:
        list[str]: Descriptions of every issue found and repaired.
    """
    issues = []
    riders = globalvar.get_value("riders")
    seen = set()
    max_id = 0
    for rider in riders:
        max_id = max(max_id, rider.rider_id)
        if rider.rider_id in seen:
            issues.append(f"Duplicate rider id {rider.rider_id}")
        seen.add(rider.rider_id)
        if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
            rider.x = max(0, min(MAP_SIZE, rider.x))
            rider.y = max(0, min(MAP_SIZE, rider.y))
            issues.append(f"Rider {rider.rider_id} position clamped")
        if rider.state not in (0, 1, 2):
            rider.state = IDLE
            issues.append(f"Rider {rider.rider_id} had invalid state; reset")
        if rider.state != IDLE and not rider.orders:
            rider._reset_to_idle()
            issues.append(f"Rider {rider.rider_id} active without orders; reset")
    if globalvar.get_value("rider_id_counter") < max_id:
        globalvar.set_value("rider_id_counter", max_id)
        issues.append("Rider ID counter repaired")
    if not isinstance(globalvar.get_value("funds"), int):
        globalvar.set_value("funds", int(globalvar.get_value("funds") or 0))
        issues.append("Funds repaired to integer")
    for issue in issues:
        logger.warning("Consistency: %s", issue)
    return issues


def save_state(path):
    """Persist configuration, funds, riders and orders as JSON.

    Args:
        path: Destination file path.

    Returns:
        str: The path that was written.
    """
    data = {
        "tick": globalvar.get_value("current_tick"),
        "funds": globalvar.get_value("funds"),
        "rider_id_counter": globalvar.get_value("rider_id_counter"),
        "config": globalvar.get_value("config"),
        "riders": [r.to_dict() for r in globalvar.get_value("riders")],
        "orders": [o.to_dict() for o in globalvar.get_value("orders")],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
    return path
