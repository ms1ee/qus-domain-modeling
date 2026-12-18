"""Order assignment and dispatch.

Assignment is distance-first: the rider closest (Euclidean) to the restaurant
is chosen, preferring idle riders. Ties are broken by the smaller number of
queued orders to balance load.
"""

import math

import globalvar
from order_model import Order, STATUS_PENDING
from system import SystemManager


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    Idle riders are preferred; if none are idle, all riders are considered.
    The rider with the smallest Euclidean distance to the restaurant wins,
    with ties resolved by fewer assigned orders and then by rider ID.

    Args:
        order (Order): The order to assign.

    Returns:
        Rider: The selected rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    idle = [r for r in riders if r.is_idle()]
    candidates = idle or riders
    rx, ry = order.res_pos
    return min(
        candidates,
        key=lambda r: (math.hypot(r.x - rx, r.y - ry), len(r.orders), r.rider_id),
    )


def assign_order(order):
    """Assign an order to the best rider.

    Args:
        order (Order): The order to assign.

    Returns:
        Rider | None: The rider that received the order, or None if no rider
        is available.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        return None
    order.assign_to(rider.rider_id)
    rider.orders.append(order)
    return rider


def count_pending():
    """Return the number of orders not yet assigned to a rider."""
    return sum(1 for o in globalvar.get_value("orders") or []
               if o.status == STATUS_PENDING)


def _ensure_capacity(pending_count):
    """Recruit riders while funds allow and pending orders exceed idle riders.

    Returns:
        int: Number of riders recruited.
    """
    recruited = 0
    while SystemManager.should_recruit(pending_count):
        SystemManager.recruit_rider()
        recruited += 1
    return recruited


def submit_order(res_pos, cus_pos):
    """Create an order, recruit if needed and assign it.

    Args:
        res_pos (tuple[int, int]): Restaurant (x, y) in 0-800.
        cus_pos (tuple[int, int]): Customer (x, y) in 0-800.

    Returns:
        tuple[Order, Rider | None, bool]: The order, the assigned rider (or
        None) and whether a new rider was recruited.

    Raises:
        ValueError: If coordinates are invalid.
    """
    order = Order(res_pos, cus_pos)
    globalvar.get_value("orders").append(order)
    recruited = _ensure_capacity(count_pending())
    rider = assign_order(order)
    return order, rider, recruited > 0


def dispatch_pending():
    """Retry assignment for every pending order.

    Recruitment rules apply as in ``submit_order``.

    Returns:
        list[Order]: Orders that were assigned during this call.
    """
    pending_orders = [o for o in globalvar.get_value("orders") or []
                      if o.status == STATUS_PENDING]
    if not pending_orders:
        return []
    _ensure_capacity(len(pending_orders))
    assigned = []
    for order in pending_orders:
        if assign_order(order) is not None:
            assigned.append(order)
    return assigned
