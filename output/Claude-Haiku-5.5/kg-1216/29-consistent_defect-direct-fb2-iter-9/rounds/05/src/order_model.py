"""Order data model and coordinate transformation."""

import itertools
from typing import Iterable, Optional, Tuple

import constants as c
import globalvar

Point = Tuple[int, int]


def snap_to_cell_corner(value: int) -> int:
    """Convert an input coordinate to the top-left corner of its grid cell.

    Example: 250 -> 200, 399 -> 300. The result is clamped to the map.
    """
    snapped = (int(value) // c.CELL_SIZE) * c.CELL_SIZE
    return max(0, min(snapped, c.MAP_SIZE))


def to_grid_point(point: Iterable[int]) -> Point:
    """Transform an input (x, y) pair into its grid-cell corner point."""
    values = list(point)
    if len(values) != 2:
        raise ValueError(f"A point needs exactly 2 coordinates, got {values}")
    return (snap_to_cell_corner(values[0]), snap_to_cell_corner(values[1]))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique, auto-incremented order number.
        res_pos: Restaurant location (grid-cell corner).
        cus_pos: Customer location (grid-cell corner).
        raw_res_pos / raw_cus_pos: Coordinates exactly as entered.
        status: One of pending, assigned, accepted, picking_up, delivering,
            completed. ``"completed"`` is set after delivery.
        rider_id: Assigned rider identifier, or None.
        start_tick: Tick at which the order was created.
        pickup_tick: Tick at which the rider arrived at the restaurant.
        complete_tick: Tick at which the order was delivered.
        time_taken: Ticks between creation and delivery.
        distance: Units travelled by the rider while serving this order.

    Aliases (PRD naming): ``start_time``, ``pickup_time``, ``complete_time``,
    ``delivery_time``, ``efficiency``.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Iterable[int], cus_pos: Iterable[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800 (or 0-1000 input).
            cus_pos: ``(customer_x, customer_y)`` in 0-800 (or 0-1000 input).
        """
        res_list = list(res_pos)
        cus_list = list(cus_pos)
        self.id: int = next(Order._id_counter)
        self.raw_res_pos: Point = (int(res_list[0]), int(res_list[1]))
        self.raw_cus_pos: Point = (int(cus_list[0]), int(cus_list[1]))
        self.res_pos: Point = to_grid_point(res_list)
        self.cus_pos: Point = to_grid_point(cus_list)
        self.status: str = c.ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(globalvar.get_value("tick", 0) or 0)
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: int = 0

    # PRD-named aliases -----------------------------------------------------
    @property
    def start_time(self) -> int:
        """Tick at which the order was created."""
        return self.start_tick

    @property
    def pickup_time(self) -> Optional[int]:
        """Tick at which the food was collected."""
        return self.pickup_tick

    @property
    def complete_time(self) -> Optional[int]:
        """Tick at which the order was delivered."""
        return self.complete_tick

    @property
    def delivery_time(self) -> Optional[int]:
        """Ticks taken from creation to delivery."""
        return self.time_taken

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: units travelled per tick taken (0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    # Behaviour ------------------------------------------------------------
    def assign_to(self, rider_id: int) -> None:
        """Record the assignment to ``rider_id``.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Raises:
            RuntimeError: If the order is not pending.
        """
        if self.status != c.ORDER_PENDING:
            raise RuntimeError(
                f"Order {self.id} cannot be assigned from status '{self.status}'"
            )
        self.rider_id = int(rider_id)
        self.status = c.ORDER_ASSIGNED

    def to_dict(self) -> dict:
        """Serialize the order for JSON persistence."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
