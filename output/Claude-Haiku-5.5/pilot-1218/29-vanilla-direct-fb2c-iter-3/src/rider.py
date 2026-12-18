"""Rider model: state machine, movement and event logging."""

import logging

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

START_X = 435
START_Y = 385
DEFAULT_SPEED = 10


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    State transitions:
        Idle (0) -> Picking Up (1) when an order is queued (on the next tick).
        Picking Up (1) -> Delivering (2) on reaching the restaurant.
        Delivering (2) -> Idle (0) on delivering the last queued order.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders in FIFO service order.
        special_case: True while the rider is directly above/below its target.
        log: Event entries with keys "event" and "order_id" (plus details).
    """

    def __init__(self, rider_id):
        """Create a rider at the default start location in idle state.

        The rider registers itself in the global rider list, replacing any
        existing rider with the same ID.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x = START_X
        self.y = START_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._register()
        self._record("spawn", None)

    def _register(self):
        """Register this rider in the global rider list (no duplicate IDs)."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        riders[:] = [r for r in riders if r.rider_id != self.rider_id]
        riders.append(self)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _current_tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick") or 0

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        entry = {
            "time": self._current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)

    def _advance_towards(self, target):
        """Move one tick toward ``target`` along the street grid."""
        self.x, self.y = PathPlanner.next_position(self.position, target, self.speed)
        self.special_case = self.x == target[0] and self.y != target[1]

    def move(self):
        """Advance the rider by one tick and handle state transitions.

        An idle rider with a queued order accepts it on this tick (state becomes
        picking up, event logged) and starts moving on the following ticks.
        Picking-up riders head to the restaurant; on arrival they switch to
        delivering. Delivering riders head to the customer; on arrival the order
        is completed and removed, and the rider returns to idle or picks up the
        next queued order.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning(
                    "Rider %s had no orders in state %s; resetting to idle",
                    self.rider_id,
                    self.state,
                )
                self.state = STATE_IDLE
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._record("accepted_order", self.orders[0].id)
            return

        order = self.orders[0]

        if self.state == STATE_PICKING_UP:
            if self.position != order.res_pos:
                self._advance_towards(order.res_pos)
            if self.position == order.res_pos:
                self.state = STATE_DELIVERING
                self.special_case = False
                self._record("arrived_at_merchant", order.id)

        elif self.state == STATE_DELIVERING:
            if self.position != order.cus_pos:
                self._advance_towards(order.cus_pos)
            if self.position == order.cus_pos:
                order.complete(self._current_tick())
                self.orders.remove(order)
                self.special_case = False
                self._record("delivered_to_customer", order.id)
                self.state = STATE_PICKING_UP if self.orders else STATE_IDLE

    def to_dict(self):
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
