"""Order data model for the food delivery simulator.

An order carries a restaurant (pickup) location and a customer (drop-off)
location. Input coordinates are converted to the top-left corner of their
100x100 grid cell so that every stop lies on an intersection of streets.
"""

import itertools

from globalvar import get_value

MAP_MIN = 0
MAP_MAX = 800
CELL_SIZE = 100

_order_id_counter = itertools.count(1)


def snap_to_grid(value):
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values outside the map are clamped to the range 0-800 first.

    Args:
        value: Raw integer coordinate.

    Returns:
        Grid-aligned coordinate (a multiple of 100).
    """
    value = max(MAP_MIN, min(MAP_MAX, int(value)))
    return (value // CELL_SIZE) * CELL_SIZE


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier.
        raw: Original input ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
        restaurant: Grid-aligned ``(x, y)`` of the restaurant.
        customer: Grid-aligned ``(x, y)`` of the customer.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to delivery.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Sequence ``(x, y)`` of the restaurant, range 0-800.
            cus_pos: Sequence ``(x, y)`` of the customer, range 0-800.

        Raises:
            ValueError: If either position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Each position must contain exactly two coordinates.")
        self.id = next(_order_id_counter)
        self.raw = [int(res_pos[0]), int(res_pos[1]),
                    int(cus_pos[0]), int(cus_pos[1])]
        self.restaurant = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.customer = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.start_time = get_value("tick", 0)
        self.pickup_time = None
        self.complete_time = None
        self.distance = (abs(self.customer[0] - self.restaurant[0])
                         + abs(self.customer[1] - self.restaurant[1]))
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the rider this order has been assigned to.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Current simulation tick at delivery.
        """
        self.status = "completed"
        self.complete_time = tick
        self.time_taken = max(1, tick - self.start_time)
        self.efficiency = round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "raw": list(self.raw),
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
