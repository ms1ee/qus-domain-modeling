"""Order creation, distance-first rider assignment and order lifecycle helpers."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Sequence

import globalvar
from config import LOAD_PENALTY, MAX_ORDERS_PER_RIDER
from order_model import Order
from path_planner import manhattan, snap_to_lattice

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def to_grid_point(x: int, y: int) -> tuple:
    """Convert raw input coordinates into a valid street intersection.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Snapped (x, y) tuple.
    """
    return (snap_to_lattice(x), snap_to_lattice(y))


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order`` using a distance-first score.

    Score = distance from rider to restaurant + LOAD_PENALTY * queued orders.
    Idle riders therefore win over busy riders that are close by, which
    balances load across the pool. Riders at the queue limit are skipped.
    Ties are broken by the lower rider id.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None if no rider can accept the order.
    """
    best: Optional["Rider"] = None
    best_key = None
    for rider in globalvar.get_value("riders", []):
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan(rider.position, order.res_pos)
        score = distance + len(rider.orders) * LOAD_PENALTY
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


def estimate_ticks(rider: "Rider", order: Order) -> int:
    """Estimate ticks needed for ``rider`` to deliver ``order``.

    Args:
        rider: Rider that would receive the order.
        order: The order.

    Returns:
        Ceiling of total travel distance divided by the rider speed.
    """
    total = manhattan(rider.position, order.res_pos) + order.distance
    return math.ceil(total / max(1, rider.speed))


class OrderManager:
    """Creates, assigns, cancels and reports on orders."""

    @property
    def orders(self) -> List[Order]:
        """Live list of all orders stored in the global variable store."""
        return globalvar.get_value("orders", [])

    def all_orders(self) -> List[Order]:
        """Return a copy of all orders."""
        return list(self.orders)

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return completed orders."""
        return [o for o in self.orders if o.status == "completed"]

    def create_order(self, restaurant_x: int, restaurant_y: int,
                     customer_x: int, customer_y: int) -> Order:
        """Create an order from raw coordinates.

        Args:
            restaurant_x: Restaurant x coordinate.
            restaurant_y: Restaurant y coordinate.
            customer_x: Customer x coordinate.
            customer_y: Customer y coordinate.

        Returns:
            The newly created Order (already stored in the order list).
        """
        res_pos = to_grid_point(restaurant_x, restaurant_y)
        cus_pos = to_grid_point(customer_x, customer_y)
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("created order %d %s -> %s", order.id, res_pos, cus_pos)
        return order

    def assign(self, order: Order, rider: "Rider") -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's queue.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("assigned order %d to rider %d", order.id, rider.rider_id)

    def dispatch(self, order: Order) -> Optional["Rider"]:
        """Find the best rider for ``order`` and assign it.

        Args:
            order: Order to dispatch.

        Returns:
            The assigned rider, or None if no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is not None:
            self.assign(order, rider)
        return rider

    def cancel(self, order: Order) -> None:
        """Remove an order that could not be dispatched.

        Args:
            order: Order to remove.
        """
        if order in self.orders:
            self.orders.remove(order)
        logger.warning("cancelled order %d", order.id)

    def completed_ids(self, orders: Sequence[Order]) -> List[int]:
        """Return the ids of the given orders.

        Args:
            orders: Orders to list.

        Returns:
            List of order ids.
        """
        return [o.id for o in orders]
