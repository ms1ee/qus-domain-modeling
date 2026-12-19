"""Order data model.

An order holds the restaurant and customer locations (converted to cell
centres), its lifecycle status, and the timing and efficiency statistics
recorded on completion.
"""

from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import manhattan, to_grid_center

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0))


def _next_order_id() -> int:
    """Allocate the next unique order ID."""
    value = int(globalvar.get_value("order_counter", 0)) + 1
    globalvar.set_value("order_counter", value)
    return value


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid position (cell centre).
        cus_pos: Customer grid position (cell centre).
        distance: Manhattan distance between restaurant and customer.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned.
        complete_time: Tick at which delivery completed.
        time_taken: Ticks between creation and completion.
        efficiency: Distance covered per tick (higher is better).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant (0-800).
            cus_pos: ``(x, y)`` of the customer (0-800).
        """
        self.id = _next_order_id()
        self.raw_restaurant = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = (to_grid_center(res_pos[0]), to_grid_center(res_pos[1]))
        self.cus_pos = (to_grid_center(cus_pos[0]), to_grid_center(cus_pos[1]))
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = _current_tick()
        self.assigned_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> bool:
        """Assign this order to the rider with ``rider_id``.

        The order is appended to the rider's ``orders`` list.

        Args:
            rider_id: ID of an existing rider.

        Returns:
            True when the assignment succeeded.

        Raises:
            ValueError: If no rider with that ID exists.
        """
        rider = None
        for candidate in globalvar.get_value("riders", []) or []:
            if candidate.rider_id == rider_id:
                rider = candidate
                break
        if rider is None:
            raise ValueError(f"no rider with id {rider_id}")
        if self not in rider.orders:
            rider.orders.append(self)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _current_tick()
        return True

    def mark_completed(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record statistics.

        Also credits the delivery fee from the configuration to system funds.

        Args:
            tick: Completion tick. Defaults to the current tick.
        """
        if tick is None:
            tick = _current_tick()
        self.status = STATUS_COMPLETED
        self.complete_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        config: Dict[str, Any] = globalvar.get_value("config", {}) or {}
        fee = int(config.get("delivery_fee", 0))
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + fee)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable summary of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "distance": self.distance,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
