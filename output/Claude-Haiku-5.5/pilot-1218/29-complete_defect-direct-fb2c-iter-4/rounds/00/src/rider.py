"""Rider model: state machine, movement and event logging."""

import logging
from typing import Dict, List, Optional, Tuple

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 50
START_POSITION = (50, 50)


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(get_value("tick", 0) or 0)


def _all_riders() -> list:
    """Return the global rider list (empty if unset)."""
    return get_value("riders", []) or []


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current grid-centre position.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while moving straight to a target or yielding.
        log: Chronological event entries (dicts with "event" and "order_id").
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED,
                 start: Tuple[int, int] = START_POSITION) -> None:
        """Create a rider in the idle state and log its spawn.

        Args:
            rider_id: Unique identifier assigned by the system.
            speed: Movement speed in units per tick.
            start: Initial (x, y) position; snapped to a grid centre.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = PathPlanner.snap(*start)
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List = []
        self.special_case = False
        self.log: List[Dict] = []
        self._log("spawn", None)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider's log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order ID, or None.
        """
        entry = {
            "time": _current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %d: %s order=%s", self.rider_id, event, order_id)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the state transitions:
        idle -> picking up when an order is assigned,
        picking up -> delivering on reaching the restaurant,
        delivering -> idle on reaching the customer.
        """
        tick = _current_tick()
        if self.state == IDLE and self.orders:
            self.state = PICKING_UP
            self.special_case = False
            order = self.orders[0]
            order.mark_accepted(tick)
            self._log("accepted_order", order.id)

        if not self.orders:
            self.state = IDLE
            self.special_case = False
            return

        order = self.orders[0]
        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        if (self.x, self.y) == target:
            self._arrive(order, tick)
            return

        tx, ty = target
        self.special_case = PathPlanner.is_direct(self.x, self.y, tx, ty)
        nx, ny = PathPlanner.next_position(self.x, self.y, tx, ty, self.speed)
        if PathPlanner.is_blocked(self, nx, ny, _all_riders()):
            self.special_case = True  # yield to a higher-priority rider
            return
        self.x, self.y = nx, ny

    def _arrive(self, order, tick: int) -> None:
        """Handle arrival at the current target.

        Args:
            order: The active order.
            tick: Current simulation tick.
        """
        if self.state == PICKING_UP:
            order.mark_picked_up(tick)
            self.state = DELIVERING
            self._log("arrived_at_merchant", order.id)
            return

        self.orders.pop(0)
        order.complete(tick)
        fee = int(get_value("order_fee", 100) or 0)
        get_value("funds")
        from globalvar import set_value  # local import avoids clutter at top
        set_value("funds", int(get_value("funds", 0) or 0) + fee)
        self.state = IDLE
        self.special_case = False
        self._log("delivered_to_customer", order.id)

    def planned_stops(self) -> list:
        """Return the remaining stops in service order.

        Returns:
            A list of (x, y) stops for all assigned orders.
        """
        stops = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == DELIVERING:
                stops.append(order.cus_pos)
            else:
                stops.append(order.res_pos)
                stops.append(order.cus_pos)
        return stops

    def route_points(self) -> list:
        """Return the full street route from the current position.

        Returns:
            Polyline of (x, y) points covering all remaining stops.
        """
        return PathPlanner.plan_route([(self.x, self.y)] + self.planned_stops())
