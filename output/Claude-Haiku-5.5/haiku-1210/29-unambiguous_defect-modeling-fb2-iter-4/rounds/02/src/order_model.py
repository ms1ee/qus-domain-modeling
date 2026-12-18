"""Order data model: coordinates, lifecycle state and delivery metrics."""

import itertools

import globalvar
from grid_map import manhattan, to_cell_center

ORDER_STATUS_PENDING = "pending"
ORDER_STATUS_ASSIGNED = "assigned"
ORDER_STATUS_PICKING_UP = "picking_up"
ORDER_STATUS_DELIVERING = "delivering"
ORDER_STATUS_COMPLETED = "completed"
ORDER_STATUS_REJECTED = "rejected"

_ORDER_IDS = itertools.count(1)


def sync_order_ids(max_id):
    """Make future order IDs continue after ``max_id``.

    Args:
        max_id: Highest order ID already in use.
    """
    global _ORDER_IDS
    _ORDER_IDS = itertools.count(int(max_id) + 1)


def parse_point(value):
    """Parse a two-element coordinate sequence into integers.

    Args:
        value: Sequence ``[x, y]``.

    Returns:
        tuple[int, int]: Parsed coordinates.

    Raises:
        ValueError: If the value is not two integer-convertible items.
    """
    try:
        return int(value[0]), int(value[1])
    except (TypeError, ValueError, IndexError) as exc:
        raise ValueError("Coordinates must be two integers.") from exc


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_pos: Restaurant cell-centre ``(x, y)``.
        customer_pos: Customer cell-centre ``(x, y)``.
        status: Lifecycle status string; ``"completed"`` after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which delivery finished.
        distance: Manhattan distance restaurant to customer (float).
        time_taken: Ticks from creation to completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and transform coordinates to grid cell centres.

        Args:
            res_pos: Restaurant input coordinates ``[x, y]`` (0-800).
            cus_pos: Customer input coordinates ``[x, y]`` (0-800).
        """
        res_x, res_y = parse_point(res_pos)
        cus_x, cus_y = parse_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.restaurant_pos = to_cell_center(res_x, res_y)
        self.customer_pos = to_cell_center(cus_x, cus_y)
        self.status = ORDER_STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.pickup_time = None
        self.completion_time = None
        self.distance = float(manhattan(self.restaurant_pos, self.customer_pos))
        self.time_taken = None

    @property
    def order_id(self):
        """Return the order identifier (alias of ``id``)."""
        return self.id

    @property
    def restaurant_x(self):
        """Return the restaurant x coordinate."""
        return self.restaurant_pos[0]

    @property
    def restaurant_y(self):
        """Return the restaurant y coordinate."""
        return self.restaurant_pos[1]

    @property
    def customer_x(self):
        """Return the customer x coordinate."""
        return self.customer_pos[0]

    @property
    def customer_y(self):
        """Return the customer y coordinate."""
        return self.customer_pos[1]

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_STATUS_ASSIGNED

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant and switch to delivering.

        Args:
            tick: Current simulation tick.
        """
        self.pickup_time = tick
        self.status = ORDER_STATUS_DELIVERING

    def mark_completed(self, tick):
        """Finalize the order: completion time, duration and status.

        Args:
            tick: Current simulation tick.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = ORDER_STATUS_COMPLETED

    def to_dict(self):
        """Serialize the order to a JSON-compatible dictionary.

        Returns:
            dict: Attribute snapshot.
        """
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Order: Restored order object.
        """
        order = cls.__new__(cls)
        order.__dict__.update(data)
        order.restaurant_pos = tuple(data["restaurant_pos"])
        order.customer_pos = tuple(data["customer_pos"])
        return order
