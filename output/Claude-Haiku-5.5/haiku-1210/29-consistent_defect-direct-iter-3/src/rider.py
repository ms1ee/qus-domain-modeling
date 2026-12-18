"""Rider model: state machine, grid movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick") or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    State values:
        0 = idle, 1 = picking up (en route to restaurant),
        2 = delivering (en route to customer).

    Log events: "spawn", "accepted_order", "arrived_at_merchant",
    "delivered_to_customer".
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
    SPEED = 20  # units per tick (section 2.2)
    START_POSITION: Point = (400, 400)  # an intersection on the street grid

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the starting position in the idle state.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id: int = rider_id
        self.x, self.y = self.START_POSITION
        self.speed: int = self.SPEED
        self.state: int = self.IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
        self._path_target: Optional[Point] = None
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that are not yet completed, in assignment order."""
        return [o for o in self.orders if o.status != "completed"]

    def has_active_order(self) -> bool:
        """Return True if the rider has at least one uncompleted order."""
        return any(o.status != "completed" for o in self.orders)

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _travel_towards(self, target: Point) -> bool:
        """Advance up to ``speed`` units along the street route to target.

        Returns:
            True if the rider has reached the target after this movement.
        """
        if self.position == target:
            self._path = []
            self._path_target = None
            return True
        if self._path_target != target or not self._path:
            self._path = PathPlanner.plan(self.position, target)
            self._path_target = target
            # Special case: target directly above/below/left/right of rider.
            self.special_case = self.x == target[0] or self.y == target[1]

        remaining = self.speed
        while remaining > 0 and self._path:
            nx, ny = self._path[0]
            dx = nx - self.x
            dy = ny - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = nx, ny
                self._path.pop(0)
                remaining -= dist
            else:
                if dx:
                    self.x += remaining if dx > 0 else -remaining
                else:
                    self.y += remaining if dy > 0 else -remaining
                remaining = 0

        arrived = self.position == target
        if arrived:
            self._path = []
            self._path_target = None
            self.special_case = False
        return arrived

    def move(self) -> None:
        """Advance the rider by one tick, applying state transitions.

        Transitions:
            idle -> picking up when an order is assigned ("accepted_order").
            picking up -> delivering on reaching the restaurant
                ("arrived_at_merchant").
            delivering -> picking up (next order) or idle when the order is
                delivered ("delivered_to_customer").
        """
        order = self.current_order()
        if order is None:
            if self.state != self.IDLE:
                self.state = self.IDLE
            self.special_case = False
            self._path = []
            self._path_target = None
            return

        if self.state == self.IDLE:
            self.state = self.PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        if self.state == self.PICKING_UP:
            if self._travel_towards(order.res_pos):
                self.state = self.DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
        elif self.state == self.DELIVERING:
            if self._travel_towards(order.cus_pos):
                order.complete(_current_tick())
                self._record("delivered_to_customer", order.id)
                nxt = self.current_order()
                if nxt is None:
                    self.state = self.IDLE
                    self.special_case = False
                else:
                    self.state = self.PICKING_UP
                    nxt.status = "picking_up"
                    self._record("accepted_order", nxt.id)
                self._path = []
                self._path_target = None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
        }
