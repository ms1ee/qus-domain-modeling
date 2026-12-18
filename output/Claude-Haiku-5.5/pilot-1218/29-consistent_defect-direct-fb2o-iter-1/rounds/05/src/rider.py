"""Rider entity: state machine, street-based movement, and event logging.

State machine (§3.2 numbering: 0=idle, 1=picking up, 2=delivering):
    IDLE (0) --new order--> PICKING_UP (1) --arrive at restaurant--> DELIVERING (2)
    DELIVERING (2) --delivered, more orders queued--> PICKING_UP (1)
    DELIVERING (2) --delivered, no orders left--> IDLE (0)

Each rider keeps its own clock that advances by one unit per ``move()`` call,
so the rider can be driven directly as well as by ``SystemManager.tick()``.

Events written to ``Rider.log``:
    spawn, accepted_order, arrived_at_merchant, delivered_to_customer
"""

import logging

import globalvar
from constants import STATE_DELIVERING, STATE_IDLE, STATE_NAMES, STATE_PICKING_UP
from order_model import ACTIVE_STATUSES, ORDER_PICKED_UP
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _config(key):
    """Return a system parameter from the global configuration."""
    return globalvar.get_value("config")[key]


def _global_tick():
    """Return the current global simulation tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, 0-800). Also exposed as ``location``.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering. Also exposed as ``status``.
        orders: All orders ever assigned (completed ones kept as history).
        special_case: True while moving in a straight line to a target
            directly above/below/left/right of the rider.
        clock: The rider's local time, advanced once per ``move()``.
        log: List of event dicts with keys event, order_id, tick, x, y, state,
            rider_id.
    """

    def __init__(self, rider_id):
        """Create a rider at the initial position on the road network.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x = _config("initial_rider_x")
        self.y = _config("initial_rider_y")
        self.speed = _config("rider_speed")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self.clock = _global_tick()
        self._seen_order_ids = set()
        self._wait_ticks = 0
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def status(self):
        """Alias of ``state``."""
        return self.state

    @status.setter
    def status(self, value):
        self.state = value

    @property
    def state_name(self):
        """Human-readable state label."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, pos):
        """Return the Manhattan distance from the rider to ``pos``.

        Args:
            pos: (x, y) tuple.
        """
        return abs(self.x - pos[0]) + abs(self.y - pos[1])

    def active_orders(self):
        """Return orders that still require pickup or delivery, in FIFO order."""
        return [order for order in self.orders if order.status in ACTIVE_STATUSES]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def sync_assignments(self):
        """Detect newly assigned orders and update the state accordingly.

        An order is considered newly assigned when it is present in
        ``self.orders`` and has not been logged yet. An idle rider receiving
        an order moves to PICKING_UP and logs ``accepted_order``.
        """
        for order in self.active_orders():
            if order.id in self._seen_order_ids:
                continue
            self._seen_order_ids.add(order.id)
            if self.state == STATE_IDLE:
                self.state = STATE_PICKING_UP
            self._record(EVENT_ACCEPTED, order.id)

    def move(self):
        """Advance the rider by one tick.

        Advances the rider's clock, handles assignment detection, moves toward
        the current target (restaurant while picking up, customer while
        delivering), records arrival events, and yields briefly to avoid
        collisions with other moving riders.
        """
        self.clock += 1
        self.sync_assignments()
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            self._wait_ticks = 0
            return

        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if self.position == target:
            self._arrive(order)
            return

        next_pos = PathPlanner.next_step(self.position, target, self.speed)
        if next_pos in self._blocked_positions() and \
                self._wait_ticks < _config("max_wait_ticks"):
            # Yield to the other rider for a short time to avoid collisions.
            self._wait_ticks += 1
            logger.debug("Rider %s yields at %s", self.rider_id, self.position)
            return

        self._wait_ticks = 0
        self.special_case = PathPlanner.is_straight_line(self.position, target)
        self.distance_travelled += (abs(next_pos[0] - self.x) +
                                    abs(next_pos[1] - self.y))
        self.x, self.y = next_pos
        if self.position == target:
            self._arrive(order)

    def _arrive(self, order):
        """Handle arrival at the current target.

        Args:
            order: The order being served.
        """
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up(self.clock)
            self.state = STATE_DELIVERING
            self._wait_ticks = 0
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        else:
            order.mark_completed(self.clock)
            self._record(EVENT_DELIVERED, order.id)
            self.state = STATE_PICKING_UP if self.active_orders() else STATE_IDLE
            self.special_case = False
            self._wait_ticks = 0

    def _blocked_positions(self):
        """Return positions occupied by other riders that are currently moving."""
        riders = globalvar.get_value("riders", []) or []
        return {rider.position for rider in riders
                if rider is not self and rider.state != STATE_IDLE}

    def _record(self, event, order_id):
        """Append an event entry to the rider's log.

        Args:
            event: Event name (see module constants).
            order_id: Related order id or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self.clock,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %s %s order=%s tick=%s", self.rider_id, event,
                    order_id, entry["tick"])

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }
