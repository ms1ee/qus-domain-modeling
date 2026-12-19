"""Order management: creation, assignment, completion, and rider selection."""

import logging

import globalvar
from config import get_config
from grid import validate_coordinate
from order_model import Order

logger = logging.getLogger(__name__)


class OrderManager:
    """Keeps track of all orders and their lifecycle.

    Attributes:
        orders: Every order created in this session.
        active: Orders currently assigned and not yet delivered.
        history: Completed orders, in completion order.
    """

    def __init__(self):
        self.orders = []
        self.active = []
        self.history = []

    def create_order(self, coords):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the input is not four integers in range 0-800.
        """
        if not isinstance(coords, (list, tuple)) or len(coords) != 4:
            raise ValueError("an order needs four coordinates")
        values = [validate_coordinate(v) for v in coords]
        order = Order((values[0], values[1]), (values[2], values[3]))
        self.orders.append(order)
        logger.info("Order %d created: %s", order.id, order.coordinates)
        return order

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider's queue."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        self.active.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    @staticmethod
    def reject(order):
        """Mark an order that could not be assigned as rejected."""
        order.status = "rejected"
        logger.warning("Order %d rejected: no rider available", order.id)

    def collect_completed(self):
        """Move completed orders from ``active`` to ``history`` and return them."""
        done = [order for order in self.active if order.status == "completed"]
        for order in done:
            self.active.remove(order)
            self.history.append(order)
        return done


def find_best_rider_for_order(order):
    """Select the best rider for ``order``.

    The score is the Manhattan distance from the rider to the restaurant
    plus a load penalty per already-assigned order, so the closest rider
    wins while busy riders are not overloaded. Riders at the per-rider
    order limit are skipped. Ties go to the earlier rider in the list.

    Args:
        order: The Order to assign.

    Returns:
        Rider: The chosen rider, or None if no rider can take the order.
    """
    cfg = get_config()
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= cfg["max_orders_per_rider"]:
            continue
        distance = (abs(rider.x - order.res_pos[0])
                    + abs(rider.y - order.res_pos[1]))
        score = distance + cfg["load_penalty"] * len(rider.orders)
        if best_score is None or score < best_score:
            best = rider
            best_score = score
    return best
