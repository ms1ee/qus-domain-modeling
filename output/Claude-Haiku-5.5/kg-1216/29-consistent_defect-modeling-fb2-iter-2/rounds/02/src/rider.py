"""Rider model: state machine, movement and order handling.

A rider is either idle (0), picking up at a restaurant (1) or delivering to
a customer (2). Orders are appended to ``rider.orders`` by the assignment
logic; the rider picks them up in FIFO order during :meth:`Rider.move`.
Every status change is recorded in ``rider.log``.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

# Initial rider attributes (PRD section 2.1): location (400, 400), speed 10 units/tick.
SPAWN_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider moving on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders ever assigned, in assignment order (history).
        special_case: True while the rider is directly above or below its target.
        log: Chronological list of status-change records. Each record is a dict
            with at least the keys ``"event"`` and ``"order_id"``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point (400, 400) in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = rider_id
        self.x: int = SPAWN_X
        self.y: int = SPAWN_Y
        self.speed: int = SPAWN_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record_event(EVENT_SPAWN, None)

    @property
    def location(self) -> Tuple[int, int]:
        """Return the current location as ``(x, y)``."""
        return self.x, self.y

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current position as ``(x, y)``."""
        return self.x, self.y

    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been delivered, in FIFO order."""
        return [order for order in self.orders if order.is_active()]

    def current_order(self) -> Optional[Order]:
        """Return the order being handled now, or None if the rider is free."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is idle."""
        return self.state == STATE_IDLE

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle-to-pickup transitions for newly assigned orders, moves the
        rider along the street grid toward its current target, and processes
        arrival at the restaurant (pickup) or at the customer (delivery).
        """
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._begin_pickup(order)

        target = self._target_for(order)
        if self.position != target:
            self.x, self.y = PathPlanner.next_position(
                self.x, self.y, target[0], target[1], self.speed
            )
            self.special_case = self.x == target[0] and self.y != target[1]

        if self.position == target:
            self._on_arrival(order)

    def _target_for(self, order: Order) -> Tuple[int, int]:
        """Return the current destination for the given order."""
        if self.state == STATE_PICKING_UP:
            return order.restaurant
        return order.customer

    def _begin_pickup(self, order: Order) -> None:
        """Start working on an order: transition to picking up."""
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self._record_event(EVENT_ACCEPTED, order.id)

    def _on_arrival(self, order: Order) -> None:
        """Handle arrival at the restaurant or at the customer."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_delivering()
            self._record_event(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == STATE_DELIVERING:
            tick = int(globalvar.get_value("current_tick", 0) or 0)
            order.mark_completed(tick)
            self._record_event(EVENT_DELIVERED, order.id)
            next_order = self.current_order()
            if next_order is None:
                self.state = STATE_IDLE
                self.special_case = False
            else:
                self._begin_pickup(next_order)

    def _record_event(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log."""
        tick = int(globalvar.get_value("current_tick", 0) or 0)
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s tick %s event %s order %s", self.rider_id, tick, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
