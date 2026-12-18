"""Rider model: state machine, movement along streets and event logging."""

import logging

import config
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

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

# Initial attribute values: a new rider starts at the origin with no speed
# assigned yet. The speed is set to the configured default when the rider
# first accepts an order.
DEFAULT_SPAWN_X = 0
DEFAULT_SPAWN_Y = 0
DEFAULT_INITIAL_SPEED = 0


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Movement speed in units per tick (0 until first use).
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Assigned Order objects (the first is active).
        special_case (bool): True while the rider is waiting or detouring.
        log (list[dict]): Status change records with keys ``event``,
            ``order_id``, ``tick``, ``x``, ``y`` and ``rider_id``.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider idle at the origin.

        Args:
            rider_id (int): Unique identifier.
            x (int | None): Initial X; defaults to DEFAULT_SPAWN_X.
            y (int | None): Initial Y; defaults to DEFAULT_SPAWN_Y.
            speed (int | None): Units per tick; defaults to DEFAULT_INITIAL_SPEED.
        """
        self.rider_id = rider_id
        self.x = DEFAULT_SPAWN_X if x is None else x
        self.y = DEFAULT_SPAWN_Y if y is None else y
        self.speed = DEFAULT_INITIAL_SPEED if speed is None else speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self.wait_ticks = 0
        self._forced_point = None
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """tuple[int, int]: Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """str: Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the order currently being served, or None.

        Returns:
            Order | None: The first assigned order.
        """
        return self.orders[0] if self.orders else None

    def is_idle(self):
        """Return True when the rider has no work at all."""
        return self.state == STATE_IDLE and not self.orders

    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            Idle -> Picking Up when an order is assigned,
            Picking Up -> Delivering on arrival at the restaurant,
            Delivering -> Idle on delivery to the customer.
        """
        order = self.current_order()
        if self.state == STATE_IDLE:
            if order is None:
                self.special_case = False
                return
            self._accept(order)

        if order is None:
            logger.warning("Rider %s had a state but no orders; resetting.", self.rider_id)
            self._reset()
            return

        remaining = self.speed
        while remaining > 0:
            if not self.path:
                if self.state == STATE_PICKING_UP:
                    self._arrive_at_merchant(order)
                    continue
                self._deliver(order)
                return

            next_point = self.path[0]
            if next_point != self._forced_point and self._blocked_by_other(next_point):
                self.wait_ticks += 1
                if self.wait_ticks <= config.MAX_WAIT_TICKS:
                    self.special_case = True
                    logger.debug("Rider %s waiting at %s", self.rider_id, self.position)
                    return
                # Deadlock avoidance: force passage after waiting too long.
                logger.info("Rider %s forcing passage through %s", self.rider_id, next_point)
                self._forced_point = next_point
            self.wait_ticks = 0
            self.special_case = False

            remaining -= self._step(next_point, remaining)
            if (self.x, self.y) == next_point:
                self.path.pop(0)
                if self._forced_point == next_point:
                    self._forced_point = None

    def _record(self, event, order_id):
        """Append a status change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)

    def _accept(self, order):
        """Transition Idle -> Picking Up and plan the route to the restaurant.

        If no speed has been assigned yet, the configured default is used.
        """
        if self.speed <= 0:
            self.speed = config.DEFAULT_SPEED
        self.state = STATE_PICKING_UP
        order.set_status("picking_up")
        self._record(EVENT_ACCEPTED, order.id)
        self.path = self._plan_to(order.res_pos)
        self.wait_ticks = 0
        self._forced_point = None

    def _arrive_at_merchant(self, order):
        """Transition Picking Up -> Delivering and plan the route to the customer."""
        self._record(EVENT_ARRIVED_MERCHANT, order.id)
        self.state = STATE_DELIVERING
        order.set_status("delivering")
        self.path = self._plan_to(order.cus_pos)
        self._forced_point = None

    def _deliver(self, order):
        """Complete the order and transition Delivering -> Idle."""
        self._record(EVENT_DELIVERED, order.id)
        order.complete(globalvar.get_value("tick", 0))
        if order in self.orders:
            self.orders.remove(order)
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0
        self._forced_point = None
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)

    def _reset(self):
        """Return the rider to a clean idle state (error recovery)."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0
        self._forced_point = None

    def _plan_to(self, goal):
        """Plan a path to ``goal`` avoiding cells occupied by other riders."""
        occupied = [r.position for r in globalvar.get_list("riders") if r is not self]
        return PathPlanner.plan(self.position, goal, occupied)

    def _blocked_by_other(self, point):
        """Return True if another rider currently stands on ``point``."""
        return any(
            rider is not self and rider.position == point
            for rider in globalvar.get_list("riders")
        )

    def _step(self, target, amount):
        """Move up to ``amount`` units toward an axis-aligned target.

        Returns:
            int: Distance actually moved.
        """
        tx, ty = target
        dx = tx - self.x
        dy = ty - self.y
        if dx != 0:
            moved = min(abs(dx), amount)
            self.x += moved if dx > 0 else -moved
            return moved
        if dy != 0:
            moved = min(abs(dy), amount)
            self.y += moved if dy > 0 else -moved
            return moved
        return 0
