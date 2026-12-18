"""Rider model: state machine, street movement and event logging."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial rider attributes (PRD 2.1): location (400, 400), speed 10 units/tick.
RIDER_SPEED = 10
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
MAX_LOG_ENTRIES = 10000


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate (0-800).
        y: Current y coordinate (0-800).
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders assigned to this rider, including completed ones
            kept as delivery history.
        special_case: True while the rider is aligned with its target on
            one axis (directly above or below / beside it).
        log: List of status-change entries. Each entry is a dict with keys
            ``event``, ``order_id``, ``time``, ``rider_id``, ``x``, ``y``
            and ``state``.
    """

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = RIDER_SPEED) -> None:
        """Create a rider at the given location.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _now() -> int:
        """Return the current simulation tick."""
        return globalvar.get_value("sim_time", 0)

    @property
    def position(self) -> tuple:
        """Current location as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def location(self) -> tuple:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def pos(self) -> tuple:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the order currently being served, or None.

        The current order is the first order in ``orders`` that has not
        been completed.
        """
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of assigned orders that are not yet completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("Rider %s %s order=%s", self.rider_id, event, order_id)

    def _move_towards(self, tx: int, ty: int) -> bool:
        """Move one tick toward a target along streets.

        Args:
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            True if the rider has reached the target after moving.
        """
        self.x, self.y = PathPlanner.step(self.x, self.y, tx, ty, self.speed)
        arrived = (self.x, self.y) == (tx, ty)
        self.special_case = (not arrived) and (self.x == tx or self.y == ty)
        return arrived

    def _accept(self, order) -> None:
        """Transition from idle to picking up for ``order``."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _finish(self, order) -> None:
        """Complete ``order`` and move on to the next pending order if any."""
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        self.special_case = False
        next_order = self.current_order()
        if next_order is not None:
            self._accept(next_order)
        else:
            self.state = STATE_IDLE

    # ------------------------------------------------------------------ #
    # Public behaviour
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions:

        * Idle (0) -> Picking up (1) when an order is assigned.
        * Picking up (1) -> Delivering (2) on arrival at the restaurant.
        * Delivering (2) -> Picking up (1) on delivery of an order, if
          another order is waiting; otherwise -> Idle (0).
        """
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._accept(order)

        if self.state == STATE_PICKING_UP:
            if self._move_towards(*order.res_pos):
                order.status = "delivering"
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            if self._move_towards(*order.cus_pos):
                self._finish(order)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
