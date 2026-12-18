"""Order data model.

An order is described by a restaurant (pickup) location and a customer
(delivery) location, both expressed as integer ``(x, y)`` points on the map.
Positions are automatically snapped to the nearest street intersection so that
every target can be reached along the street grid.
"""

import itertools

from geo import manhattan, snap_to_intersection

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

_ID_COUNTER = itertools.count(1)


def _snap_point(point):
    """Return ``point`` as an ``(x, y)`` tuple snapped to street intersections."""
    return (
        snap_to_intersection(int(point[0])),
        snap_to_intersection(int(point[1])),
    )


class Order:
    """A single food delivery order.

    Snake_case attributes are the primary API; camelCase aliases
    (``orderId``, ``startTime``, ``timeTaken``, ``completionTime``, ``riderId``)
    are provided for compatibility with the domain model.
    """

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create a new pending order.

        Args:
            res_pos: ``(x, y)`` of the restaurant (pickup point). Snapped to the
                nearest street intersection.
            cus_pos: ``(x, y)`` of the customer (delivery point). Snapped to the
                nearest street intersection.
            start_time: Simulated tick at which the order was created.
        """
        self.id = next(_ID_COUNTER)
        self.res_pos = _snap_point(res_pos)
        self.cus_pos = _snap_point(cus_pos)
        self.start_time = int(start_time)
        self.rider_id = None
        self.status = STATUS_PENDING
        self.distance = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken = 0
        self.completion_time = None

    # ----- camelCase aliases ------------------------------------------
    @property
    def orderId(self):
        """Alias of :attr:`id`."""
        return self.id

    @property
    def riderId(self):
        """Alias of :attr:`rider_id`."""
        return self.rider_id

    @riderId.setter
    def riderId(self, value):
        self.rider_id = value

    @property
    def startTime(self):
        """Alias of :attr:`start_time`."""
        return self.start_time

    @startTime.setter
    def startTime(self, value):
        self.start_time = int(value)

    @property
    def timeTaken(self):
        """Alias of :attr:`time_taken`."""
        return self.time_taken

    @timeTaken.setter
    def timeTaken(self, value):
        self.time_taken = int(value)

    @property
    def completionTime(self):
        """Alias of :attr:`completion_time`."""
        return self.completion_time

    @completionTime.setter
    def completionTime(self, value):
        self.completion_time = value

    # ----- behaviour ----------------------------------------------------
    def assign_to(self, rider_id):
        """Record that the order has been assigned to the rider ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered at simulated time ``tick``.

        Records the completion time and the total time taken since creation.
        """
        self.completion_time = int(tick)
        self.time_taken = max(0, int(tick) - self.start_time)
        self.status = STATUS_COMPLETED

    @property
    def delivery_efficiency(self):
        """Distance covered per tick (0.0 if the order is not completed)."""
        if self.status != STATUS_COMPLETED or self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    def to_list(self):
        """Return the order as ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        return [self.res_pos[0], self.res_pos[1], self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "coordinates": self.to_list(),
            "start_time": self.start_time,
            "rider_id": self.rider_id,
            "status": self.status,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
        }
