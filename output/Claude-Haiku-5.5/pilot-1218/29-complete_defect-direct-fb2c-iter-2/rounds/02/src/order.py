"""Order dispatch: rider selection, assignment and order lifecycle."""

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import system
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    Strategy: closest rider first (Manhattan distance to the restaurant),
    with a load penalty per active order so that work is spread across
    riders (competitive assignment for load balancing). Ties are broken by
    the lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected ``Rider``, or ``None`` if no riders exist.
    """
    riders = system.SystemManager.get_riders()
    if not riders:
        return None
    penalty = system.get_param("load_penalty")
    target_x, target_y = order.res_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        distance = abs(rider.x - target_x) + abs(rider.y - target_y)
        load = sum(1 for o in rider.orders if o.is_active)
        key = (distance + penalty * load, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Create orders, dispatch them to riders and check consistency."""

    def __init__(self) -> None:
        """Create the manager with its own path planner."""
        self.planner = PathPlanner()

    def create_order(self, res_pos: Any, cus_pos: Any) -> Dict[str, Any]:
        """Create, fund and dispatch a new order.

        Args:
            res_pos: Restaurant ``[x, y]``.
            cus_pos: Customer ``[x, y]``.

        Returns:
            Dictionary with keys ``order``, ``new_riders``, ``rider``,
            ``route``, ``distance`` and ``eta_ticks``. ``rider`` is ``None``
            when the order is still waiting for a rider.
        """
        order = Order(res_pos, cus_pos)
        system.SystemManager.register_order(order)
        new_riders = system.SystemManager.add_funds(
            system.get_param("order_fee"))
        system.SystemManager.get_pending().append(order)
        self.dispatch_pending()

        result: Dict[str, Any] = {
            "order": order,
            "new_riders": new_riders,
            "rider": None,
            "route": [],
            "distance": 0,
            "eta_ticks": 0,
        }
        if order.rider_id is not None and order.status != "created":
            rider = system.SystemManager.find_rider(order.rider_id)
            if rider is not None:
                result["rider"] = rider
                result.update(self.estimate_route(rider, order))
        return result

    def estimate_route(self, rider: Rider, order: Order) -> Dict[str, Any]:
        """Estimate the route and time from the rider to the customer.

        Args:
            rider: Assigned rider.
            order: Order being estimated.

        Returns:
            Dictionary with ``route``, ``distance`` and ``eta_ticks``.
        """
        start = (rider.x, rider.y)
        leg_pickup = self.planner.plan(start, order.res_pos)
        leg_delivery = self.planner.plan(order.res_pos, order.cus_pos)
        route = leg_pickup + leg_delivery
        distance = self.planner.path_length(start, route)
        eta = math.ceil(distance / max(1, rider.speed))
        return {"route": route, "distance": distance, "eta_ticks": eta}

    def dispatch_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign queued orders to riders, recruiting when necessary.

        Returns:
            List of (order, rider) pairs assigned during this call.
        """
        assigned: List[Tuple[Order, Rider]] = []
        pending = system.SystemManager.get_pending()
        while pending:
            order = pending[0]
            rider = find_best_rider_for_order(order)
            if rider is None:
                recruited = system.SystemManager.try_recruit()
                if not recruited:
                    break
                rider = find_best_rider_for_order(order)
                if rider is None:
                    break
            pending.pop(0)
            order.assign_to(rider.rider_id)
            assigned.append((order, rider))
        return assigned

    def all_orders(self) -> List[Order]:
        """Return all orders ever created."""
        return list(system.SystemManager.get_orders())

    def check_consistency(self) -> List[str]:
        """Repair inconsistent order/rider state after an error.

        Returns:
            Human-readable list of the repairs performed.
        """
        issues: List[str] = []
        for rider in system.SystemManager.get_riders():
            clean = []
            for order in rider.orders:
                if order.status == "completed" or order.rider_id != rider.rider_id:
                    issues.append(
                        f"Removed order #{order.id} from rider #{rider.rider_id}")
                    continue
                clean.append(order)
            if len(clean) != len(rider.orders):
                rider.orders[:] = clean
            if not rider.orders and rider.state != 0:
                rider._become_idle()
                issues.append(f"Reset rider #{rider.rider_id} to idle")
        pending = system.SystemManager.get_pending()
        for order in list(pending):
            if order.status != "created":
                pending.remove(order)
                issues.append(f"Removed non-pending order #{order.id} from queue")
        if issues:
            logger.warning("Consistency repairs: %s", "; ".join(issues))
        return issues
