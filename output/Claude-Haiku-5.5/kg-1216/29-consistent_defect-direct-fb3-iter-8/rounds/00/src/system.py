"""System-level state management: funds, rider recruitment, time, and persistence."""

import json
import logging
from typing import List, Optional

import globalvar
from config import (
    CELL_SIZE,
    INITIAL_FUNDS,
    MAP_SIZE,
    RECRUIT_COST,
    RECRUIT_MIN_FUNDS,
    RIDER_SPEED,
)
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.system")


def init_system() -> None:
    """Initialise all core system parameters.

    Sets system funds to 1000, an empty rider list, the rider ID counter to 0,
    the running flag to True, and the simulated tick to 0.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    logger.debug("System initialised with funds=%d", INITIAL_FUNDS)


def get_funds() -> int:
    """Return the current system fund balance (may be negative)."""
    return int(globalvar.get_value("funds", 0))


def get_riders() -> List[Rider]:
    """Return the live list of riders."""
    return globalvar.get_list("riders")


def get_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


def is_running() -> bool:
    """Return the system running flag."""
    return bool(globalvar.get_value("running", True))


def stop() -> None:
    """Request the main loop to terminate."""
    globalvar.set_value("running", False)


def idle_rider_count() -> int:
    """Return the number of riders with no active orders."""
    return sum(1 for rider in get_riders() if rider.is_idle())


def create_rider() -> Rider:
    """Recruit a new rider, deducting the recruitment cost.

    Returns:
        The newly created rider positioned at (400, 400).
    """
    counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter, speed=RIDER_SPEED)
    globalvar.set_value("funds", get_funds() - RECRUIT_COST)
    get_riders().append(rider)
    logger.info("Recruited rider R%d (funds now %d)", counter, get_funds())
    return rider


def maybe_recruit(pending_count: int) -> Optional[Rider]:
    """Recruit a rider if funds allow and pending orders exceed idle riders.

    Args:
        pending_count: Number of orders waiting for a rider.

    Returns:
        The new rider if one was recruited, otherwise None.
    """
    if get_funds() < RECRUIT_MIN_FUNDS:
        return None
    if pending_count <= idle_rider_count():
        return None
    return create_rider()


def advance_tick() -> int:
    """Advance the simulation by one tick and move every rider.

    Exceptions raised by an individual rider are logged and the rider is
    recovered, so one faulty rider cannot stop the whole simulation.

    Returns:
        The new tick value.
    """
    tick = get_tick() + 1
    globalvar.set_value("tick", tick)
    for rider in list(get_riders()):
        try:
            rider.move()
        except Exception:  # noqa: BLE001 - recovery path by design
            logger.exception("Error while moving rider R%d", rider.rider_id)
            rider.recover()
    return tick


def save_state(path: str) -> None:
    """Persist system parameters, riders, and order history to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "config": {
            "map_size": MAP_SIZE,
            "cell_size": CELL_SIZE,
            "recruit_cost": RECRUIT_COST,
            "recruit_min_funds": RECRUIT_MIN_FUNDS,
            "rider_speed": RIDER_SPEED,
        },
        "funds": get_funds(),
        "tick": get_tick(),
        "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0) or 0),
        "riders": [rider.to_dict() for rider in get_riders()],
        "orders": [order.to_dict() for order in globalvar.get_list("orders")],
        "pending_orders": [order.id for order in globalvar.get_list("pending_orders")],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)


def load_state(path: str) -> None:
    """Restore system state from a JSON file produced by :func:`save_state`.

    Args:
        path: Source file path.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is malformed.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid state file: {exc}") from exc

    orders = [Order.from_dict(item) for item in data.get("orders", [])]
    orders_by_id = {order.id: order for order in orders}
    riders = [Rider.from_dict(item, orders_by_id) for item in data.get("riders", [])]
    pending = [orders_by_id[i] for i in data.get("pending_orders", []) if i in orders_by_id]

    globalvar.set_value("funds", int(data.get("funds", INITIAL_FUNDS)))
    globalvar.set_value("tick", int(data.get("tick", 0)))
    globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", len(riders))))
    globalvar.set_value("riders", riders)
    globalvar.set_value("orders", orders)
    globalvar.set_value("pending_orders", pending)
    logger.info("State loaded from %s", path)
