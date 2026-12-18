"""Rider entity: state machine, street-based movement and event logging."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from order_model import (
    ACTIVE_STATUSES,
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PICKING_UP,
    Order,
)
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

DEFAULT_START = (435, 385)
DEFAULT_SPEED = 10
MOVE_DISTANCE_PER_TICK = 20

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves along streets and serves orders in FIFO order.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Speed attribute (units/tick) from the rider's initial attributes.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders assigned to this rider, including completed ones.
        special_case: True while moving straight toward a target directly
            above or below.
        log: Chronological list of event dictionaries. Each dictionary has
            the keys time, event, order_id, rider_id, x, y, location, and state.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start point in the idle state.

        Args:
            rider_id: Unique identifier for the rider.
        """
        params = globalvar.get_value("params", {}) or {}
        self.rider_id: int = int(rider_id)
        self.x: int = int(params.get("rider_start_x", DEFAULT_START[0]))
        self.y: int = int(params.get("rider_start_y", DEFAULT_START[1]))
        self.speed: int = int(params.get("rider_speed", DEFAULT_SPEED))
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> tuple:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def location(self) -> tuple:
        """Return the current (x, y) location (alias of position)."""
        return (self.x, self.y)

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status in ACTIVE_STATUSES]

    def current_order(self) -> Optional[Order]:
        """Return the order being served now (FIFO head), or None."""
        active = self.active_orders()
        return active[0] if active else None

    def _now(self) -> int:
        """Return the current global tick."""
        return int(globalvar.get_value("time", 0))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.
        """
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "location": [self.x, self.y],
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d event=%s order=%s pos=(%d,%d)",
                     self.rider_id, event, order_id, self.x, self.y)

    def _update_state(self) -> None:
        """Derive the rider state from the FIFO head order."""
        current = self.current_order()
        if current is None:
            self.state = STATE_IDLE
        elif current.status == ORDER_DELIVERING:
            self.state = STATE_DELIVERING
        else:
            self.state = STATE_PICKING_UP

    def move(self) -> None:
        """Advance the rider by one tick.

        The steps are:
        1. Log acceptance for newly assigned orders.
        2. Move up to MOVE_DISTANCE_PER_TICK units along streets toward the
           current target.
        3. On reaching a restaurant, switch to delivering and log arrival.
        4. On reaching a customer, mark the order completed and log delivery.
        5. Update the state to idle, picking up, or delivering.
        """
        now = self._now()
        for order in self.active_orders():
            if order.accepted_time is None:
                order.accepted_time = now
                self._update_state()
                self._record(EVENT_ACCEPTED, order.id)

        budget = MOVE_DISTANCE_PER_TICK
        while True:
            current = self.current_order()
            if current is None:
                self._update_state()
                self.special_case = False
                return

            if current.status == ORDER_ASSIGNED:
                current.status = ORDER_PICKING_UP
            target = (current.res_pos if current.status == ORDER_PICKING_UP
                      else current.cus_pos)

            if self.position == target:
                if current.status == ORDER_PICKING_UP:
                    current.status = ORDER_DELIVERING
                    self._update_state()
                    self._record(EVENT_ARRIVED_MERCHANT, current.id)
                else:
                    current.status = ORDER_COMPLETED
                    current.completed_time = now
                    self._update_state()
                    self._record(EVENT_DELIVERED, current.id)
                continue

            if budget <= 0:
                break

            self.special_case = self._planner.is_directly_above_or_below(
                self.position, target)
            wx, wy = self._planner.next_waypoint(self.position, target)
            dx = wx - self.x
            dy = wy - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                break
            step = min(budget, dist)
            if dx != 0:
                self.x += step if dx > 0 else -step
            else:
                self.y += step if dy > 0 else -step
            budget -= step

        self._update_state()

    def recover(self) -> None:
        """Reset derived fields after an error so the rider is consistent."""
        self.special_case = False
        self._update_state()

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={STATE_NAMES.get(self.state, '?')})")
