"""Rider entity: state machine, street movement and event logging.

State machine:
    0 (idle)       -> 1 (picking up)  when an order is accepted
    1 (picking up) -> 2 (delivering)  on arrival at the restaurant
    2 (delivering) -> 0 (idle)        on delivery to the customer

Road convention (PRD 2.1): points at integer hundreds are restaurant/customer
locations, other grid points are roads. New riders are placed on an interior
horizontal street, midway between two intersections and away from the map
boundary. Their first move reaches the street network without leaving it.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import CELL_SIZE, DEFAULT_CONFIG, GRID_DIMENSION
from path_planner import PathPlanner

logger = logging.getLogger("dispatch")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_planner = PathPlanner()


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


def _spawn_point(rider_id: int) -> Tuple[int, int]:
    """Choose a deterministic interior road point for a new rider.

    The candidates are midpoints of horizontal street segments, i.e.
    ``x = col * 100 + 50`` and ``y = row * 100`` with ``row`` in 1..7, so the
    point is a road that is neither an intersection nor on the map boundary.

    Args:
        rider_id: Identifier of the rider being created.

    Returns:
        An (x, y) road point such as (750, 100).
    """
    cols = GRID_DIMENSION
    inner_rows = GRID_DIMENSION - 1
    total = cols * inner_rows
    index = (int(rider_id) * 7) % total
    col = index % cols
    row = 1 + index // cols
    return col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE


class Rider:
    """A delivery rider that moves along streets and serves orders in sequence.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the order being served.
        special_case: True while moving straight toward a target that is
            directly above/below or left/right of the rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider placed on a road.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = _spawn_point(self.rider_id)
        self.speed = max(1, int(globalvar.get_value("rider_speed", DEFAULT_CONFIG["rider_speed"])))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position."""
        return self.x, self.y

    def is_idle(self) -> bool:
        """Return True if the rider is available for a new order."""
        return self.state == STATE_IDLE and not self.orders

    def move(self) -> None:
        """Advance the rider by one tick, performing state transitions.

        Accepting an order, arriving at the restaurant and delivering to the
        customer are all handled here, and each produces a log entry.
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            order.status = "picking_up"
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            if self._advance(order.restaurant_pos):
                self.state = STATE_DELIVERING
                order.status = "delivering"
                order.pickup_time = _current_tick()
                self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            if self._advance(order.customer_pos):
                self._complete_order(order)

    def _advance(self, target: Tuple[int, int]) -> bool:
        """Move one tick toward ``target`` along streets.

        Args:
            target: Destination intersection.

        Returns:
            True if the rider is at the target after this step.
        """
        tx, ty = target
        if (self.x, self.y) == (tx, ty):
            self.special_case = False
            return True
        self.special_case = self.x == tx or self.y == ty
        self.x, self.y = _planner.next_position((self.x, self.y), (tx, ty), self.speed)
        return (self.x, self.y) == (tx, ty)

    def _complete_order(self, order: Any) -> None:
        """Finish the current order, release the rider and log the delivery.

        Args:
            order: The order that has been delivered.
        """
        order.mark_completed(_current_tick())
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        elif order in self.orders:
            self.orders.remove(order)
        self.state = STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)
        logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name such as ``"accepted_order"``.
            order_id: Related order identifier, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": _current_tick(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
