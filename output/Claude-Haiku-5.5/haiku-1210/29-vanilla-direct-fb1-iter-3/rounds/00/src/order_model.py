"""Order data model."""

import itertools
from typing import Any, Dict, Optional, Sequence

import globalvar
from grid import Point, to_grid_point, validate_coordinate

_ORDER_ID_SEQUENCE = itertools.count(1)


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant location (grid cell centre).
        cus_pos: Customer location (grid cell centre).
        status: One of "pending", "assigned", "picking_up",
            "delivering", "completed".
        rider_id: Id of the assigned rider or None.
        start_time: Simulated tick when the order was created.
        picked_up_time: Tick when the rider reached the restaurant.
        completion_time: Tick when the order was delivered.
        time_taken: Ticks between creation and completion.
        distance: Distance travelled by the rider for this order.
        efficiency: Distance divided by time taken.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates in the range 0-800.
            cus_pos: ``(x, y)`` customer coordinates in the range 0-800.

        Raises:
            ValueError: If the sequences do not contain exactly two values.
            TypeError: If a coordinate is not an integer.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Order positions must be (x, y) pairs")
        rx = validate_coordinate(res_pos[0], "restaurant_x")
        ry = validate_coordinate(res_pos[1], "restaurant_y")
        cx = validate_coordinate(cus_pos[0], "customer_x")
        cy = validate_coordinate(cus_pos[1], "customer_y")

        self.id: int = next(_ORDER_ID_SEQUENCE)
        self.raw_input = (rx, ry, cx, cy)
        self.res_pos: Point = to_grid_point(rx, ry)
        self.cus_pos: Point = to_grid_point(cx, cy)
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("current_time") or 0)
        self.picked_up_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.start_odometer: int = 0

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def start_pickup(self, odometer: int) -> None:
        """Mark the rider as en route to the restaurant."""
        self.status = "picking_up"
        self.start_odometer = odometer

    def start_delivery(self, now: int) -> None:
        """Mark the rider as having picked up the food and heading out."""
        self.status = "delivering"
        self.picked_up_time = now

    def mark_completed(self, now: int, odometer: int) -> None:
        """Mark the order as delivered and compute efficiency data.

        Args:
            now: Simulated tick of delivery.
            odometer: The rider's odometer reading at delivery.
        """
        self.status = "completed"
        self.completion_time = now
        self.time_taken = max(now - self.start_time, 0)
        self.distance = max(odometer - self.start_odometer, 0)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "rider_id": self.rider_id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "start_time": self.start_time,
            "picked_up_time": self.picked_up_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
