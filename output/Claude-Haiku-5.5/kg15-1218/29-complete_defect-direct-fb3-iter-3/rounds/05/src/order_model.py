"""Order data model: coordinate conversion, assignment and completion."""

import itertools
import logging

from globalvar import get_value
from grid import manhattan, to_cell_center, validate_position

logger = logging.getLogger(__name__)

_ORDER_IDS = itertools.count(1)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Positions as entered by the user.
        res_pos, cus_pos: Grid cell centres used for routing.
        status: One of "created", "waiting", "assigned", "picking_up",
            "delivering", "completed".
        rider_id: Identifier of the assigned rider or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        completed_tick: Tick at which delivery finished.
        distance: Manhattan distance between restaurant and customer cells.
        time_taken: Ticks from creation to completion.
        efficiency: Distance divided by time taken.
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create an order from raw ``[x, y]`` restaurant and customer positions.

        Args:
            res_pos: Restaurant position ``(x, y)`` in the range 0-800.
            cus_pos: Customer position ``(x, y)`` in the range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is outside 0-800.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = validate_position(res_pos)
        self.raw_cus_pos = validate_position(cus_pos)
        self.res_pos = to_cell_center(self.raw_res_pos)
        self.cus_pos = to_cell_center(self.raw_cus_pos)
        self.status = "created"
        self.rider_id = None
        self.start_tick = get_value("tick", 0)
        self.assigned_tick = None
        self.completed_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to the rider with ``rider_id``.

        The order is appended to ``rider.orders``. The rider takes it into
        service (state transition and ``accepted_order`` log entry) on its next
        ``move()`` call.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is already completed or assigned, or the
                rider does not exist.
        """
        if self.status == "completed":
            raise ValueError(f"order #{self.id} is already completed")
        if self.rider_id is not None:
            raise ValueError(f"order #{self.id} is already assigned")
        rider = next(
            (r for r in (get_value("riders") or []) if r.rider_id == rider_id),
            None,
        )
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = get_value("tick", 0)
        logger.info("Order #%d assigned to rider #%d", self.id, rider_id)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: The simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.completed_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        self.efficiency = (
            round(self.distance / self.time_taken, 2) if self.time_taken else 0.0
        )

    def to_dict(self) -> dict:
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
            "efficiency": self.efficiency,
        }
