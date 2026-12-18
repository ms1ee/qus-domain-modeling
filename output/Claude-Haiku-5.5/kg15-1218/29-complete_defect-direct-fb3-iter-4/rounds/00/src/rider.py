"""Rider model: state machine, route following and event logging.

State transitions happen inside :meth:`Rider.move`:

* Idle (0) -> Picking Up (1) when an order is present in ``orders``.
* Picking Up (1) -> Delivering (2) on arrival at the restaurant.
* Delivering (2) -> Idle (0) on arrival at the customer (order completed).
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

DEFAULT_SPEED = 25
SPAWN_POINT = (450, 450)
MAX_LOG_ENTRIES = 5000
MAX_WAIT_TICKS = 3


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: Flag set for special situations (direct approach,
            forced passage after a deadlock timeout).
        route: Remaining waypoints of the current leg.
        log: Event records, each a dict with keys ``"event"``,
            ``"order_id"``, ``"time"``, ``"x"``, ``"y"``, ``"state"`` and
            ``"rider_id"``.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED,
                 x=SPAWN_POINT[0], y=SPAWN_POINT[1]):
        """Create a rider in the idle state.

        Args:
            rider_id: Unique integer identifier.
            speed: Positive integer speed in units per tick.
            x: Initial x position.
            y: Initial y position.

        Raises:
            TypeError: If ``rider_id`` is not an integer.
            ValueError: If ``speed`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        if isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self._wait_ticks = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event record to the rider log.

        The log is capped at ``MAX_LOG_ENTRIES`` to keep memory bounded
        during long runs.

        Args:
            event: Event name (e.g. ``"accepted_order"``).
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
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _occupied_by_others(self):
        """Return the set of positions held by all other riders."""
        riders = globalvar.get_value("riders", []) or []
        return {rider.position for rider in riders if rider is not self}

    def move(self):
        """Advance the rider by one tick.

        State transitions are processed before and after the movement so
        that arrivals and new assignments take effect within the same tick.

        Returns:
            A list of :class:`order_model.Order` objects completed during
            this tick (usually empty).
        """
        completed = []
        self._sync_state(completed)
        if self.route:
            self._step()
        self._sync_state(completed)
        return completed

    def _sync_state(self, completed):
        """Apply all pending state transitions for the current position.

        Args:
            completed: List that receives orders delivered during this call.
        """
        while True:
            if not self.orders:
                if self.state != STATE_IDLE or self.route:
                    self.state = STATE_IDLE
                    self.route = []
                    self.special_case = False
                return

            if self.state == STATE_IDLE:
                self._prioritize_nearest_pickup()
                self._accept_order(self.orders[0])
                continue

            if self.route:
                return

            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(order)
            elif self.state == STATE_DELIVERING:
                self._deliver(order, completed)
            else:
                logger.error("rider %s in invalid state %s; resetting",
                             self.rider_id, self.state)
                self.state = STATE_IDLE
                self.route = []

    def _prioritize_nearest_pickup(self):
        """Multi-destination optimisation: pick up the nearest restaurant.

        Only called while idle, when none of the queued orders has been
        picked up yet.
        """
        if len(self.orders) > 1:
            index = PathPlanner.nearest_index(
                self.position, [order.res_pos for order in self.orders])
            if index:
                self.orders.insert(0, self.orders.pop(index))

    def _accept_order(self, order):
        """Transition Idle -> Picking Up and plan the route to the restaurant.

        Args:
            order: The order to accept (``orders[0]``).
        """
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self.route = PathPlanner.plan(self.position, order.res_pos,
                                      self._occupied_by_others())
        self.special_case = PathPlanner.is_direct(self.position, order.res_pos)
        self._wait_ticks = 0
        order.route_points.append(self.position)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Transition Picking Up -> Delivering and plan the route to customer.

        Args:
            order: The active order.
        """
        self.state = STATE_DELIVERING
        order.mark_picked_up()
        self.route = PathPlanner.plan(self.position, order.cus_pos,
                                      self._occupied_by_others())
        self.special_case = PathPlanner.is_direct(self.position, order.cus_pos)
        self._wait_ticks = 0
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order, completed):
        """Complete the active order and return the rider to idle.

        Args:
            order: The active order (``orders[0]``).
            completed: List that receives the completed order.
        """
        order.complete()
        self.orders.pop(0)
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False
        self._record("delivered_to_customer", order.id)
        completed.append(order)

    def _step(self):
        """Move along the current route using up to ``speed`` units.

        Movement is axis-aligned. If the next waypoint is held by another
        rider the rider waits for up to ``MAX_WAIT_TICKS`` ticks; after that
        the deadlock breaker lets it pass and sets ``special_case``.
        """
        occupied = self._occupied_by_others()
        budget = self.speed
        moved = False
        while budget > 0 and self.route:
            target = self.route[0]
            if target == self.position:
                self.route.pop(0)
                continue
            if target in occupied:
                if self._wait_ticks < MAX_WAIT_TICKS:
                    self._wait_ticks += 1
                    break
                # Deadlock avoidance: proceed after waiting too long.
                self.special_case = True
            self._wait_ticks = 0

            dx = target[0] - self.x
            dy = target[1] - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            moved = True
            if self.position == target:
                self.route.pop(0)

        if moved and self.orders:
            self.orders[0].route_points.append(self.position)
