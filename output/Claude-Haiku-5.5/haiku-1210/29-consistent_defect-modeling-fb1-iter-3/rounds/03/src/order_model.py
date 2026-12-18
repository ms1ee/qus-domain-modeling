"""Order data model."""

import math

from globalvar import get_value, set_value
from grid_map import cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_FIELDS = (
    "id", "restaurant_x", "restaurant_y", "customer_x", "customer_y",
    "status", "rider_id", "start_time", "completion_time", "distance",
    "time_taken", "efficiency",
)


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique order identifier.
        restaurant_x, restaurant_y (int): Pickup grid-cell centre.
        customer_x, customer_y (int): Delivery grid-cell centre.
        status (str): One of created/assigned/picking_up/delivering/completed.
        rider_id (int | None): Assigned rider identifier.
        start_time (int): Tick at which the order was created.
        completion_time (int | None): Tick at which delivery finished.
        distance (float): Straight-line restaurant-to-customer distance.
        time_taken (int | None): Ticks from creation to completion.
        efficiency (float | None): Distance units delivered per tick.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw coordinates.

        Coordinates are converted to the centre of their grid cell using
        ``center = (value // 100) * 100 + 50``.

        Args:
            res_pos: (x, y) restaurant location, range 0-800.
            cus_pos: (x, y) customer location, range 0-800.
        """
        self.id = get_value("order_id_counter", 0) + 1
        set_value("order_id_counter", self.id)
        self.restaurant_x = cell_center(res_pos[0])
        self.restaurant_y = cell_center(res_pos[1])
        self.customer_x = cell_center(cus_pos[0])
        self.customer_y = cell_center(cus_pos[1])
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = get_value("current_tick", 0)
        self.completion_time = None
        self.distance = round(math.hypot(
            self.customer_x - self.restaurant_x,
            self.customer_y - self.restaurant_y), 2)
        self.time_taken = None
        self.efficiency = None

    @property
    def restaurant(self):
        """Return the restaurant grid point as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self):
        """Return the customer grid point as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Assign this order to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulation tick of delivery.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = round(self.distance, 2)
        self.status = STATUS_COMPLETED

    def to_dict(self):
        """Serialise the order to a JSON-compatible dict."""
        return {name: getattr(self, name) for name in _FIELDS}

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from a dict produced by ``to_dict``.

        Args:
            data: Serialised order data.

        Returns:
            Order: Restored order object (no new ID is allocated).
        """
        obj = cls.__new__(cls)
        for name in _FIELDS:
            setattr(obj, name, data.get(name))
        return obj
