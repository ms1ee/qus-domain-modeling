"""Rider model: grid-street movement and order-driven state transitions.

Rider states:
    0 -- idle (no active order)
    1 -- picking up (en route to the restaurant)
    2 -- delivering (en route to the customer)

Each call to ``Rider.move()`` advances the rider by one tick. State
transitions and their log entries happen inside ``move()``. A transition
that requires no travel (the rider is already at the relevant point) is
performed immediately within the same tick.
"""

from typing import Any, Dict, List, Optional, Tuple

import globalvar

# Initial attributes of a recruited rider (PRD 2.1): speed 10 units/tick.
RIDER_SPEED = 10
# Riders start on a road: the grid cell center of the (400, 400) cell
# (PRD 3.4: center = (grid // 100) * 100 + 50). Integer-hundred points are
# restaurant/customer locations, so the rider must not start on one.
START_X = 450
START_Y = 450
STREET_SPACING = 100

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


def _current_time() -> int:
    """Return the simulated time stored in the global store."""
    value = globalvar.get_value("simulated_time")
    return value if isinstance(value, int) else 0


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (integers).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders ever assigned, including completed history.
        special_case: True when the rider is directly above or below
            its current target (pure vertical movement).
        log: List of dict entries with keys "event" and "order_id"
            (plus "time", "x", "y", "state", "rider_id").
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on a road at the initial location (450, 450).

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id: int = rider_id
        self.x: int = START_X
        self.y: int = START_Y
        self.speed: int = RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Position accessors
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def location(self) -> Tuple[int, int]:
        """Current (x, y) location; alias of ``position``."""
        return (self.x, self.y)

    # ------------------------------------------------------------------
    # Bookkeeping helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing a key moment for this rider."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _current_time(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def active_order(self) -> Optional[Any]:
        """Return the first order that is not yet completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def is_idle(self) -> bool:
        """Return True when the rider has no active order."""
        return self.active_order() is None

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _move_axis(self, axis: str, target: int, budget: int) -> int:
        """Move along one axis toward ``target`` using at most ``budget``.

        Returns:
            The remaining budget after moving.
        """
        current = self.x if axis == "x" else self.y
        delta = target - current
        if delta == 0 or budget <= 0:
            return budget
        step = min(budget, abs(delta))
        new_value = current + step if delta > 0 else current - step
        if axis == "x":
            self.x = new_value
        else:
            self.y = new_value
        return budget - step

    def _advance(self, target: Tuple[int, int]) -> bool:
        """Advance up to ``speed`` units along a road-following L-path.

        If the rider is on a vertical street (x on a grid line) it moves
        vertically first; otherwise it moves horizontally first along its
        current road. Every point visited therefore lies on a road.

        Args:
            target: (x, y) destination point.

        Returns:
            True if the rider is exactly at the target after moving.
        """
        tx, ty = target
        budget = self.speed
        if self.x % STREET_SPACING == 0:
            budget = self._move_axis("y", ty, budget)
            self._move_axis("x", tx, budget)
        else:
            budget = self._move_axis("x", tx, budget)
            self._move_axis("y", ty, budget)
        self.special_case = (self.x == tx and self.y != ty)
        return self.x == tx and self.y == ty

    def _at(self, point: Tuple[int, int]) -> bool:
        """Return True if the rider is exactly at ``point``."""
        return self.x == point[0] and self.y == point[1]

    def move(self) -> None:
        """Advance the rider by one tick and perform state transitions.

        Transitions:
            idle (0) -> picking up (1) when an order is assigned
            picking up (1) -> delivering (2) on reaching the restaurant
            delivering (2) -> picking up (1) on completing a delivery
            picking up (1) -> idle (0) on a tick with no active order

        When a rider has no active order it is free (``is_idle()`` is True)
        and its state returns to 0 on the next tick.
        """
        order = self.active_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            arrived = self._at(order.res_pos) or self._advance(order.res_pos)
            if arrived:
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == STATE_DELIVERING:
            arrived = self._at(order.cus_pos) or self._advance(order.cus_pos)
            if arrived:
                order.mark_completed(_current_time())
                self._record("delivered_to_customer", order.id)
                next_order = self.active_order()
                self.state = STATE_PICKING_UP
                if next_order is not None:
                    next_order.status = "picking_up"
                    self._record("accepted_order", next_order.id)
                else:
                    self.special_case = False
