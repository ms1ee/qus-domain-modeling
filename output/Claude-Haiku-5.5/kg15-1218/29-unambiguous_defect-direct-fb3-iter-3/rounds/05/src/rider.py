"""Rider model: state machine, movement and event log."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that serves orders along the street network.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates on the street network.
        speed: Distance covered per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while the rider stands at a restaurant/customer.
        path: Remaining waypoints of the current route.
        log: List of dict entries with keys ``event``, ``order_id``, ``tick``,
            ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id):
        """Create a rider on a road with a speed and idle status.

        Args:
            rider_id: Unique identifier supplied by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = PathPlanner.spawn_point(self.rider_id - 1)
        self.speed = config.SPEED_CHOICES[(self.rider_id - 1) % len(config.SPEED_CHOICES)]
        self.state = config.STATE_IDLE
        self.orders = []
        self.special_case = PathPlanner.is_location(self.position)
        self.path = []
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return config.STATE_NAMES.get(self.state, "unknown")

    def _current_tick(self):
        return globalvar.get_value("current_tick", 0)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _become_idle(self):
        self.state = config.STATE_IDLE
        self.path = []

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _begin_pickup(self):
        """Idle -> picking up: plan the route to the current order's restaurant."""
        order = self.orders[0]
        self.state = config.STATE_PICKING_UP
        order.status = "picking_up"
        self.path = PathPlanner.plan(self.position, order.restaurant)
        self._record("accepted_order", order.id)

    def _handle_arrival(self):
        """Handle reaching the end of the current route."""
        order = self.orders[0]
        if self.state == config.STATE_PICKING_UP:
            self.state = config.STATE_DELIVERING
            order.status = "delivering"
            self.path = PathPlanner.plan(self.position, order.customer)
            self._record("arrived_at_merchant", order.id)
        elif self.state == config.STATE_DELIVERING:
            order.complete(self._current_tick())
            self.orders.pop(0)
            self.path = []
            self.state = config.STATE_IDLE
            self._record("delivered_to_customer", order.id)
        else:
            self._become_idle()

    def _travel(self):
        """Advance along the current route by one tick of movement."""
        if not self.path:
            return
        self.x, self.y, self.path = PathPlanner.advance(self.position, self.path, self.speed)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        State transitions and their log entries happen here:
            * idle with an assigned order -> picking up (``accepted_order``)
            * picking up, at restaurant -> delivering (``arrived_at_merchant``)
            * delivering, at customer -> idle (``delivered_to_customer``)
        """
        self.special_case = PathPlanner.is_location(self.position)
        if not self.orders:
            self._become_idle()
            return
        if self.state == config.STATE_IDLE:
            self._begin_pickup()
        self._travel()
        if not self.path and self.orders:
            self._handle_arrival()
        self.special_case = PathPlanner.is_location(self.position)

    def recover(self):
        """Repair the rider's route and state after an error.

        The state is made consistent with the order list and the route is
        re-planned from the current position.
        """
        self.path = []
        if not self.orders:
            self._become_idle()
            return
        order = self.orders[0]
        if self.state == config.STATE_IDLE:
            self.state = config.STATE_PICKING_UP
        if self.state == config.STATE_PICKING_UP:
            order.status = "picking_up"
            self.path = PathPlanner.plan(self.position, order.restaurant)
        else:
            self.state = config.STATE_DELIVERING
            order.status = "delivering"
            self.path = PathPlanner.plan(self.position, order.customer)
        logger.warning("Rider %s recovered into state %s", self.rider_id, self.state_name)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self):
        return (f"Rider(rider_id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state}, orders={len(self.orders)})")
