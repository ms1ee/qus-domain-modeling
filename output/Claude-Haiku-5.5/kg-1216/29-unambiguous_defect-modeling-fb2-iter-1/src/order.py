"""Order management: creation, assignment, queries and rider selection."""

import logging

import globalvar
from config import setting
from grid import is_valid_coordinate, manhattan
from order_model import Order
from rider import IDLE

LOGGER = logging.getLogger("dispatch")


def find_best_rider_for_order(order):
    """Select the best rider for an order using distance-first scoring with load balancing.

    The score of each eligible rider is ``distance_to_restaurant + load_penalty * active_orders``.
    Riders already at their maximum load are skipped. Ties are broken by rider id.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        The chosen :class:`Rider`, or ``None`` if no rider can accept the order.
    """
    riders = globalvar.get_value("riders", [])
    max_load = int(setting("max_orders_per_rider"))
    penalty = int(setting("load_penalty"))
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = manhattan(rider.position, order.restaurant_pos)
        key = (distance + penalty * load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    Attributes:
        system: The owning :class:`system.SystemManager`.
        orders: All orders created in this session.
    """

    def __init__(self, system):
        """Create an order manager bound to a system manager.

        Args:
            system: The system manager providing riders and recruitment.
        """
        self.system = system
        self.orders = []

    @staticmethod
    def validate_coordinates(values):
        """Validate four integer coordinates.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A list of four integers.

        Raises:
            ValueError: If the length is wrong, a value is not an integer, or out of range.
        """
        if len(values) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        result = []
        for value in values:
            if not is_valid_coordinate(value):
                raise ValueError(f"coordinate {value!r} must be an integer between 0 and 800")
            result.append(int(value))
        return result

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Create and register a new order.

        Args:
            restaurant_x: Restaurant x coordinate (0-800).
            restaurant_y: Restaurant y coordinate (0-800).
            customer_x: Customer x coordinate (0-800).
            customer_y: Customer y coordinate (0-800).

        Returns:
            The new :class:`Order`.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        coords = self.validate_coordinates(
            [restaurant_x, restaurant_y, customer_x, customer_y])
        order = Order([coords[0], coords[1]], [coords[2], coords[3]])
        self.orders.append(order)
        LOGGER.info("Created order %d", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider, recruiting one if no rider is idle.

        Args:
            order: The :class:`Order` to assign.

        Returns:
            Tuple ``(rider, new_rider_added)``. ``rider`` is ``None`` when no
            rider could accept the order; the order is then removed from the list.
        """
        recruited = None
        if not any(r.state == IDLE and not r.orders for r in self.system.riders):
            recruited = self.system.recruit_rider()
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order in self.orders:
                self.orders.remove(order)
            LOGGER.warning("No rider available for order %d", order.id)
            return None, recruited is not None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, recruited is not None

    def get_order(self, order_id):
        """Return the order with the given id, or ``None``."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [order for order in self.orders if not order.is_completed()]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [order for order in self.orders if order.is_completed()]

    def statistics(self):
        """Return aggregate delivery statistics.

        Returns:
            Dictionary with keys ``total``, ``completed``, ``active``,
            ``average_time`` and ``average_efficiency``.
        """
        done = self.completed_orders()
        times = [o.time_taken for o in done if o.time_taken]
        effs = [o.efficiency for o in done if o.efficiency is not None]
        return {
            "total": len(self.orders),
            "completed": len(done),
            "active": len(self.active_orders()),
            "average_time": round(sum(times) / len(times), 2) if times else None,
            "average_efficiency": round(sum(effs) / len(effs), 2) if effs else None,
        }
