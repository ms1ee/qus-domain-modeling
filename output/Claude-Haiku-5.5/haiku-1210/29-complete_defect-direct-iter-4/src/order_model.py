"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with integer coordinates in the range 0-800. Positions are
converted to grid cell centres for routing.
"""

import logging

import globalvar
import grid

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _current_tick():
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant ``(x, y)`` as entered by the user.
        cus_pos: Customer ``(x, y)`` as entered by the user.
        res_cell: Restaurant grid cell centre.
        cus_cell: Customer grid cell centre.
        status: One of pending, assigned, picking_up, delivering,
            completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        completed_tick: Tick at which delivery finished.
        distance: Total distance travelled by the rider (map units).
        time_taken: Ticks between creation and completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant location (0-800).
            cus_pos: ``[x, y]`` customer location (0-800).

        Raises:
            ValueError: If a coordinate is invalid.
        """
        self.res_pos = grid.validate_point(res_pos)
        self.cus_pos = grid.validate_point(cus_pos)
        self.id = globalvar.next_id("order_id_counter")
        self.res_cell = grid.snap_to_center(*self.res_pos)
        self.cus_cell = grid.snap_to_center(*self.cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = _current_tick()
        self.assigned_tick = None
        self.completed_tick = None
        self.distance = 0
        self.time_taken = None
        logger.info("Order %d created: %s -> %s", self.id,
                    self.res_pos, self.cus_pos)

    @classmethod
    def from_list(cls, values):
        """Create an order from a 4-element list.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            Order: The new order.

        Raises:
            ValueError: If the list is malformed or out of range.
        """
        if not isinstance(values, (list, tuple)) or len(values) != 4:
            raise ValueError("order must be [rx, ry, cx, cy]")
        return cls(values[0:2], values[2:4])

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _current_tick()

    def set_status(self, status):
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def add_distance(self, units):
        """Add travelled distance to the order.

        Args:
            units: Distance in map units.
        """
        self.distance += int(units)

    def complete(self, tick):
        """Mark the order as completed and record efficiency data.

        Args:
            tick: Tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        self.time_taken = max(0, tick - self.start_tick)
        logger.info("Order %d completed at tick %d", self.id, tick)

    def is_active(self):
        """Return True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    @property
    def efficiency(self):
        """Distance travelled per tick, or 0 if not completed."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
