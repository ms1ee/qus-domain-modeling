"""Rider model: movement, state machine, and delivery bookkeeping.

State machine:
    0 = IDLE
    1 = PICKING_UP
    2 = DELIVERING

Transitions:
    IDLE (0)        -> PICKING_UP (1)  when an order is accepted
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant
    DELIVERING (2)  -> PICKING_UP (1)  when a further order is accepted after
                                       a delivery
    DELIVERING (2)  -> IDLE (0)        when the delivery completes and no
                                       further order is pending; the completed
                                       order is released from the rider's list
                                       (its history stays in the order log and
                                       the rider event log)
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial attributes: grid cell centre (PRD 3.4 formula applied to 400),
# speed 10 units/tick.
START_X = 450
START_Y = 450
RIDER_SPEED = 10

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
VALID_STATES = (STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING)

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


def _now() -> int:
    """Return the current simulation tick from the global store."""
    return globalvar.get_value("time", 0)


class Rider:
    """A delivery rider that moves on the street grid and carries orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Currently assigned orders that are not yet delivered.
        special_case: True while the rider is directly above, below, or level
            with its current target.
        log: Event history; each entry is a dict with keys "event",
            "order_id", "time", "x", "y", and "state".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at location (450, 450) with speed 10.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of :attr:`position`: current (x, y) tuple."""
        return (self.x, self.y)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def active_order(self) -> Optional[Any]:
        """Return the first assigned order that has not been completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders that have not been completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def is_idle(self) -> bool:
        """Return True if the rider has no work and is in the idle state."""
        return self.state == STATE_IDLE and self.active_order() is None

    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept(self, order: Any) -> None:
        """Accept an order: enter the picking up state.

        Args:
            order: The order to accept.
        """
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        order.accepted_time = _now()
        self._record("accepted_order", order.id)

    def _handle_arrival(self, order: Any) -> None:
        """Process arrival at the current target.

        Arrival at the restaurant switches to delivering. Arrival at the
        customer completes the order, releases it from the rider's list, and
        either accepts the next pending order or returns the rider to idle.

        Args:
            order: The active order whose target was reached.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            order.pickup_time = _now()
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(_now())
            self._record("delivered_to_customer", order.id)
            self.special_case = False
            if order in self.orders:
                self.orders.remove(order)
            next_order = self.active_order()
            if next_order is not None:
                self._accept(next_order)
            else:
                self.state = STATE_IDLE

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts a newly assigned order if idle, moves toward the current
        target (restaurant while picking up, customer while delivering) along
        the streets, and processes arrival. Errors are logged and the rider is
        reset to a consistent state rather than propagating.
        """
        try:
            order = self.active_order()
            if order is None:
                if self.state != STATE_IDLE:
                    self.state = STATE_IDLE
                self.special_case = False
                return

            if self.state == STATE_IDLE:
                self._accept(order)

            if self.state == STATE_PICKING_UP:
                target = order.res_pos
            else:
                target = order.cus_pos

            if self.position != target:
                self.x, self.y, self.special_case = self._planner.step(
                    self.x, self.y, target[0], target[1], self.speed)
            if self.position == target:
                self.special_case = False
                self._handle_arrival(order)
        except Exception:  # pragma: no cover - defensive recovery
            logger.exception("Rider %d failed to move; resetting state",
                             self.rider_id)
            self.state = STATE_IDLE
            self.special_case = False

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name()})")
