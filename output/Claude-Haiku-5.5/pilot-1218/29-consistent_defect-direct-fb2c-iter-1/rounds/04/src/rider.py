"""Rider model: state machine, movement and delivery history.

States:
    0 -- idle (available for new orders)
    1 -- picking up (en route to the restaurant)
    2 -- delivering (en route to the customer)

Orders are assigned by appending them to ``rider.orders``. State transitions
and log entries happen inside :meth:`Rider.move`, one call per tick.

Initial attributes follow PRD Section 2.1: location (435, 385), speed
10 units/tick, state 0 (idle). Movement follows PRD Section 2.2, which fixes
the travel speed at 20 units/tick. The ``speed`` attribute keeps the initial
value; movement per tick uses ``MOVE_SPEED``.
"""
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

SPAWN_X = 435
SPAWN_Y = 385
DEFAULT_SPEED = 10
MOVE_SPEED = 20


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Initial speed attribute in units per tick.
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned, including completed history.
        special_case: True while the rider is directly above/below its target.
        distance_travelled: Total units moved so far.
        log: List of event dictionaries with keys "event" and "order_id".
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn point (435, 385) in the idle state.

        Args:
            rider_id: Unique integer identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = int(globalvar.get_value("rider_speed", DEFAULT_SPEED))
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as a tuple (x, y)."""
        return (self.x, self.y)

    @property
    def location(self):
        """Return the current location as a tuple (x, y); alias of position."""
        return (self.x, self.y)

    def active_orders(self):
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def current_order(self):
        """Return the order the rider is currently working on, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def _record(self, event, order_id):
        """Append a log entry describing a key moment.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("time", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d event=%s order=%s pos=(%d,%d) state=%d",
                    self.rider_id, event, order_id, self.x, self.y, self.state)

    @staticmethod
    def _target_of(state, order):
        """Return the grid point the rider must reach in the given state."""
        if state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def move(self):
        """Advance the rider by one tick.

        Handles the full cycle: accepting a new order (idle -> picking up),
        arriving at the restaurant (picking up -> delivering), and delivering
        to the customer (delivering -> picking up for the next order, or idle).
        Each tick the rider travels up to MOVE_SPEED units.
        """
        now = globalvar.get_value("time", 0)
        order = self.current_order()

        if order is None:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had no active order; resetting to idle",
                               self.rider_id)
                self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)

        budget = MOVE_SPEED
        while order is not None:
            target = self._target_of(self.state, order)
            if (self.x, self.y) != target:
                if budget <= 0:
                    break
                nx, ny, used = PathPlanner.step(self.x, self.y,
                                                target[0], target[1], budget)
                self.x, self.y = nx, ny
                budget -= used
                self.distance_travelled += used
                if used == 0 or (self.x, self.y) != target:
                    break

            # Arrived at the target for the current state.
            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                order.mark_picked_up()
                self._record("arrived_at_merchant", order.id)
                continue

            order.mark_completed(now)
            self._record("delivered_to_customer", order.id)
            order = self.current_order()
            if order is None:
                self.state = STATE_IDLE
                break
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)

        if order is not None:
            target = self._target_of(self.state, order)
            self.special_case = PathPlanner.is_directly_aligned(
                (self.x, self.y), target)
        else:
            self.special_case = False

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            Dictionary with rider attributes and order IDs.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
