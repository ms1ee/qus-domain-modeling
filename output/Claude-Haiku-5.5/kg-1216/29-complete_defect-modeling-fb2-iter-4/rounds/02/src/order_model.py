"""Order data model: coordinates, lifecycle status and timing data."""

import globalvar
from location import Location

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _next_order_id():
    """Issue the next unique order id from the global registry.

    Returns:
        Integer order id starting at 1.
    """
    value = (globalvar.get_value("order_counter", 0) or 0) + 1
    globalvar.set_value("order_counter", value)
    return value


def _unpack_point(point, label):
    """Unpack a two-element coordinate sequence.

    Args:
        point: Sequence ``[x, y]`` or tuple.
        label: Name used in error messages.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the sequence does not contain exactly two items.
    """
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a pair of coordinates") from exc
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant: Location of the restaurant (cell centre).
        customer: Location of the customer (cell centre).
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished (None if open).
        distance: Total distance travelled by the rider for this order.
        time_taken: Ticks between creation and completion (None if open).
        status: One of the STATUS_* strings; "completed" after delivery.
        rider_id: Identifier of the assigned rider (None if unassigned).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in range 0-800.
            cus_pos: ``[customer_x, customer_y]`` in range 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        res_x, res_y = _unpack_point(res_pos, "restaurant position")
        cus_x, cus_y = _unpack_point(cus_pos, "customer position")
        self.restaurant = Location(res_x, res_y)
        self.customer = Location(cus_x, cus_y)
        self.id = _next_order_id()
        self.start_time = globalvar.get_value("simulated_time", 0) or 0
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.status = STATUS_PENDING
        self.rider_id = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def set_status(self, status):
        """Update the lifecycle status of the order.

        Args:
            status: One of the STATUS_* constants.
        """
        self.status = status

    def add_distance(self, distance):
        """Accumulate distance travelled by the rider for this order.

        Args:
            distance: Non-negative distance in map units.
        """
        self.distance += distance

    def complete(self, completion_time):
        """Mark the order as delivered and compute efficiency data.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time

    def is_active(self):
        """Return True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "restaurant": self.restaurant.to_dict(),
            "customer": self.customer.to_dict(),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"rider_id={self.rider_id})")
