"""Order data model: coordinates, lifecycle and delivery statistics."""

import itertools

import globalvar

_ORDER_IDS = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

MAP_MAX = 799  # largest coordinate that still lies inside the last cell


def grid_center(value: int) -> int:
    """Convert a raw coordinate to the centre of its 100-unit grid cell.

    Implements ``center = (value // 100) * 100 + 50`` (PRD section 3.4), with
    the value clamped to the map range so that the result stays inside the
    8x8 grid.

    Args:
        value: Raw coordinate (0-1000).

    Returns:
        The cell centre coordinate.
    """
    clamped = min(max(int(value), 0), MAP_MAX)
    return (clamped // 100) * 100 + 50


def grid_center_point(x: int, y: int) -> tuple:
    """Convert an ``(x, y)`` point to its grid cell centre.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return grid_center(x), grid_center(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        status: pending, assigned, picking_up, delivering or completed.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick when the order was created.
        assigned_time: Tick when the order was assigned, or None.
        complete_time: Tick when the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance per tick for the delivery, or None.
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order and convert its coordinates to grid cell centres.

        Args:
            res_pos: Restaurant ``(x, y)`` as entered by the user.
            cus_pos: Customer ``(x, y)`` as entered by the user.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = grid_center_point(*self.raw_res_pos)
        self.cus_pos = grid_center_point(*self.raw_cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("sim_time", 0)
        self.assigned_time = None
        self.complete_time = None
        self.distance = (abs(self.cus_pos[0] - self.res_pos[0])
                         + abs(self.cus_pos[1] - self.res_pos[1]))
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = globalvar.get_value("sim_time", 0)

    def complete(self, time=None) -> None:
        """Mark the order as delivered and record efficiency statistics.

        Args:
            time: Tick at which the delivery was completed. Defaults to the
                current simulation tick when omitted.
        """
        if time is None:
            time = globalvar.get_value("sim_time", 0)
        self.status = STATUS_COMPLETED
        self.complete_time = time
        self.time_taken = max(time - self.start_time, 0)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = None

    def is_active(self) -> bool:
        """Return True if the order is not yet completed."""
        return self.status != STATUS_COMPLETED

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
