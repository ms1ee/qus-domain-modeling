"""Rider model: state machine, street-based movement and event logging.

State machine (see PRD 2.2):
    IDLE (0)        -> PICKING_UP (1)  when an order is assigned
    PICKING_UP (1)  -> DELIVERING (2)  on reaching the restaurant
    DELIVERING (2)  -> PICKING_UP (1)  on delivery, if another order is queued
    DELIVERING (2)  -> IDLE (0)        on delivery, if no order is queued

Every status change is recorded in ``Rider.log`` as a dict with the keys
``event``, ``order_id``, ``time``, ``x``, ``y`` and ``state``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

if TYPE_CHECKING:
    from order_model import Order

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

# Initial speed per PRD 2.1 (units per tick).
DEFAULT_SPEED = 10

# Riders are initialized on a road. The PRD's grid center rule
# center = (grid // 100) * 100 + 50 applied to the spawn location (400, 400)
# gives (450, 450), a road point that is not an integer-hundred location.
SPAWN_LOCATION: Tuple[int, int] = (400, 400)
START_POSITION: Tuple[int, int] = (
    (SPAWN_LOCATION[0] // 100) * 100 + 50,
    (SPAWN_LOCATION[1] // 100) * 100 + 50,
)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Point(tuple):
    """An (x, y) coordinate that also compares equal to a two-item list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, (list, tuple)) and len(other) == 2:
            return tuple(self) == tuple(other)
        return False

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class OrderList(list):
    """List of a rider's orders. Appending an order assigns it to the rider.

    Appending to a rider's list starts the pickup transition immediately if
    the rider is idle, so the Idle -> Picking Up change happens at assignment.
    """

    def __init__(self, owner: "Rider") -> None:
        super().__init__()
        self._owner = owner

    def append(self, order: "Order") -> None:
        """Append ``order`` and notify the owning rider."""
        super().append(order)
        self._owner._on_order_added(order)


class Rider:
    """A delivery rider that moves along the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: IDLE, PICKING_UP or DELIVERING.
        orders: Every order ever assigned, in assignment order. Completed
            orders stay in the list as delivery history.
        special_case: True while the rider is directly above or below its
            current target and moves along a single street.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the default start position.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = START_POSITION[0]
        self.y: int = START_POSITION[1]
        self.speed: int = DEFAULT_SPEED
        self.state: int = IDLE
        self.orders: OrderList = OrderList(self)
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None)
        logger.info("Rider #%d spawned at %s", self.rider_id, self.position)

    # ------------------------------------------------------------------ #
    # Properties and queries
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return Point((self.x, self.y))

    @property
    def location(self) -> Point:
        """Alias of ``position``: return the current (x, y) location."""
        return Point((self.x, self.y))

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List["Order"]:
        """Return orders that are not yet completed, in queue order."""
        return [order for order in self.orders if not order.is_completed]

    def current_order(self) -> Optional["Order"]:
        """Return the order the rider is currently serving, if any."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is free to accept a new order."""
        return self.state == IDLE and self.current_order() is None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self, advance_clock: bool = True) -> None:
        """Advance the rider by one tick.

        Handles state transitions (and their log entries) and moves the
        rider along the street network toward the current target.

        Args:
            advance_clock: When True (default) this call advances the global
                simulation clock by one tick. The system passes False after
                advancing the clock itself, so all riders share one tick.
        """
        if advance_clock:
            globalvar.set_value("tick", self._now() + 1)

        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                logger.warning("Rider #%d had no order; resetting to idle", self.rider_id)
                self.state = IDLE
            self.special_case = False
            return

        if self.state == IDLE:
            self._begin_pickup(order)

        if self.state == PICKING_UP:
            self._step_towards(order.res_pos)
            if self.position == order.res_pos:
                self._arrive_at_merchant(order)
        elif self.state == DELIVERING:
            self._step_towards(order.cus_pos)
            if self.position == order.cus_pos:
                self._deliver(order)

    def _on_order_added(self, order: "Order") -> None:
        """Start pickup immediately when an idle rider receives an order.

        Args:
            order: The order that was appended to ``orders``.
        """
        if self.state == IDLE and self.current_order() is order:
            self._begin_pickup(order)

    def _now(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name (see module constants).
            order_id: Related order ID, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state_name,
        })

    def _step_towards(self, target: Tuple[int, int]) -> None:
        """Move one tick toward ``target`` along the street network.

        Args:
            target: Destination (x, y).
        """
        tx, ty = target
        self.special_case = self.x == tx and self.y != ty
        if (self.x, self.y) == (tx, ty):
            return
        self.x, self.y = PathPlanner.next_position((self.x, self.y), (tx, ty), self.speed)

    def _begin_pickup(self, order: "Order") -> None:
        """Transition to PICKING_UP for ``order``.

        Args:
            order: The order being accepted.
        """
        self.state = PICKING_UP
        order.mark_picking_up()
        self._record(EVENT_ACCEPTED, order.id)
        logger.info("Rider #%d accepted order #%d", self.rider_id, order.id)

    def _arrive_at_merchant(self, order: "Order") -> None:
        """Transition to DELIVERING after reaching the restaurant.

        Args:
            order: The order whose food was picked up.
        """
        self.state = DELIVERING
        order.mark_delivering(self._now())
        self._record(EVENT_ARRIVED, order.id)
        logger.info("Rider #%d picked up order #%d", self.rider_id, order.id)

    def _deliver(self, order: "Order") -> None:
        """Complete ``order`` and move on to the next queued order, if any.

        Args:
            order: The order that has just been delivered.
        """
        order.complete(self._now())
        self._record(EVENT_DELIVERED, order.id)
        logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)
        self.special_case = False
        next_order = self.current_order()
        if next_order is not None:
            self._begin_pickup(next_order)
        else:
            self.state = IDLE

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name})")
