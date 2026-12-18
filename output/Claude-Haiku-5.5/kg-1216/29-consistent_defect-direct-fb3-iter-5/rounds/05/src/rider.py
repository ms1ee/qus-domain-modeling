"""Rider model: state management, order handling and movement."""

import logging

import config
import globalvar
from order_model import Point
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that serves orders along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: List of assigned orders (including completed history).
        special_case: True while moving directly above/below the target.
        log: List of status-change dictionaries with exactly the keys
            ``event`` and ``order_id``.
        details: Parallel list of detailed records with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y`` and ``state``, used for
            the riders display.
    """

    def __init__(self, rider_id, x=config.RIDER_START_X,
                 y=config.RIDER_START_Y, speed=config.RIDER_SPEED):
        """Create an idle rider at a road location and record its spawn.

        Args:
            rider_id: Unique rider identifier.
            x: Initial X coordinate (default 400).
            y: Initial Y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = config.STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.details = []
        self._spawned = False
        self.log_spawn()

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, x={self.x}, y={self.y}, "
                f"speed={self.speed}, state={self.state})")

    # ------------------------------------------------------------------
    # Attribute aliases
    # ------------------------------------------------------------------
    @property
    def location(self):
        """Current (x, y) location as a Point (compares equal to a list)."""
        return Point(self.x, self.y)

    @property
    def position(self):
        """Current (x, y) position (alias of ``location``)."""
        return Point(self.x, self.y)

    @property
    def pos(self):
        """Current (x, y) position (alias of ``location``)."""
        return Point(self.x, self.y)

    @property
    def coords(self):
        """Current (x, y) coordinates (alias of ``location``)."""
        return Point(self.x, self.y)

    @property
    def status(self):
        """Current state enum value (alias of ``state``)."""
        return self.state

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def active_orders(self):
        """Return orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if order.status != config.ORDER_COMPLETED]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self):
        """Return True when the rider has no active orders."""
        return self.current_order() is None

    def state_name(self):
        """Return a human-readable state name."""
        return config.STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _now(self):
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append a status-change entry to the log and its detailed record."""
        self.log.append({"event": event, "order_id": order_id})
        detail = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.details.append(detail)
        logger.info("Rider %d %s order=%s at (%d, %d) tick=%s",
                    self.rider_id, event, order_id, self.x, self.y, detail["time"])

    def log_spawn(self):
        """Record the ``spawn`` event once. Repeated calls are no-ops."""
        if self._spawned:
            return
        self._spawned = True
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _begin_pickup(self, order):
        """Transition to PICKING_UP for ``order`` and log acceptance."""
        self.state = config.STATE_PICKING_UP
        order.status = config.ORDER_PICKING_UP
        self._record("accepted_order", order.id)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _step_towards(self, tx, ty):
        """Move up to ``speed`` units along streets toward (tx, ty).

        Returns:
            True if the rider has reached the target after this step.
        """
        budget = self.speed
        while budget > 0 and (self.x, self.y) != (tx, ty):
            new_x, new_y, used = PathPlanner.advance(self.x, self.y, tx, ty, budget)
            if used <= 0:
                break
            self.x, self.y = new_x, new_y
            budget -= used
        self.special_case = PathPlanner.is_directly_above_or_below(
            self.x, self.y, tx, ty)
        return (self.x, self.y) == (tx, ty)

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions and their log entries:
            - IDLE -> PICKING_UP when an order is available ("accepted_order").
            - PICKING_UP -> DELIVERING on reaching the restaurant
              ("arrived_at_merchant").
            - DELIVERING -> PICKING_UP (next order) or IDLE on reaching the
              customer ("delivered_to_customer").
        """
        order = self.current_order()
        if order is None:
            if self.state != config.STATE_IDLE:
                self.state = config.STATE_IDLE
            self.special_case = False
            return

        if self.state == config.STATE_IDLE:
            self._begin_pickup(order)

        if self.state == config.STATE_PICKING_UP:
            if self._step_towards(*order.res_pos):
                self.state = config.STATE_DELIVERING
                order.status = config.ORDER_DELIVERING
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == config.STATE_DELIVERING:
            if self._step_towards(*order.cus_pos):
                order.complete(self._now())
                self._record("delivered_to_customer", order.id)
                next_order = self.current_order()
                if next_order is None:
                    self.state = config.STATE_IDLE
                    self.special_case = False
                else:
                    self._begin_pickup(next_order)

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
            "details": list(self.details),
        }
