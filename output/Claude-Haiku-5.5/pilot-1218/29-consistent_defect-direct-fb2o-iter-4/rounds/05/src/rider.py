"""Rider entity: state machine, movement and delivery logging."""

import logging

import config
import globalvar
from order_model import ORDER_COMPLETED, current_tick
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Rider state enumeration: 0 idle, 1 picking up, 2 delivering.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Point(tuple):
    """An (x, y) tuple that also compares equal to a list with the same values."""

    __hash__ = tuple.__hash__

    def __eq__(self, other):
        if isinstance(other, list):
            other = tuple(other)
        return tuple.__eq__(self, other)

    def __ne__(self, other):
        return not self.__eq__(other)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current coordinates.
        speed (int): Units moved per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Orders currently assigned and not yet delivered.
        history (list[Order]): Completed orders (delivery history).
        special_case (bool): True while moving directly above/below the target.
        log (list[dict]): Status-change records with keys "event", "order_id",
            "tick", "x", "y" and "state".
    """

    def __init__(self, rider_id):
        """Create an idle rider at the default start position.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x = config.RIDER_START_X
        self.y = config.RIDER_START_Y
        self.speed = config.RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.history = []
        self.special_case = False
        self.log = []
        self._wait_ticks = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current (x, y) position."""
        return Point((self.x, self.y))

    @property
    def location(self):
        """Current (x, y) location (alias of ``position``)."""
        return Point((self.x, self.y))

    def active_order(self):
        """Return the first assigned order that is not completed, or None."""
        for order in self.orders:
            if order.status != ORDER_COMPLETED:
                return order
        return None

    def active_order_count(self):
        """Return the number of assigned orders not yet completed."""
        return sum(1 for order in self.orders if order.status != ORDER_COMPLETED)

    def all_orders(self):
        """Return current orders followed by completed delivery history."""
        return list(self.orders) + list(self.history)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def accept_order(self, order):
        """Accept an order by appending it to ``orders``.

        An idle rider switches to the picking-up state first, then the
        acceptance is logged with the updated state. Busy riders queue the
        order and serve it after the current delivery.

        Args:
            order: The Order to accept.
        """
        if any(existing is order for existing in self.all_orders()):
            return
        self.orders.append(order)
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)
        logger.info("Rider #%d accepted order #%d", self.rider_id, order.id)

    def move(self, occupied=()):
        """Advance the rider by one tick.

        State transitions:
            picking up -> delivering when the restaurant is reached.
            delivering -> picking up (next order) or idle when the customer is reached.

        Args:
            occupied: Positions currently held by other busy riders. If the
                next step is blocked, the rider yields for up to
                ``MAX_WAIT_TICKS`` ticks, then proceeds to avoid deadlock.
        """
        if self.state == STATE_IDLE:
            self.special_case = False
            return

        order = self.active_order()
        if order is None:
            logger.warning(
                "Rider #%d was busy without an active order; resetting to idle",
                self.rider_id,
            )
            self.state = STATE_IDLE
            self.special_case = False
            return

        target = order.restaurant if self.state == STATE_PICKING_UP else order.customer
        nx, ny, special = PathPlanner.next_position(self.x, self.y, target, self.speed)

        if (nx, ny) != (self.x, self.y) and (nx, ny) in occupied:
            if self._wait_ticks < config.MAX_WAIT_TICKS:
                self._wait_ticks += 1
                self.special_case = False
                logger.debug("Rider #%d yielding at %s", self.rider_id, self.position)
                return
            logger.debug("Rider #%d forcing progress to avoid deadlock", self.rider_id)

        self._wait_ticks = 0
        self.x, self.y = nx, ny
        self.special_case = special

        if (self.x, self.y) == tuple(target):
            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
            else:
                self._complete_order(order)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _complete_order(self, order):
        """Finish delivery of ``order``: move it to history and update state."""
        order.mark_completed(current_tick())
        self.orders = [o for o in self.orders if o is not order]
        self.history.append(order)
        self.state = STATE_PICKING_UP if self.active_order() is not None else STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log (bounded in size)."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": current_tick(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        if len(self.log) > config.MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - config.MAX_LOG_ENTRIES]

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "history_ids": [order.id for order in self.history],
            "special_case": self.special_case,
            "log": list(self.log),
        }
