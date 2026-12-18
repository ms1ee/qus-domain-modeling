"""Order data model.

An order is described by the restaurant and customer raw coordinates
``[x, y]`` (0-800). Internally, pickup and drop-off points are converted
to grid cell centers.
"""

import config
import globalvar


class Order:
    """A single food delivery order and its lifecycle data."""

    _next_id = 0

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant location (0-800).
            cus_pos: ``[x, y]`` customer location (0-800).

        Raises:
            ValueError: If either point is malformed or out of range.
        """
        self.res_pos = config.validate_point(res_pos, "restaurant")
        self.cus_pos = config.validate_point(cus_pos, "customer")
        Order._next_id += 1
        self.id = Order._next_id
        self.restaurant_point = config.to_grid_point(*self.res_pos)
        self.customer_point = config.to_grid_point(*self.cus_pos)
        self.status = "created"
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick") or 0
        self.pickup_tick = None
        self.finish_tick = None
        self.time_taken = None
        self.distance = (
            abs(self.restaurant_point[0] - self.customer_point[0])
            + abs(self.restaurant_point[1] - self.customer_point[1])
        )

    def assign_to(self, rider_id):
        """Mark this order as assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant.

        Args:
            tick: Simulated time of the pickup.
        """
        self.pickup_tick = tick
        self.status = "delivering"

    def complete(self, tick):
        """Record completion of the delivery.

        Args:
            tick: Simulated time of the delivery.
        """
        self.status = "completed"
        self.finish_tick = tick
        self.time_taken = tick - self.start_tick

    def efficiency(self):
        """Return distance units covered per tick, or None if unfinished."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "restaurant_point": list(self.restaurant_point),
            "customer_point": list(self.customer_point),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "finish_tick": self.finish_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }

    @classmethod
    def reset_ids(cls):
        """Reset the order ID counter (intended for tests and resets)."""
        cls._next_id = 0
