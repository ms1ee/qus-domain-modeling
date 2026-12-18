"""Order management: creation, rider assignment and load balancing.

``find_best_rider_for_order`` chooses the rider using a distance-first score
(Manhattan distance from the rider to the restaurant) plus a penalty per
already-assigned order, so that work is spread across riders. A new rider is
recruited when no rider is idle and the system can afford one.
"""

import logging
from typing import List, Sequence

from globalvar import get_value
from grid import GridMap, MAP_SIZE
from order_model import Order
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.order")

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 400


def _manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order.

    Strategy:
      1. If there are no riders at all, recruit one (funds may go negative).
      2. If no rider is idle, try to recruit a new one when funds allow.
      3. Otherwise score every rider with spare capacity by
         ``distance_to_restaurant + LOAD_PENALTY * assigned_orders`` and pick
         the lowest score (ties broken by rider id).
      4. If every rider is at capacity, return the least-loaded rider.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider. The caller appends the order to ``rider.orders``.
    """
    manager = get_value("system")
    riders: List[Rider] = get_value("riders") or []

    if not riders:
        if manager is not None:
            recruited = manager.recruit_rider(force=True)
            if recruited is not None:
                return recruited
        raise RuntimeError("No rider available and recruitment is not possible.")

    idle = [r for r in riders if r.state == STATE_IDLE and not r.orders]
    if not idle and manager is not None:
        recruited = manager.recruit_rider()
        if recruited is not None:
            logger.info("Recruited rider %d for order %d", recruited.rider_id, order.id)
            return recruited

    best = None
    best_score = None
    for candidate in riders:
        if len(candidate.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        score = _manhattan((candidate.x, candidate.y), order.res_pos) + LOAD_PENALTY * len(
            candidate.orders
        )
        if (
            best is None
            or score < best_score
            or (score == best_score and candidate.rider_id < best.rider_id)
        ):
            best = candidate
            best_score = score
    if best is None:
        best = min(riders, key=lambda r: (len(r.orders), r.rider_id))
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks their status."""

    def create_order(self, coords: Sequence[int]) -> Order:
        """Validate coordinates, snap them to the grid and register a new order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order (status "pending").

        Raises:
            ValueError: If the input has the wrong length, contains non-integers,
                or lies outside 0-800.
        """
        if len(coords) != 4:
            raise ValueError(
                "An order needs exactly four coordinates: restaurant_x restaurant_y "
                "customer_x customer_y."
            )
        values: List[int] = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("Coordinates must be integers.")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"Coordinate {value} is outside the allowed range 0-{MAP_SIZE}."
                )
            values.append(value)

        grid = get_value("grid_map") or GridMap()
        restaurant = grid.snap_to_intersection(values[0], values[1])
        customer = grid.snap_to_intersection(values[2], values[3])
        grid.register_location(restaurant)
        grid.register_location(customer)

        order = Order(restaurant, customer)
        get_value("orders").append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Rider:
        """Assign an order to the best rider and append it to that rider's list.

        Args:
            order: A pending order.

        Returns:
            The rider the order was assigned to.
        """
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider

    @staticmethod
    def active_orders() -> List[Order]:
        """Return all orders that have not yet been completed."""
        return [o for o in (get_value("orders") or []) if o.status != "completed"]

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created in this session."""
        return list(get_value("orders") or [])
