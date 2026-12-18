"""System state management: funds, riders, simulated clock and dispatch flow."""

import json
import logging
from typing import Any, Dict, List, Optional, Sequence

import config
import globalvar
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise global state: funds, riders, counters, map and order manager."""
    globalvar._init()
    settings = config.load_settings()
    globalvar.set_value("funds", int(settings["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("recruitment_cost", int(settings["recruitment_cost"]))
    globalvar.set_value("orders", [])
    globalvar.set_value("order_manager", OrderManager())
    logger.info("System initialised with funds=%s", settings["initial_funds"])


def is_running() -> bool:
    """Return True while the main loop should keep running."""
    return bool(globalvar.get_value("is_running", False))


def stop() -> None:
    """Request the main loop to terminate."""
    globalvar.set_value("is_running", False)


def get_funds() -> int:
    """Return the current system fund balance."""
    return int(globalvar.get_value("funds") or 0)


def get_riders() -> List[Rider]:
    """Return the list of riders (live list)."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


def get_current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("current_tick") or 0)


def recruit_rider() -> Optional[Rider]:
    """Recruit a new rider if funds and capacity allow.

    Returns:
        The newly created Rider, or None if recruitment was not possible.
    """
    riders = get_riders()
    if len(riders) >= int(config.SETTINGS["max_riders"]):
        logger.warning("Rider capacity reached; recruitment skipped")
        return None
    cost = int(config.SETTINGS["recruitment_cost"])
    funds = get_funds()
    if funds < cost:
        logger.warning("Insufficient funds (%d) to recruit a rider (cost %d)", funds, cost)
        return None
    new_id = int(globalvar.get_value("rider_id_counter") or 0) + 1
    globalvar.set_value("rider_id_counter", new_id)
    globalvar.set_value("funds", funds - cost)
    rider = Rider(new_id)
    riders.append(rider)
    logger.info("Recruited rider %d for %d", new_id, cost)
    return rider


def _has_idle_rider() -> bool:
    """Return True if at least one rider has no assigned orders."""
    return any(not rider.orders for rider in get_riders())


def dispatch_order(coords: Sequence[int]) -> Dict[str, Any]:
    """Create an order, recruit a rider if needed, and assign the order.

    Args:
        coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        A dictionary with keys: "order_id", "restaurant", "customer",
        "new_rider", "rider_id", "speed", "rider_position", "distance",
        "estimated_time", "route".

    Raises:
        ValueError: If the coordinates are invalid.
        RuntimeError: If no rider can serve the order.
    """
    manager: OrderManager = globalvar.get_value("order_manager")
    order = manager.create_order(coords)
    new_rider = False
    try:
        if not _has_idle_rider() and recruit_rider() is not None:
            new_rider = True
        rider = manager.assign_order(order)
        if rider is None:
            if recruit_rider() is not None:
                new_rider = True
            rider = manager.assign_order(order)
        if rider is None:
            raise RuntimeError(
                "No rider is available and funds are insufficient to recruit one."
            )
    except Exception:
        manager.cancel_order(order)
        raise

    route = PathPlanner.plan_route(
        [(rider.x, rider.y), order.restaurant_pos, order.customer_pos],
        rider.speed,
    )
    return {
        "order_id": order.id,
        "restaurant": order.restaurant_pos,
        "customer": order.customer_pos,
        "new_rider": new_rider,
        "rider_id": rider.rider_id,
        "speed": rider.speed,
        "rider_position": (rider.x, rider.y),
        "distance": order.distance,
        "estimated_time": route.estimated_time,
        "route": route,
    }


def tick() -> int:
    """Advance the simulation by one tick.

    Each rider moves once. Operating costs are deducted per rider. An error
    in one rider is logged and does not stop the other riders.

    Returns:
        The new current tick value.
    """
    new_tick = get_current_tick() + 1
    globalvar.set_value("current_tick", new_tick)
    riders = get_riders()
    for rider in list(riders):
        try:
            rider.move()
        except Exception:  # error recovery: keep simulating other riders
            logger.exception("Error while moving rider %d", rider.rider_id)
            rider.state = STATE_IDLE
    cost = int(config.SETTINGS["operating_cost_per_tick"]) * len(riders)
    globalvar.set_value("funds", get_funds() - cost)
    return new_tick


def advance(ticks: int) -> int:
    """Advance the simulation by several ticks.

    Args:
        ticks: Number of ticks to simulate (must be positive).

    Returns:
        The final tick value.
    """
    if ticks <= 0:
        raise ValueError("Number of ticks must be positive.")
    current = get_current_tick()
    for _ in range(ticks):
        current = tick()
    return current


def check_consistency() -> List[str]:
    """Check internal state consistency.

    Returns:
        A list of human-readable issue descriptions; empty if consistent.
    """
    issues: List[str] = []
    riders = get_riders()
    ids = [rider.rider_id for rider in riders]
    for rider_id in sorted({i for i in ids if ids.count(i) > 1}):
        issues.append(f"Duplicate rider id {rider_id}")
    if len(riders) > int(config.SETTINGS["max_riders"]):
        issues.append("Rider count exceeds configured maximum")
    for rider in riders:
        if rider.state != STATE_IDLE and not rider.orders:
            issues.append(f"Rider {rider.rider_id} is busy without orders")
        for order in rider.orders:
            if order.rider_id != rider.rider_id:
                issues.append(
                    f"Order {order.id} is held by rider {rider.rider_id} "
                    f"but records rider {order.rider_id}"
                )
            if order.status == "completed":
                issues.append(f"Completed order {order.id} still in rider {rider.rider_id}'s list")
    return issues


def save_state(path: str = "dispatch_state.json") -> str:
    """Save funds, clock, riders, orders and settings to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    orders = globalvar.get_value("orders") or []
    data = {
        "funds": get_funds(),
        "current_tick": get_current_tick(),
        "rider_id_counter": int(globalvar.get_value("rider_id_counter") or 0),
        "settings": dict(config.SETTINGS),
        "riders": [rider.to_dict() for rider in get_riders()],
        "orders": [order.to_dict() for order in orders],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
    return path
