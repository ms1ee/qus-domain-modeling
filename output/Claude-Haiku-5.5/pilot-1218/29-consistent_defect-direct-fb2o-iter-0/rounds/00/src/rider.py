"""Rider model: state machine, movement and event log."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from constants import (
    MAP_SIZE,
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PICKING_UP,
    RIDER_SPEED,
    RIDER_START_X,
    RIDER_START_Y,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_NAMES,
    STATE_PICKING_UP,
)
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)


def current_tick() -> int:
    """Return the current simulation tick stored in the global variables."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that carries orders along the street grid.

    State transitions:
        IDLE -> PICKING_UP   when an assigned order is accepted
        PICKING_UP -> DELIVERING on arrival at the restaurant
        DELIVERING -> IDLE (or PICKING_UP for the next queued order) on delivery

    Orders are assigned by the dispatcher appending them to ``orders`` and
    setting their status to ``assigned``; the rider accepts them in ``move()``.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick (fixed at 20).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders ever assigned (completed ones kept as history).
        special_case: True while moving straight toward a target that shares
            an x or y coordinate with the rider.
        log: List of event dicts with keys "event", "order_id", "tick", etc.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default location (400, 400), idle.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.x = RIDER_START_X
        self.y = RIDER_START_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.distance_travelled = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def load(self) -> int:
        """Return the number of active (not completed) orders."""
        return len(self.active_orders())

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return self.load() == 0

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions (accept, arrive at restaurant, deliver) and
        moves up to ``speed`` units along the planned path. Log entries are
        written here when transitions happen.
        """
        now = current_tick()
        if self.state == STATE_IDLE:
            if not self._accept_next_order(now):
                return
        order = self._current_order()
        if order is None:
            self._become_idle()
            return
        if self.state == STATE_PICKING_UP:
            self._travel(order.res_pos)
            if self.position == order.res_pos:
                self._arrive_at_merchant(order, now)
        elif self.state == STATE_DELIVERING:
            self._travel(order.cus_pos)
            if self.position == order.cus_pos:
                self._deliver(order, now)

    def check_consistency(self) -> List[str]:
        """Return a list of human-readable consistency problems (empty if OK)."""
        issues: List[str] = []
        if not (0 <= self.x <= MAP_SIZE and 0 <= self.y <= MAP_SIZE):
            issues.append("position outside the map")
        current = self._current_order()
        if self.state != STATE_IDLE and current is None:
            issues.append("active state without an in-progress order")
        if self.state == STATE_IDLE and current is not None:
            issues.append("idle while an order is in progress")
        expected = {ORDER_PICKING_UP: STATE_PICKING_UP, ORDER_DELIVERING: STATE_DELIVERING}
        if current is not None and expected.get(current.status) != self.state:
            issues.append("rider state does not match order status")
        return issues

    def recover(self) -> None:
        """Repair an inconsistent rider so the simulation can continue."""
        self.x = min(max(self.x, 0), MAP_SIZE)
        self.y = min(max(self.y, 0), MAP_SIZE)
        current = self._current_order()
        if current is None:
            self._become_idle()
            self._accept_next_order(current_tick())
        else:
            self.state = STATE_PICKING_UP if current.status == ORDER_PICKING_UP else STATE_DELIVERING
            self.path = []
        logger.warning("Rider #%s recovered to state %s", self.rider_id, STATE_NAMES[self.state])

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "orders": [o.to_dict() for o in self.orders],
            "log": self.log,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider #%s %s order=%s at (%s,%s)", self.rider_id, event, order_id, self.x, self.y)

    def _current_order(self) -> Optional[Any]:
        """Return the order currently being picked up or delivered, if any."""
        for order in self.orders:
            if order.status in (ORDER_PICKING_UP, ORDER_DELIVERING):
                return order
        return None

    def _accept_next_order(self, now: int) -> bool:
        """Accept the first assigned order, moving the rider to PICKING_UP."""
        for order in self.orders:
            if order.status == ORDER_ASSIGNED:
                order.status = ORDER_PICKING_UP
                order.accepted_tick = now
                self.state = STATE_PICKING_UP
                self.path = []
                self._record("accepted_order", order.id)
                return True
        return False

    def _become_idle(self) -> None:
        """Set the rider to the idle state and clear its path."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False

    def _arrive_at_merchant(self, order: Any, now: int) -> None:
        """Handle arrival at the restaurant: PICKING_UP -> DELIVERING."""
        self.state = STATE_DELIVERING
        self.path = []
        order.status = ORDER_DELIVERING
        order.picked_tick = now
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order: Any, now: int) -> None:
        """Handle delivery to the customer and release the rider."""
        order.status = ORDER_COMPLETED
        order.completed_tick = now
        self._record("delivered_to_customer", order.id)
        self._become_idle()
        self._accept_next_order(now)

    def _travel(self, target: Point) -> None:
        """Move one tick toward ``target`` following the planned path."""
        if not self.path or self.path[-1] != target:
            self.path = PathPlanner.plan(self.position, target)
        if not self.path:
            return
        # Special case: target directly above/below (same x) or beside (same y).
        self.special_case = self.x == target[0] or self.y == target[1]
        previous = self.position
        new_pos, self.path = PathPlanner.advance(previous, self.path, self.speed)
        self.distance_travelled += PathPlanner.manhattan(previous, new_pos)
        self.x, self.y = new_pos
