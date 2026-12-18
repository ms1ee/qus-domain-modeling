"""Order data model with coordinate normalisation and lifecycle tracking."""

import itertools

from globalvar import get_value
from path_planner import GridPoint, manhattan, snap_point

_order_ids = itertools.count(1)

IDLE_STATE = 0


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        restaurant (GridPoint): Restaurant grid point (cell top-left).
        customer (GridPoint): Customer grid point (cell top-left).
        status (str): "created", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id (int | None): Assigned rider identifier.
        start_time (int): Tick at which the order was created.
        complete_time (int | None): Tick at which delivery finished.
        time_taken (int | None): Ticks from creation to completion.
        efficiency (float | None): Distance units per tick after completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert coordinates to grid cell corners.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates (0-800 range).
            cus_pos: ``(x, y)`` customer coordinates (0-800 range).
        """
        rx, ry = res_pos
        cx, cy = cus_pos
        self.id = next(_order_ids)
        self.restaurant = GridPoint(*snap_point(int(rx), int(ry)))
        self.customer = GridPoint(*snap_point(int(cx), int(cy)))
        self.status = "created"
        self.rider_id = None
        self.start_time = get_value("tick", 0)
        self.complete_time = None
        self.time_taken = None
        self.efficiency = None

    @property
    def distance(self):
        """Manhattan distance from restaurant to customer in map units."""
        return manhattan(self.restaurant, self.customer)

    @property
    def completion_time(self):
        """Tick at which the order was completed (alias of complete_time)."""
        return self.complete_time

    @property
    def end_time(self):
        """Tick at which the order was completed (alias of complete_time)."""
        return self.complete_time

    @property
    def delivery_efficiency(self):
        """Distance units per tick (alias of efficiency)."""
        return self.efficiency

    def assign_to(self, rider_id):
        """Record that the order has been assigned to ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_completed(self, time):
        """Finish the order, record statistics and release the assigned rider.

        When the assigned rider has no remaining active orders it is set to
        the idle state, releasing the resource.

        Args:
            time: Tick at which the delivery was completed.
        """
        self.status = "completed"
        self.complete_time = time
        self.time_taken = max(0, time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = 0.0
        self._release_rider()

    def _release_rider(self):
        """Set the assigned rider to idle when it has no active orders."""
        if self.rider_id is None:
            return
        for rider in get_value("riders", []) or []:
            if rider.rider_id != self.rider_id:
                continue
            if not rider.active_orders():
                rider.state = IDLE_STATE
                rider.special_case = False
                rider.wait_ticks = 0
            return

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
