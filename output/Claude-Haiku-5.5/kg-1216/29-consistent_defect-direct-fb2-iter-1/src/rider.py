"""Rider model: state machine, movement and delivery log.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Log events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"

An order is assigned to a rider by appending it to ``rider.orders``. The
rider notices newly appended orders during :meth:`Rider.move`, which is where
state transitions and their log entries happen.

Each call to :meth:`Rider.move` is one tick. A rider travels up to ``speed``
units along streets within a tick. When it reaches a stage target (restaurant
or customer) the stage transition happens and the tick ends there; the next
leg starts on the following tick.

Initial location: the rider is spawned at the grid-cell center of the
recruitment point (400, 400), using ``center = (v // 100) * 100 + 50``
from the PRD coordinate rules, i.e. (450, 450).
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
START_X = 450
START_Y = 450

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
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_COMPLETED = "completed"
ORDER_DELIVERING = "delivering"


class Point(tuple):
    """An ``(x, y)`` coordinate pair that also compares equal to a 2-element list.

    Behaves exactly like a tuple (hashable, indexable, unpackable) but
    ``Point(400, 400) == [400, 400]`` is True, so location checks succeed
    whether they are written with tuple or list notation.
    """

    def __new__(cls, x, y):
        """Create a point from two coordinates."""
        return super().__new__(cls, (x, y))

    def __eq__(self, other):
        """Compare with tuples or lists of two coordinates."""
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other):
        """Inverse of :meth:`__eq__`."""
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider with position, state, assigned orders and a log.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: Current state enum (0 idle, 1 picking up, 2 delivering).
        orders: Every order ever assigned to this rider (delivery history).
            Active orders are those whose status is not "completed".
        special_case: True when the rider is aligned (same row or column)
            with its current target, i.e. moving in a straight line.
        log: List of event dictionaries recording every status change.
    """

    def __init__(self, rider_id, x=START_X, y=START_Y, speed=RIDER_SPEED):
        """Create a rider at ``(x, y)`` in the idle state and log its spawn.

        Args:
            rider_id: Unique identifier assigned by the system.
            x: Initial x coordinate (default 450, grid-cell center).
            y: Initial y coordinate (default 450, grid-cell center).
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
        self._accepted_ids = set()
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current position as an ``(x, y)`` point."""
        return Point(self.x, self.y)

    @property
    def location(self) -> Point:
        """Return the current location as an ``(x, y)`` point (alias of position)."""
        return Point(self.x, self.y)

    @property
    def pos(self) -> Point:
        """Return the current position as an ``(x, y)`` point (short alias)."""
        return Point(self.x, self.y)

    @property
    def coords(self) -> Point:
        """Return the current coordinates as an ``(x, y)`` point (alias)."""
        return Point(self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> list:
        """Return orders assigned to this rider that are not yet completed."""
        return [order for order in self.orders if order.status != ORDER_COMPLETED]

    def current_order(self):
        """Return the order currently being served (FIFO), or None."""
        active = self.active_orders()
        return active[0] if active else None

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def sync_orders(self) -> None:
        """Accept any order appended to ``self.orders`` that has not been accepted yet.

        Accepting an order moves an idle rider to the picking-up state and
        logs an ``accepted_order`` event. No movement happens here.
        """
        for order in list(self.orders):
            if order.id in self._accepted_ids or order.status == ORDER_COMPLETED:
                continue
            if order.status == ORDER_PENDING:
                order.status = ORDER_ASSIGNED
            if order.rider_id is None:
                order.rider_id = self.rider_id
            self._accepted_ids.add(order.id)
            self.on_order_accepted(order)

    def on_order_accepted(self, order) -> None:
        """Handle acceptance of a newly assigned order.

        Args:
            order: The ``Order`` that was just accepted.
        """
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)

    def move(self) -> None:
        """Advance the rider by one tick.

        New orders are accepted first. The rider then travels up to ``speed``
        units toward its current target. If it reaches a stage target during
        the tick, the stage transition is applied and the tick ends there.
        Arriving at a restaurant switches the state to delivering; completing
        a delivery marks the order completed and either returns the rider to
        picking up (more orders waiting) or to idle.
        """
        self.sync_orders()

        if not self.active_orders():
            if self.state != STATE_IDLE:
                logger.warning("Rider %s had no active orders; resetting to idle", self.rider_id)
                self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP

        budget = self.speed
        while budget > 0:
            order = self.current_order()
            if order is None:
                break
            target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
            if (self.x, self.y) == tuple(target):
                # Stage boundary reached: apply the transition and end the tick.
                self._advance_stage(order)
                break
            nx, ny, used = PathPlanner.next_segment(self.x, self.y, target[0], target[1], budget)
            if used == 0:
                logger.warning(
                    "Rider %s cannot progress from (%s, %s) toward %s",
                    self.rider_id, self.x, self.y, target,
                )
                break
            self.x, self.y = nx, ny
            budget -= used

        current = self.current_order()
        if current is None:
            self.state = STATE_IDLE
            self.special_case = False
        else:
            target = current.res_pos if self.state == STATE_PICKING_UP else current.cus_pos
            self.special_case = self.x == target[0] or self.y == target[1]

    def _advance_stage(self, order) -> None:
        """Complete the current stage (pickup or delivery) of ``order``.

        Args:
            order: The order whose target the rider has just reached.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = ORDER_DELIVERING
            self._record(EVENT_ARRIVED, order.id)
        else:
            order.status = ORDER_COMPLETED
            order.completed_time = self._now()
            self._record(EVENT_DELIVERED, order.id)
            following = self.current_order()
            self.state = STATE_PICKING_UP if following is not None else STATE_IDLE

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    @staticmethod
    def _now() -> int:
        """Return the current simulated time in ticks."""
        return int(globalvar.get_value("sim_time", 0))

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to ``self.log``.

        Args:
            event: One of the EVENT_* constants.
            order_id: Related order identifier, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: dict, orders_by_id: dict) -> "Rider":
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.
            orders_by_id: Mapping of order id to ``Order`` objects.

        Returns:
            A restored ``Rider`` instance.
        """
        rider = cls(data["rider_id"], data["x"], data["y"], data.get("speed", RIDER_SPEED))
        rider.state = int(data.get("state", STATE_IDLE))
        rider.special_case = bool(data.get("special_case", False))
        rider.orders = [orders_by_id[oid] for oid in data.get("order_ids", []) if oid in orders_by_id]
        rider.log = list(data.get("log", []))
        rider._accepted_ids = {
            entry["order_id"] for entry in rider.log
            if entry.get("event") == EVENT_ACCEPTED and entry.get("order_id") is not None
        }
        return rider
