"""Order creation, rider assignment, and dispatch logic."""

import logging

from globalvar import get_value
from order_model import Order
from path_planner import manhattan

DEFAULT_LOAD_PENALTY = 150

logger = logging.getLogger(__name__)


class OrderError(Exception):
    """Raised when an order cannot be dispatched."""


def _config(key, default):
    """Return a configuration value, falling back to ``default``."""
    config = get_value("config") or {}
    return config.get(key, default)


def find_best_rider_for_order(order):
    """Choose the best rider for an order using a distance-first strategy.

    Each rider is scored as ``distance(rider, restaurant) + load_penalty *
    number_of_assigned_orders``. The rider with the lowest score wins, and
    ties go to the lower rider ID. Idle riders are closest-first, while busy
    riders must be meaningfully closer to be preferred, which balances load.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None when no riders exist.
    """
    riders = get_value("riders") or []
    if not riders:
        return None
    penalty = int(_config("load_penalty", DEFAULT_LOAD_PENALTY))
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_node)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, stores them, and dispatches them to riders.

    Attributes:
        system: The SystemManager that owns funds and recruitment.
    """

    def __init__(self, system):
        """Bind the manager to a system instance.

        Args:
            system: SystemManager used for funds and recruitment.
        """
        self.system = system

    def create_order(self, res_pos, cus_pos):
        """Create an order and store it in the global order list.

        Args:
            res_pos: ``(x, y)`` restaurant coordinate in 0-800.
            cus_pos: ``(x, y)`` customer coordinate in 0-800.

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        get_value("orders").append(order)
        logger.info("Order #%d created", order.id)
        return order

    def dispatch_order(self, order):
        """Collect the order fee, recruit if funded, and assign a rider.

        Args:
            order: An Order in the ``created`` state.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            OrderError: If no rider is available for the order.
        """
        self.system.add_funds(int(_config("order_fee", 100)))
        new_riders = self.system.check_recruitment()
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "rejected"
            logger.error("No rider available for order #%d", order.id)
            raise OrderError("no rider is available to take this order")
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider, bool(new_riders)

    @staticmethod
    def active_orders():
        """Return orders that are neither completed nor rejected."""
        return [o for o in get_value("orders") or []
                if o.status not in ("completed", "rejected")]

    @staticmethod
    def completed_orders():
        """Return completed orders."""
        return [o for o in get_value("orders") or [] if o.status == "completed"]
