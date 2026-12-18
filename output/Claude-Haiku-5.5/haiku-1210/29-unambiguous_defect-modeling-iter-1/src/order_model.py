"""Order data model."""

import constants as C
import globalvar


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Pickup location (grid intersection).
        customer_x, customer_y: Drop-off location (grid intersection).
        status: One of pending, assigned, delivering, completed.
        rider_id: Identifier of the assigned rider or None.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick when delivery finished or None.
        distance: Total travelled distance (map units) for this order.
        time_taken: Ticks between start and completion or None.
    """

    def __init__(self, res_pos, cus_pos, order_id=0):
        """Create an order.

        Args:
            res_pos: Restaurant position ``(x, y)``.
            cus_pos: Customer position ``(x, y)``.
            order_id: Identifier assigned by the OrderManager.
        """
        self.id = int(order_id)
        self.restaurant_x, self.restaurant_y = int(res_pos[0]), int(res_pos[1])
        self.customer_x, self.customer_y = int(cus_pos[0]), int(cus_pos[1])
        self.status = C.ORDER_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("simulated_time", 0)
        self.completion_time = None
        self.distance = 0
        self.time_taken = None

    @property
    def restaurant_pos(self):
        """Restaurant position as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Customer position as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = C.ORDER_ASSIGNED

    def mark_picked_up(self):
        """Mark the order as picked up and on its way to the customer."""
        self.status = C.ORDER_DELIVERING

    def add_distance(self, amount):
        """Accumulate travelled distance for this order."""
        self.distance += int(amount)

    def complete(self, completion_time):
        """Mark the order as delivered and compute its timing data.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.status = C.ORDER_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)

    @property
    def efficiency(self):
        """Distance travelled per tick, or 0.0 if not yet completed."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
