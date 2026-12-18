"""Rider model: state machine, movement and event log."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from constants import (
    MAP_SIZE,
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
    RIDER_START_X,
    RIDER_START_Y,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_NAMES,
    STATE_PICKING_UP,
)
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

# Initial speed of a newly recruited rider (units per tick), per the
# recruitment attributes in the PRD.
RIDER_INITIAL_SPEED = 10


def current_tick() -> int:
    """Return the current simulation tick stored in the global variables."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that carries orders along the street grid.

    State values: 0 idle, 1 picking up, 2 delivering.

    State transitions:
        IDLE -> PICKING_UP    when an appended order is accepted
        PICKING_UP -> DELIVERING on arrival at the restaurant
        DELIVERING -> IDLE    on delivery (or PICKING_UP if another order is queued)

    Orders are assigned by appending them to ``orders``; the rider accepts them
    during ``move()``. Completed orders are removed from ``orders`` and kept in
    ``history`` as the delivery record.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (starts at (400, 400)).
        speed: Movement speed in units per tick (initial value 10).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Active (assigned or in-progress) orders.
        history: Completed orders kept as delivery history.
        special_case: True while moving straight toward a target that shares
            an x or y coordinate with the rider.
        log: Event dicts with keys "event", "order_id", "tick", etc.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at (400, 400).

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.x = RIDER_START_X
        self.y = RIDER_START_Y
        self.speed = RIDER_INITIAL_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.history: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.distance_travelled = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def _point(self) -> Point:
        """Return the current position as an internal tuple."""
        return (self.x, self.y)

    @property
    def position(self) -> List[int]:
        """Return the current position as ``[x, y]``."""
        return [self.x, self.y]

    @property
    def location(self) -> List[int]:
        """Alias of ``position``: the current ``[x, y]`` location."""
        return [self.x, self.y]

    def active_orders(self) -> List[Any]:
        """Return the active (not yet completed) orders."""
        return list(self.orders)

    def load(self) -> int:
        """Return the number of active orders."""
        return len(self.orders)

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return not self.orders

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
            if self._point() == tuple(order.res_pos):
                self._arrive_at_merchant(order, now)
        elif self.state == STATE_DELIVERING:
            self._travel(order.cus_pos)
            if self._point() == tuple(order.cus_pos):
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
            "history": [o.to_dict() for o in self.history],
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
        """Accept the first appended (pending or assigned) order.

        Moves the rider to PICKING_UP and returns True if an order was accepted.
        """
        for order in self.orders:
            if order.status in (ORDER_PENDING, ORDER_ASSIGNED):
                order.status = ORDER_PICKING_UP
                order.rider_id = self.rider_id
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
        """Handle delivery to the customer: order moves to history, rider is released."""
        order.status = ORDER_COMPLETED
        order.completed_tick = now
        self._record("delivered_to_customer", order.id)
        self.orders = [o for o in self.orders if o is not order]
        self.history.append(order)
        self._become_idle()
        self._accept_next_order(now)

    def _travel(self, target: Point) -> None:
        """Move one tick toward ``target`` following the planned path."""
        target = (int(target[0]), int(target[1]))
        if not self.path or tuple(self.path[-1]) != target:
            self.path = PathPlanner.plan(self._point(), target)
        if not self.path:
            return
        # Special case: target directly above/below (same x) or beside (same y).
        self.special_case = self.x == target[0] or self.y == target[1]
        previous = self._point()
        new_pos, self.path = PathPlanner.advance(previous, self.path, self.speed)
        self.distance_travelled += PathPlanner.manhattan(previous, new_pos)
        self.x, self.y = new_pos
