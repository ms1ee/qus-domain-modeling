"""Rider model: state machine, movement and event logging."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from grid import RIDER_SPEED, SPAWN_POINT, Point
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking_up", DELIVERING: "delivering"}

MAX_WAIT_TICKS = 3
_PLANNER = PathPlanner()


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("current_time") or 0)


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    State transitions (performed inside ``move``):
        IDLE -> PICKING_UP when an assigned order is accepted.
        PICKING_UP -> DELIVERING on arrival at the restaurant.
        DELIVERING -> IDLE on delivery to the customer.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance units travelled per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True when the current target is directly above,
            below, or beside the rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point and log the spawn event.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id: int = int(rider_id)
        self.x, self.y = SPAWN_POINT
        self.speed: int = int(globalvar.get_value("rider_speed") or RIDER_SPEED)
        self.state: int = IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.waypoints: List[Point] = []
        self.odometer: int = 0
        self.wait_ticks: int = 0
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def target(self) -> Optional[Point]:
        """Return the current destination or None when there is none."""
        if not self.orders:
            return None
        if self.state == PICKING_UP:
            return self.orders[0].res_pos
        if self.state == DELIVERING:
            return self.orders[0].cus_pos
        return None

    @property
    def is_idle(self) -> bool:
        """True when the rider has no work at all."""
        return self.state == IDLE and not self.orders

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions and records the corresponding log entries.
        """
        if self.state != IDLE and not self.orders:
            # Consistency recovery: a busy rider without orders becomes idle.
            logger.warning("Rider %s had no orders; resetting to idle", self.rider_id)
            self._reset_to_idle()
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])
        if self.state == PICKING_UP:
            if self._travel():
                self._arrive_at_merchant()
        elif self.state == DELIVERING:
            if self._travel():
                self._deliver_order()

    def _accept_order(self, order: Order) -> None:
        """Transition from IDLE to PICKING_UP for ``order``."""
        self.state = PICKING_UP
        order.start_pickup(self.odometer)
        self._record("accepted_order", order.id)
        self._set_route(order.res_pos)

    def _arrive_at_merchant(self) -> None:
        """Transition from PICKING_UP to DELIVERING."""
        order = self.orders[0]
        self.state = DELIVERING
        order.start_delivery(_now())
        self._record("arrived_at_merchant", order.id)
        self._set_route(order.cus_pos)

    def _deliver_order(self) -> None:
        """Complete the current order and transition to IDLE."""
        order = self.orders[0]
        now = _now()
        order.mark_completed(now, self.odometer)
        self._record("delivered_to_customer", order.id)
        self.orders.pop(0)
        self._reset_to_idle()
        history = globalvar.get_value("order_history")
        if history is not None:
            history.append(order.to_dict())
        logger.info(
            "Order %s delivered by rider %s at tick %s", order.id, self.rider_id, now
        )

    def _reset_to_idle(self) -> None:
        """Return the rider to IDLE and clear its route."""
        self.state = IDLE
        self.special_case = False
        self.waypoints = []
        self.wait_ticks = 0

    def _set_route(self, target: Point) -> None:
        """Plan a route from the current position to ``target``."""
        self.waypoints = _PLANNER.plan(self.position, target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def _is_blocked(self) -> bool:
        """Return True if another busy rider occupies the next waypoint.

        Waiting is limited to ``MAX_WAIT_TICKS`` ticks so that two riders
        blocking each other cannot deadlock.
        """
        if not self.waypoints or self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        next_point = self.waypoints[0]
        for other in globalvar.get_value("riders") or []:
            if other is self or other.state == IDLE:
                continue
            if other.position == next_point:
                return True
        return False

    def _travel(self) -> bool:
        """Move along the current route for one tick.

        Returns:
            True when the rider has reached its target.
        """
        if self._is_blocked():
            self.wait_ticks += 1
            return False
        self.wait_ticks = 0
        new_pos, self.waypoints, moved = _PLANNER.advance(
            self.position, self.waypoints, self.speed
        )
        self.x, self.y = new_pos
        self.odometer += moved
        return self.target is not None and self.position == self.target

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing a status change."""
        entry = {
            "time": _now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state_name,
            "orders": [o.id for o in self.orders],
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s", self.rider_id, entry)
