"""Rider entity: state machine, movement along the grid, and event logging.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): en route to the restaurant.
    2 (DELIVERING): en route to the customer.

Each call to ``move()`` advances the rider by one tick. State transitions
and their log entries happen inside ``move()``. Movement is deterministic:
riders never wait on each other, so timing depends only on distance and
speed.

Log format:
    ``log`` holds dict entries with keys ``"event"`` and ``"order_id"``.
    ``details`` holds the same events enriched with ``tick``, ``x``, ``y``
    and ``state`` for reporting purposes.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

Point = Tuple[int, int]

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that carries orders from restaurants to customers.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement distance per tick.
        state: IDLE, PICKING_UP or DELIVERING.
        orders: Assigned orders; the first element is the active order.
        special_case: True when the rider is on a straight-line route to the
            current target (directly above/below or beside it).
        route: Remaining waypoints for the current leg.
        trail: Positions visited during the current order (for display).
        log: Status-change records, each a dict with keys "event" and
            "order_id".
        details: Status-change records with additional "tick", "x", "y"
            and "state" fields for reporting.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the initial road position.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = rider_id
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.trail: List[Point] = [(self.x, self.y)]
        self.log: List[Dict[str, Any]] = []
        self.details: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _current_tick() -> int:
        """Return the current simulation tick from the global store."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's logs."""
        self.log.append({"event": event, "order_id": order_id})
        self.details.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": self._current_tick(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _begin_pickup(self) -> None:
        """Start the pickup leg for the first order in the queue."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self.route = []
        self.trail = [(self.x, self.y)]
        self._record("accepted_order", order.id)

    def _travel(self, target: Point) -> bool:
        """Move one tick toward ``target`` along the planned route.

        Args:
            target: Destination point.

        Returns:
            True if the rider has arrived at ``target``.
        """
        here = (self.x, self.y)
        if here == target:
            self.route = []
            return True
        if not self.route or self.route[-1] != target:
            self.route = _PLANNER.plan_route(here, target)
            self.special_case = self.x == target[0] or self.y == target[1]
        new_pos, new_route = _PLANNER.step(here, self.route, self.speed)
        self.x, self.y = new_pos
        self.route = new_route
        if self.trail[-1] != new_pos:
            self.trail.append(new_pos)
        return new_pos == target

    def _complete_current(self) -> None:
        """Finish the active order and return the rider to idle.

        Any further queued orders are accepted on subsequent ticks, starting
        from the idle state.
        """
        order = self.orders.pop(0)
        order.complete(self._current_tick())
        self._record("delivered_to_customer", order.id)
        self.state = IDLE
        self.route = []
        self.special_case = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one simulation tick.

        Handles the transitions Idle -> Picking Up -> Delivering -> Idle.
        Does nothing for an idle rider with no assigned orders.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._begin_pickup()
        if not self.orders:
            self.state = IDLE
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            if self._travel(order.res_pos):
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                order.status = "delivering"
                self.route = []
        elif self.state == DELIVERING:
            if self._travel(order.cus_pos):
                self._complete_current()

    def reset(self) -> None:
        """Return the rider to a clean idle state after an unexpected error.

        Assigned orders are returned to the pending pool so they can be
        reassigned later.
        """
        for order in self.orders:
            order.status = "pending"
            order.rider_id = None
        self.orders.clear()
        self.state = IDLE
        self.route = []
        self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={STATE_NAMES.get(self.state, self.state)}, "
            f"orders={len(self.orders)})"
        )
