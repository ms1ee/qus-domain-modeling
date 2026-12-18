"""Rider model: state machine, movement along streets and delivery log.

Rider states:
    0 (idle): available for new orders.
    1 (picking up): travelling to the restaurant.
    2 (delivering): travelling to the customer.

Transitions:
    idle -> picking up     when an unfinished order is present (accepted_order)
    picking up -> delivering on arrival at the restaurant (arrived_at_merchant)
    delivering -> picking up when delivery finishes and another order is queued
    delivering -> idle     when delivery finishes and no order remains
    (delivered_to_customer is logged on every completed delivery)

Note: the PRD gives conflicting speeds (10 in the initial rider attributes of
section 2.1, 20 in the rider model of section 2.2). This implementation uses
``RIDER_SPEED`` = 10 units/tick, the value of the initial rider attributes,
for every rider created by default.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from globalvar import get_value
from order_model import ORDER_COMPLETED
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
GRID_CELL_SIZE = 100
START_X = 400
START_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

Point = Tuple[int, int]

_PLANNER = PathPlanner()


class CountValue(int):
    """Integer count that can also be called to return itself.

    Allows ``rider.active_order_count`` to be used both as a plain number and
    as a zero-argument method ``rider.active_order_count()``.
    """

    def __call__(self) -> int:
        """Return the count as a plain int."""
        return int(self)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state enum (0, 1 or 2).
        orders: Every order ever assigned to this rider (history included).
        special_case: True while the rider travels straight to a target that
            is directly above, below, left or right of it.
        path: Remaining waypoints for the current leg.
        distance_travelled: Total distance moved (units).
        log: List of event dicts with keys "event", "order_id", "time", "x",
            "y" and "state".
    """

    def __init__(
        self,
        rider_id: int,
        x: int = START_X,
        y: int = START_Y,
        speed: int = RIDER_SPEED,
    ) -> None:
        """Create an idle rider on a street and log its spawn event.

        Args:
            rider_id: Unique identifier of the rider.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.distance_travelled = 0
        self.log: List[Dict[str, Any]] = []
        self._path_target: Optional[Point] = None
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    def _here(self) -> Point:
        """Return the current position as an (x, y) tuple for internal use."""
        return (self.x, self.y)

    @property
    def position(self) -> List[int]:
        """Current [x, y] position."""
        return [self.x, self.y]

    @property
    def location(self) -> List[int]:
        """Current [x, y] location; alias of ``position``."""
        return [self.x, self.y]

    @property
    def active_orders(self) -> List[Any]:
        """Assigned orders that are not yet completed, in acceptance order."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    @property
    def active_order_count(self) -> CountValue:
        """Number of assigned orders that are not yet completed.

        The returned value is an int that is also callable.
        """
        return CountValue(len(self.active_orders))

    @property
    def current_order(self) -> Optional[Any]:
        """The order currently being served, or None."""
        active = self.active_orders
        return active[0] if active else None

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _tick(self) -> int:
        """Return the current simulated tick."""
        return int(get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _occupied_intersections(self) -> Set[Point]:
        """Return intersections currently occupied by other riders."""
        occupied: Set[Point] = set()
        for other in get_value("riders", []) or []:
            if other is self:
                continue
            other_point = other._here()
            if _PLANNER.is_intersection(other_point):
                occupied.add(other_point)
        return occupied

    def _plan(self, target: Point) -> None:
        """Compute a route from the current position to ``target``.

        Args:
            target: Destination (x, y).
        """
        target = (int(target[0]), int(target[1]))
        self.path = _PLANNER.plan(self._here(), target, self._occupied_intersections())
        self._path_target = target
        self.special_case = _PLANNER.is_special_case(self._here(), target)

    def _advance(self, target: Point) -> None:
        """Move up to ``speed`` units toward ``target`` along the street grid.

        Args:
            target: Destination (x, y).
        """
        target = (int(target[0]), int(target[1]))
        if self._path_target != target or (not self.path and self._here() != target):
            self._plan(target)
        new_pos, remaining, moved = _PLANNER.advance(self._here(), self.path, self.speed)
        self.x, self.y = new_pos
        self.path = remaining
        self.distance_travelled += moved

    def _go_idle(self) -> None:
        """Set the rider to idle and clear the current route."""
        self.state = STATE_IDLE
        self.path = []
        self._path_target = None
        self.special_case = False

    def _begin_next_order(self) -> None:
        """Start serving the next active order, or go idle if none remain."""
        order = self.current_order
        if order is None:
            self._go_idle()
            return
        self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)
        self._plan(tuple(order.res_pos))

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions (with their log entries) and one tick of
        movement toward the current target. An order appended to ``orders``
        while the rider is idle is accepted and the rider starts moving within
        the same call.
        """
        if self.state == STATE_IDLE:
            if self.current_order is None:
                return
            self._begin_next_order()

        order = self.current_order
        if order is None:
            self._go_idle()
            return

        res_pos = tuple(order.res_pos)
        cus_pos = tuple(order.cus_pos)

        if self.state == STATE_PICKING_UP:
            self._advance(res_pos)
            if self._here() == res_pos:
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
                self._plan(cus_pos)
        elif self.state == STATE_DELIVERING:
            self._advance(cus_pos)
            if self._here() == cus_pos:
                order.mark_completed(self._tick())
                self._record("delivered_to_customer", order.id)
                logger.info(
                    "Order %s completed by rider %s in %s ticks",
                    order.id,
                    self.rider_id,
                    order.time_taken,
                )
                self._begin_next_order()

    def reconcile(self) -> List[str]:
        """Repair inconsistent state and return descriptions of the fixes.

        Returns:
            A list of human-readable messages; empty if state was consistent.
        """
        issues: List[str] = []
        if self.state == STATE_IDLE and self.current_order is not None:
            issues.append(f"rider {self.rider_id}: idle with pending order, restarting it")
            self._begin_next_order()
        elif self.state != STATE_IDLE and self.current_order is None:
            issues.append(f"rider {self.rider_id}: busy without orders, set to idle")
            self._go_idle()
        return issues

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, active={int(self.active_order_count)})"
        )
