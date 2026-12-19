"""Order data model."""

import itertools

import globalvar
from grid import cell_center, validate_coordinate


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        res_raw, cus_raw: Raw input (restaurant, customer) coordinates.
        res_pos, cus_pos: Grid cell centres used for navigation.
        status: "pending", "assigned", "picking_up", "delivering",
            "completed", or "rejected".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, or None.
        time_taken: Ticks from creation to delivery, or None.
        distance: Units travelled by the rider for this order.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates in 0-800.
            cus_pos: (x, y) customer coordinates in 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("each location needs exactly two coordinates")
        self.res_raw = (validate_coordinate(res_pos[0]), validate_coordinate(res_pos[1]))
        self.cus_raw = (validate_coordinate(cus_pos[0]), validate_coordinate(cus_pos[1]))
        self.id = next(Order._id_counter)
        self.res_pos = cell_center(*self.res_raw)
        self.cus_pos = cell_center(*self.cus_raw)
        self.status = "pending"
        self.rider_id = None
        self.start_time = globalvar.get_value("current_tick", 0)
        self.completion_time = None
        self.time_taken = None
        self.distance = 0

    @property
    def coordinates(self):
        """Input format list: [restaurant_x, restaurant_y, customer_x, customer_y]."""
        return [*self.res_raw, *self.cus_raw]

    def assign_to(self, rider_id):
        """Record that this order is assigned to the rider ``rider_id``.

        The caller is responsible for appending the order to ``rider.orders``.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "coordinates": self.coordinates,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }
