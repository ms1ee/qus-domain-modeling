"""Rider model: state machine, movement along streets and event logging."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 100
SPAWN_POSITION = (400, 400)


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current X coordinate (0-800).
        y: Current Y coordinate (0-800).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while moving straight toward a target that is
            directly above, below, left or right of the rider.
        route: Remaining waypoints of the current route.
        log: Chronological list of status-change dict entries. Each entry
            has keys ``event``, ``order_id``, ``time``, ``rider_id``, ``x``,
            ``y`` and ``state``.
        distance_travelled: Total units moved since spawning.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider in the idle state at the spawn position.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = int(globalvar.get_config("rider_speed", DEFAULT_SPEED))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self.distance_travelled = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("time", 0))

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name such as ``"accepted_order"``.
            order_id: Related order ID or None.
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
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, target) -> list:
        """Plan a route from the current position to ``target``.

        Args:
            target: Destination intersection ``(x, y)``.

        Returns:
            The planned waypoint list.
        """
        waypoints = self._planner.plan(self.position, target)
        self.special_case = PathPlanner.is_straight(self.position, waypoints)
        return waypoints

    def _start_pickup(self) -> None:
        """Begin the pickup stage for the first order in the queue."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self.route = self._plan_to(order.pickup_node)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Handle arrival at the restaurant and start the delivery stage."""
        order = self.orders[0]
        order.mark_picked_up(self._now())
        self.state = DELIVERING
        order.status = "delivering"
        self.route = self._plan_to(order.dropoff_node)
        self._record("arrived_at_merchant", order.id)

    def _deliver(self) -> None:
        """Complete the active order and move on to the next one if any."""
        order = self.orders.pop(0)
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        self.route = []
        if self.orders:
            self._start_pickup()
        else:
            self.state = IDLE
            self.special_case = False

    def _advance(self) -> None:
        """Move up to ``speed`` units along the current route."""
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle-to-pickup transitions when orders are present, movement
        along the planned route, arrival at the restaurant (pickup to
        delivering) and delivery to the customer (delivering to idle or the
        next pickup).
        """
        if not self.orders:
            if self.state != IDLE:
                logger.warning("Rider %s had no orders but state %s; resetting",
                               self.rider_id, self.state)
                self.state = IDLE
                self.route = []
                self.special_case = False
            return

        if self.state == IDLE:
            self._start_pickup()

        if self.route:
            self._advance()
        if self.route:
            return

        if self.state == PICKING_UP:
            self._arrive_at_merchant()
        elif self.state == DELIVERING:
            self._deliver()

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the rider.

        Returns:
            Dictionary with the rider's attributes and order IDs.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES.get(self.state, "unknown"),
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
