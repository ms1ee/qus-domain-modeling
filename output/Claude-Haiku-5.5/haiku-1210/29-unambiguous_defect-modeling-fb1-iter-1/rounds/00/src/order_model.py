"""Order data model.

An order is a restaurant -> customer delivery request. Coordinates are stored
after snapping to street intersections.
"""

from globalvar import get_value, set_value


def allocate_order_id():
    """Return the next unique order id and advance the counter.

    Returns:
        int: A unique positive order identifier.
    """
    next_id = int(get_value("nextOrderId", 1))
    set_value("nextOrderId", next_id + 1)
    return next_id


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple): Restaurant location ``(x, y)``.
        cus_pos (tuple): Customer location ``(x, y)``.
        raw_input (tuple | None): Coordinates as typed by the user.
        start_time (int): Tick at which the order was created.
        distance (float): Planned route distance in units.
        time_taken (int): Ticks from creation to completion.
        completion_time (int | None): Tick at which delivery finished.
        status (str): "pending", "assigned", "picking_up", "delivering",
            or "completed".
        rider_id (int | None): Assigned rider identifier.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a new pending order.

        Args:
            res_pos: Restaurant location as a 2-item sequence.
            cus_pos: Customer location as a 2-item sequence.
        """
        self.id = allocate_order_id()
        self.res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.raw_input = None
        self.start_time = int(get_value("currentTick", 0))
        self.distance = 0.0
        self.time_taken = 0
        self.completion_time = None
        self.status = "pending"
        self.rider_id = None

    def assign_to(self, rider_id):
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picking_up(self):
        """Mark the order as being picked up."""
        self.status = "picking_up"

    def mark_delivering(self):
        """Mark the order as being delivered."""
        self.status = "delivering"

    def complete(self, tick):
        """Mark the order completed and compute timing statistics.

        Args:
            tick: Simulation tick at which the customer received the order.
        """
        self.status = "completed"
        self.completion_time = int(tick)
        self.time_taken = max(0, int(tick) - self.start_time)

    def efficiency(self):
        """Return delivery efficiency as distance units per tick.

        Returns:
            float: ``distance / time_taken``, or 0.0 when no time elapsed.
        """
        if self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_input": list(self.raw_input) if self.raw_input else None,
            "start_time": self.start_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "status": self.status,
            "rider_id": self.rider_id,
            "efficiency": round(self.efficiency(), 4),
        }
