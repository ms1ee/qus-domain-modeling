"""Order data model with automatic coordinate normalisation."""

import itertools

from path_planner import snap_to_grid

_id_source = itertools.count(1)


class Order:
    """A food delivery order from a restaurant to a customer.

    Coordinates supplied by the user are clamped to the map and snapped to the
    nearest 100-unit grid point, so restaurant and customer locations always
    sit on streets.

    Attributes:
        id (int): Unique order identifier.
        restaurant_x, restaurant_y (int): Snapped restaurant coordinates.
        customer_x, customer_y (int): Snapped customer coordinates.
        status (str): One of pending, assigned, picked_up, completed, cancelled.
        rider_id (int | None): Assigned rider identifier.
        start_time (int): Simulated tick at which the order was created.
        completion_time (int | None): Tick at which delivery finished.
        distance (float): Distance travelled by the rider for this order.
        time_taken (int | None): ``completion_time - start_time``.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKED_UP = "picked_up"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant position as entered by the user.
            cus_pos: ``(x, y)`` customer position as entered by the user.
            start_time: Simulated tick at creation.
        """
        self.id = next(_id_source)
        self.restaurant_x = snap_to_grid(res_pos[0])
        self.restaurant_y = snap_to_grid(res_pos[1])
        self.customer_x = snap_to_grid(cus_pos[0])
        self.customer_y = snap_to_grid(cus_pos[1])
        self.status = self.PENDING
        self.rider_id = None
        self.start_time = int(start_time)
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None

    @property
    def restaurant_pos(self):
        """Return the snapped restaurant position as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the snapped customer position as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.ASSIGNED

    def mark_picked_up(self):
        """Mark that the rider has collected the order at the restaurant."""
        if self.status != self.COMPLETED:
            self.status = self.PICKED_UP

    def add_distance(self, distance):
        """Accumulate distance travelled by the rider for this order."""
        self.distance += float(distance)

    def complete(self, completion_time):
        """Mark the order completed and compute its time taken.

        Args:
            completion_time: Simulated tick of delivery.
        """
        self.status = self.COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time

    def cancel(self):
        """Cancel the order."""
        self.status = self.CANCELLED

    def is_active(self):
        """Return True while the order is neither completed nor cancelled."""
        return self.status not in (self.COMPLETED, self.CANCELLED)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status})"
