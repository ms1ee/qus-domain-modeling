"""Rider model: state machine, movement and delivery log.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Log events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 20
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

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

ORDER_COMPLETED = "completed"
ORDER_DELIVERING = "delivering"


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
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 20).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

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
    def on_order_accepted(self, order) -> None:
        """Handle acceptance of a newly assigned order.

        An idle rider transitions to the picking-up state. The acceptance is
        logged with the order identifier.

        Args:
            order: The ``Order`` that was just appended to ``self.orders``.
        """
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)

    def move(self) -> None:
        """Advance the rider by one tick.

        The rider spends up to ``speed`` units of travel on the current
        target. Arriving at a restaurant switches the state to delivering;
        completing a delivery marks the order completed and either returns
        the rider to picking up (if more orders are waiting) or to idle.
        """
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
            if self.position == target:
                self._advance_stage(order)
                continue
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
        return rider
