"""Rider model: state machine, movement along streets and order handling.

Rider states:
    0 (STATE_IDLE):        available for new orders
    1 (STATE_PICKING_UP):  driving to the restaurant of the current order
    2 (STATE_DELIVERING):  driving to the customer of the current order

Event log entries (``rider.log``) are dicts with the keys ``time``, ``event``,
``order_id``, ``rider_id``, ``x``, ``y`` and ``state``. Events are one of
"spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

DEFAULT_SPEED = 10
# Initial location: a road point (mid-block on the y=400 east-west street),
# as riders are initialised on a road (PRD section 2.1).
START_X = 450
START_Y = 400

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Every rider registers itself in the global "riders" list on creation so
    that it is visible to order assignment.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider, including completed
            ones kept as delivery history.
        special_case: True while the rider moves straight up/down to a target.
        log: Chronological list of status-change events.
        clock: Number of ticks this rider has processed via move().
    """

    def __init__(
        self,
        rider_id: int,
        x: int = START_X,
        y: int = START_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider on a road, idle, register it and log the spawn.

        Args:
            rider_id: Unique identifier.
            x: Starting x coordinate (default 450).
            y: Starting y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = speed
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.clock: int = 0
        self._register()
        self._record("spawn")

    def _register(self) -> None:
        """Add this rider to the global rider list if it is not already there."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        if not any(r is self for r in riders):
            riders.append(self)

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Tuple[int, int]:
        """Current location as an ``(x, y)`` tuple."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Current location as an ``(x, y)`` tuple (alias of position)."""
        return self.x, self.y

    def current_order(self) -> Optional[Order]:
        """Return the first order that is not yet completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return all assigned orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def active_load(self) -> int:
        """Return the number of orders not yet completed."""
        return len(self.active_orders())

    def is_idle(self) -> bool:
        """Return True if the rider is in the idle state."""
        return self.state == STATE_IDLE

    def now(self) -> int:
        """Return the current time used for timestamps.

        This is the larger of the global simulation tick (driven by
        SystemManager.tick) and this rider's own move counter.
        """
        return max(globalvar.get_value("time", 0), self.clock)

    # ------------------------------------------------------------------ #
    # State handling
    # ------------------------------------------------------------------ #
    def accept_pending_orders(self) -> None:
        """Accept newly assigned orders and log "accepted_order" events.

        An idle rider that accepts an order moves to the picking-up state.
        """
        for order in self.orders:
            if order.status != "completed" and not order.accepted:
                order.accepted = True
                self._record("accepted_order", order.id)
                if self.state == STATE_IDLE:
                    self.state = STATE_PICKING_UP

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles acceptance of new orders, movement toward the restaurant or
        customer, and the transitions Picking Up -> Delivering (on arrival at
        the restaurant) and Delivering -> Picking Up / Idle (on delivery).
        """
        self.clock += 1
        self.accept_pending_orders()
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        if order.status == "assigned":
            order.status = "picking_up"

        if self.state == STATE_PICKING_UP:
            self._advance(order, order.restaurant_x, order.restaurant_y)
            if self._at(order.restaurant_x, order.restaurant_y):
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            self._advance(order, order.customer_x, order.customer_y)
            if self._at(order.customer_x, order.customer_y):
                self._complete_order(order)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "log": self.log,
        }

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _advance(self, order: Order, tx: int, ty: int) -> None:
        """Move toward (tx, ty) by one tick and update the order distance."""
        step = _planner.next_step(self.x, self.y, tx, ty, self.speed)
        self.x, self.y = step.x, step.y
        self.special_case = step.special_case
        order.distance += float(step.moved)

    def _at(self, x: int, y: int) -> bool:
        """Return True if the rider is located at (x, y)."""
        return self.x == x and self.y == y

    def _complete_order(self, order: Order) -> None:
        """Finish the delivery of an order and release the rider if free."""
        order.complete(self.now())
        self._record("delivered_to_customer", order.id)
        self.special_case = False
        self.state = STATE_PICKING_UP if self.current_order() is not None else STATE_IDLE
        logger.debug("Rider %s completed order %s", self.rider_id, order.id)

    def _record(self, event: str, order_id: Optional[int] = None) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "time": self.now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event %s order=%s", self.rider_id, event, order_id)
