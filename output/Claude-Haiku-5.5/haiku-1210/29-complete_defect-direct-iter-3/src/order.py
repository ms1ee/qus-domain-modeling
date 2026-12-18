"""Order management: creation, rider matching, and cancellation."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

DEFAULT_MAX_LOAD = 3
DEFAULT_LOAD_PENALTY = 200


def _config_value(key, default):
    """Read a configuration parameter from globalvar with a fallback."""
    config = globalvar.get_value("config") or {}
    return config.get(key, default)


def find_best_rider_for_order(order):
    """Choose the best rider for an order using distance-first matching.

    Each candidate's score is its Manhattan distance to the restaurant plus
    a load penalty per already-queued order, which balances work across
    riders. Riders already at the maximum load are skipped.

    Args:
        order: The Order that needs a rider.

    Returns:
        The best Rider, or None when no rider is available. (The interface
        names the return type Rider; None signals that no candidate exists.)
    """
    riders = globalvar.get_value("riders") or []
    max_load = int(_config_value("max_orders_per_rider", DEFAULT_MAX_LOAD))
    penalty = int(_config_value("load_penalty", DEFAULT_LOAD_PENALTY))

    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = PathPlanner.manhattan(rider.position, order.res_center)
        key = (distance + load * penalty, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key

    if best is None:
        logger.info("No rider available for order #%d.", order.id)
    return best


class OrderManager:
    """Creates, assigns, cancels and tracks orders."""

    def __init__(self, system):
        """Bind the manager to the system and the shared order history.

        Args:
            system: The SystemManager that owns funds and riders.
        """
        self.system = system
        history = globalvar.get_value("orders")
        if history is None:
            history = []
            globalvar.set_value("orders", history)
        self.history = history

    def create_order(self, coords):
        """Create and record an order from ``[rx, ry, cx, cy]``.

        Args:
            coords: Sequence of four integers in 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the input shape or coordinates are invalid.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        tick = int(globalvar.get_value("tick", 0) or 0)
        order = Order(list(coords[0:2]), list(coords[2:4]), created_tick=tick)
        self.history.append(order)
        logger.info("Created order #%d.", order.id)
        return order

    def assign(self, order):
        """Assign an order to the best available rider.

        Args:
            order: A pending Order.

        Returns:
            The Rider that received the order, or None if none was free.

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != Order.STATUS_PENDING:
            raise ValueError(f"order #{order.id} is not pending")
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d.",
                    order.id, rider.rider_id)
        return rider

    def cancel(self, order):
        """Cancel an order that could not be assigned.

        Args:
            order: The Order to cancel.
        """
        order.cancel()
        logger.info("Order #%d cancelled.", order.id)

    def completed_orders(self):
        """Return all orders whose status is completed."""
        return [o for o in self.history
                if o.status == Order.STATUS_COMPLETED]
