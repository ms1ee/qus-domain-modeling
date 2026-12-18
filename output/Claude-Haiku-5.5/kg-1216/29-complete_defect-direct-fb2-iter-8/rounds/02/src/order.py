"""Order management: creation, rider assignment and history tracking."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import globalvar
from grid import manhattan, validate_coord
from order_model import Order

if TYPE_CHECKING:
    from rider import Rider

LOGGER = logging.getLogger(__name__)

# Each queued order adds this many units of penalty, so a rider already
# carrying work is only chosen when it is clearly closer than an idle rider.
LOAD_PENALTY = 100


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the rider that should receive ``order``.

    The primary criterion is the closest rider (Manhattan distance from the
    rider's current position to the restaurant). A load penalty is added per
    assigned order so that work is balanced across riders. Ties are broken by
    the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None when no riders exist yet.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key: tuple[int, int] | None = None
    for rider in riders:
        distance = manhattan(rider.position, order.restaurant_center)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best  # type: ignore[return-value]


class OrderManager:
    """Creates orders, assigns them to riders and keeps the order history."""

    @staticmethod
    def validate_order_coords(coords: list[int] | tuple[int, ...]) -> list[int]:
        """Validate a ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four integer coordinates.

        Returns:
            The validated list of four integers.

        Raises:
            ValueError: If the length or any value is invalid.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        return [validate_coord(v, n) for v, n in zip(coords, names)]

    def create_order(self, coords: list[int] | tuple[int, ...]) -> Order:
        """Create an order from user coordinates and record it in history.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order.
        """
        values = self.validate_order_coords(coords)
        order = Order(tuple(values[:2]), tuple(values[2:]))
        globalvar.get_value("orders").append(order)
        LOGGER.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> "Rider | None":
        """Assign ``order`` to the best rider by appending it to ``rider.orders``.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            LOGGER.warning("No rider available for order %d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def discard_order(self, order: Order) -> None:
        """Remove an order from history, e.g. when it could not be assigned."""
        orders = globalvar.get_value("orders")
        if order in orders:
            orders.remove(order)

    @staticmethod
    def all_orders() -> list[Order]:
        """Return every order recorded in this session."""
        return list(globalvar.get_value("orders", []) or [])

    def completed_orders(self) -> list[Order]:
        """Return the orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
