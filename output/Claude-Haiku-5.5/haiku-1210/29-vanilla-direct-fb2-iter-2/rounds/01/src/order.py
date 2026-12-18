"""Order creation, distance-first rider assignment and order bookkeeping."""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 50.0


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Pick the best rider for an order using a distance-first strategy.

    The base cost is the Euclidean distance from the rider to the restaurant:
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    To balance load among competing riders, each already-assigned order adds
    ``LOAD_PENALTY`` to the cost. Riders at ``MAX_ORDERS_PER_RIDER`` are skipped.
    Ties keep the rider earliest in the list (lowest ID).

    Args:
        order: The order needing a rider.

    Returns:
        The selected rider, or None if no rider has spare capacity.
    """
    riders: List["Rider"] = globalvar.get_value("riders", []) or []
    rx_target, ry_target = order.res_pos
    best: Optional["Rider"] = None
    best_score = math.inf
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = math.sqrt((rider.x - rx_target) ** 2 + (rider.y - ry_target) ** 2)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks completion."""

    def create_order(self, res_pos: Any, cus_pos: Any) -> Order:
        """Create an order and register it as pending.

        Args:
            res_pos: Restaurant (x, y) in range 0-800.
            cus_pos: Customer (x, y) in range 0-800.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order %d created: restaurant %s customer %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self) -> List[Order]:
        """Return a copy of the list of orders waiting for a rider.

        Returns:
            List of pending orders.
        """
        return list(globalvar.get_value("pending_orders", []))

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign a pending order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none was available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.refresh_orders()
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def completed_orders(self) -> List[Order]:
        """Return all orders that have been delivered.

        Returns:
            List of completed orders in creation order.
        """
        return [o for o in globalvar.get_value("orders", []) if o.status == "completed"]

    def statistics(self) -> Dict[str, Any]:
        """Compute delivery efficiency statistics.

        Returns:
            Dictionary with counts and averages of time and efficiency.
        """
        done = self.completed_orders()
        times = [o.time_taken for o in done if o.time_taken is not None]
        effs = [o.efficiency for o in done if o.efficiency is not None]
        return {
            "total": len(globalvar.get_value("orders", [])),
            "completed": len(done),
            "pending": len(globalvar.get_value("pending_orders", [])),
            "avg_time": round(sum(times) / len(times), 2) if times else 0.0,
            "avg_efficiency": round(sum(effs) / len(effs), 2) if effs else 0.0,
        }
