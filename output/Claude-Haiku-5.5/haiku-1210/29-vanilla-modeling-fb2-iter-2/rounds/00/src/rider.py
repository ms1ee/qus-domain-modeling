"""Rider model: state machine, grid movement and order bookkeeping."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
DEFAULT_X = 435
DEFAULT_Y = 385

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Orders are assigned by appending them to ``orders``. The first order in the
    list is the active one. State transitions:
        IDLE -> PICKING_UP   when an order is present (event "accepted_order")
        PICKING_UP -> DELIVERING on reaching the restaurant ("arrived_at_merchant")
        DELIVERING -> IDLE (or PICKING_UP for the next order) on delivery
        ("delivered_to_customer")

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (list of Order objects).
        special_case: True while moving in a straight line to the target.
        log: Status change history; each entry has keys including "event" and "order_id".
    """

    def __init__(self, rider_id: int, x: int = DEFAULT_X, y: int = DEFAULT_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.waypoints: List[Tuple[int, int]] = []
        self.planner = PathPlanner()
        self.distance_travelled = 0.0
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def is_idle(self) -> bool:
        """Return True when the rider has no state and no orders."""
        return self.state == STATE_IDLE and not self.orders

    def move(self):
        """Advance the rider by one tick.

        Performs at most ``speed`` units of movement along the planned route and
        applies any state transition triggered by arrival.

        Returns:
            The completed Order if a delivery finished this tick, otherwise None.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had state %d without orders; resetting to idle",
                               self.rider_id, self.state)
                self.state = STATE_IDLE
                self.waypoints = []
            return None

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self.waypoints = []
            order.status = "picking_up"
            self._record(EVENT_ACCEPTED, order.id)

        if self.state == STATE_PICKING_UP:
            self._advance(order.restaurant)
            if self.position == tuple(order.restaurant):
                self.state = STATE_DELIVERING
                self.waypoints = []
                order.status = "delivering"
                self._record(EVENT_ARRIVED, order.id)
            return None

        if self.state == STATE_DELIVERING:
            self._advance(order.customer)
            if self.position == tuple(order.customer):
                order.complete(globalvar.get_value("current_tick", 0))
                self.orders.pop(0)
                self.waypoints = []
                self._record(EVENT_DELIVERED, order.id)
                self.state = STATE_PICKING_UP if self.orders else STATE_IDLE
                return order
        return None

    def _advance(self, target: Tuple[int, int]) -> None:
        """Move up to ``speed`` units toward ``target`` along the planned waypoints."""
        if not self.waypoints and self.position != tuple(target):
            self.special_case = PathPlanner.is_special_case(self.position, target)
            self.waypoints = self.planner.plan(self.position, target)

        remaining = self.speed
        while remaining > 0 and self.waypoints:
            wx, wy = self.waypoints[0]
            if self.x != wx:
                step = min(abs(wx - self.x), remaining)
                self.x += step if wx > self.x else -step
            elif self.y != wy:
                step = min(abs(wy - self.y), remaining)
                self.y += step if wy > self.y else -step
            else:
                self.waypoints.pop(0)
                continue
            remaining -= step
            self.distance_travelled += step
            if (self.x, self.y) == (wx, wy):
                self.waypoints.pop(0)

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "tick": int(globalvar.get_value("current_tick", 0) or 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "state": self.state,
            "x": self.x,
            "y": self.y,
        })
