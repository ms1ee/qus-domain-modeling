"""Rider model: state machine, grid movement and event log.

Rider states: 0 = idle, 1 = picking up (heading to the restaurant),
2 = delivering (heading to the customer).
"""

import logging
from typing import Any, Dict, Iterable, List, Optional

import globalvar
from config import CONFIG
from grid import GridMap, PathPlanner, Point, validate_coordinate

logger = logging.getLogger(__name__)

_PLANNER = PathPlanner(GridMap())


def _current_tick() -> int:
    """Return the global simulation tick."""
    return globalvar.get_value("current_tick", 0) or 0


class _OrderList(list):
    """List of assigned orders that notifies its rider on assignment."""

    def __init__(self, owner: "Rider", items: Iterable[Any] = ()) -> None:
        super().__init__(items)
        self._owner = owner

    def append(self, item: Any) -> None:
        """Append an order and start the rider's pickup if it was idle."""
        super().append(item)
        self._owner.on_order_assigned()


class Rider:
    """A delivery rider that moves on the grid and serves orders."""

    STATE_IDLE = 0
    STATE_PICKING_UP = 1
    STATE_DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
    DEADLOCK_LIMIT = 3

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider.

        Args:
            rider_id: Unique rider identifier.
            x: Initial X coordinate (defaults to configured start point).
            y: Initial Y coordinate (defaults to configured start point).
            speed: Units moved per tick (defaults to configured speed).

        Raises:
            ValueError: If an attribute is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError("rider_id must be an integer")
        self.rider_id: int = rider_id
        start_x = CONFIG["rider_start_x"] if x is None else x
        start_y = CONFIG["rider_start_y"] if y is None else y
        self.x: int = validate_coordinate(start_x, "x")
        self.y: int = validate_coordinate(start_y, "y")
        speed_value = CONFIG["rider_speed"] if speed is None else speed
        if isinstance(speed_value, bool) or int(speed_value) <= 0:
            raise ValueError("speed must be a positive integer")
        self.speed: int = int(speed_value)
        self.state: int = self.STATE_IDLE
        self._orders: _OrderList = _OrderList(self)
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.completed_orders: int = 0
        self.distance_travelled: int = 0
        self._blocked_ticks: int = 0
        self._record("spawn", None)

    @property
    def orders(self) -> _OrderList:
        """Return the list of orders assigned to this rider."""
        return self._orders

    @orders.setter
    def orders(self, items: Iterable[Any]) -> None:
        """Replace the assigned orders and refresh the rider state."""
        self._orders = _OrderList(self, items)
        if self._orders and self.state == self.STATE_IDLE:
            self.on_order_assigned()
        elif not self._orders and self.state != self.STATE_IDLE:
            self.state = self.STATE_IDLE
            self.special_case = False

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Return the human readable state name."""
        return self.STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        entry = {
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event,
                     order_id)

    def on_order_assigned(self) -> None:
        """Transition from idle to picking up when an order is assigned."""
        if self.state == self.STATE_IDLE and self._orders:
            self.state = self.STATE_PICKING_UP
            self._blocked_ticks = 0
            self._record("accepted_order", self._orders[0].id)

    def _advance(
        self, target: Point, occupied: Optional[Iterable[Point]]
    ) -> bool:
        """Move up to ``speed`` units toward a target.

        Returns:
            True if the rider is at the target afterwards.
        """
        tx, ty = target
        # Deadlock avoidance: after repeated blocking, ignore other riders.
        blocking = None if self._blocked_ticks >= self.DEADLOCK_LIMIT \
            else (set(occupied) if occupied else None)
        moved = False
        for _ in range(self.speed):
            if (self.x, self.y) == (tx, ty):
                break
            nx, ny = _PLANNER.next_step(self.x, self.y, tx, ty, blocking)
            if (nx, ny) == (self.x, self.y):
                break
            self.x, self.y = nx, ny
            self.distance_travelled += 1
            moved = True
        if moved or (self.x, self.y) == (tx, ty):
            self._blocked_ticks = 0
        else:
            self._blocked_ticks += 1
        self.special_case = PathPlanner.is_directly_aligned(
            self.x, self.y, tx, ty
        )
        return (self.x, self.y) == (tx, ty)

    def move(self, occupied: Optional[Iterable[Point]] = None) -> None:
        """Advance the rider by one tick.

        Handles the state transitions: idle to picking up on assignment,
        picking up to delivering on arriving at the restaurant, and
        delivering to idle (or next pickup) on completing the delivery.

        Args:
            occupied: Positions occupied by other riders, used to avoid
                path conflicts.
        """
        if not self._orders:
            if self.state != self.STATE_IDLE:
                self.state = self.STATE_IDLE
            self.special_case = False
            self._blocked_ticks = 0
            return
        if self.state == self.STATE_IDLE:
            self.on_order_assigned()
        order = self._orders[0]
        if self.state == self.STATE_PICKING_UP:
            if self._advance(order.restaurant_pos, occupied):
                self.state = self.STATE_DELIVERING
                self._blocked_ticks = 0
                self._record("arrived_at_merchant", order.id)
        elif self.state == self.STATE_DELIVERING:
            if self._advance(order.customer_pos, occupied):
                self._complete_current_order()

    def _complete_current_order(self) -> None:
        """Finish the active order and release the rider."""
        order = self._orders.pop(0)
        order.complete(_current_tick())
        self.completed_orders += 1
        self.special_case = False
        self._blocked_ticks = 0
        self._record("delivered_to_customer", order.id)
        if self._orders:
            self.state = self.STATE_PICKING_UP
            self._record("accepted_order", self._orders[0].id)
        else:
            self.state = self.STATE_IDLE

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [o.id for o in self._orders],
            "special_case": self.special_case,
            "completed_orders": self.completed_orders,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state_name}, orders={len(self._orders)})"
        )
