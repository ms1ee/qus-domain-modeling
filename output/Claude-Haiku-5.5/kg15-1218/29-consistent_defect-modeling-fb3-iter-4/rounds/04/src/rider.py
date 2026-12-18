"""Rider model: state machine, street movement and delivery log.

Rider states (enum 0-2):
    0 idle, 1 picking up (heading to the restaurant), 2 delivering
    (heading to the customer).

Every state change and key event is appended to ``Rider.log`` as a dict with
at least the keys ``"event"`` and ``"order_id"``.
"""

import logging
import math

import globalvar
from order_model import Pos, STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_PENDING
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current position (always on a street).
        speed (int): Movement budget per tick, in map units.
        state (int): One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders (list[Order]): Assigned orders, including completed history.
        special_case (bool): True for straight-line trips or conflict fallback.
        path (list[tuple]): Remaining intersections to visit.
        log (list[dict]): Status change history.
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn point (400, 400) in idle state.

        Args:
            rider_id (int): Unique identifier of the rider.
        """
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Basic helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self):
        """Return the current ``(x, y)`` position as a ``Pos``."""
        return Pos((self.x, self.y))

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return Pos((self.x, self.y))

    @property
    def pos(self):
        """Alias of :attr:`position`."""
        return Pos((self.x, self.y))

    @property
    def coords(self):
        """Alias of :attr:`position`."""
        return Pos((self.x, self.y))

    @property
    def coordinates(self):
        """Alias of :attr:`position`."""
        return Pos((self.x, self.y))

    @property
    def loc(self):
        """Alias of :attr:`position`."""
        return Pos((self.x, self.y))

    @property
    def current_pos(self):
        """Alias of :attr:`position`."""
        return Pos((self.x, self.y))

    @property
    def status(self):
        """Alias of :attr:`state`."""
        return self.state

    @property
    def state_name(self):
        """Return a human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return orders not yet completed, in queue order.

        An order appended to ``orders`` counts as active even if its status is
        still ``pending`` (assignment by appending to ``rider.orders``).
        """
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def has_active_order(self):
        """Return True if the rider currently has at least one active order."""
        return bool(self.active_orders())

    def assigned_count(self):
        """Return the number of active (not completed) orders."""
        return len(self.active_orders())

    def current_order(self):
        """Return the order being served now, or None if the rider is free."""
        active = self.active_orders()
        return active[0] if active else None

    def _tick(self):
        """Return the current simulated tick from the global store."""
        tick = globalvar.get_value("current_tick")
        return int(tick) if tick is not None else 0

    def _record(self, event, order_id):
        """Append an entry to the rider's status log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": self._tick(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            idle -> picking up  when a new order becomes the active order,
            picking up -> delivering  on reaching the restaurant,
            delivering -> idle  on delivering to the customer.
        """
        tick = self._tick()
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                self._become_idle()
            return

        if order.status == STATUS_PENDING:
            order.rider_id = self.rider_id
            order.status = STATUS_ASSIGNED

        if self.state == STATE_IDLE:
            self._accept(order)

        self._check_arrival(order, tick)
        budget = self.speed
        while budget > 0 and self.path:
            budget = self._advance(budget)
        self._check_arrival(order, tick)

    def recover(self):
        """Reset movement state after an unexpected error (error recovery)."""
        logger.warning("Recovering rider %s to idle state", self.rider_id)
        self._become_idle()

    def _accept(self, order):
        """Start serving ``order``: move from idle to picking up."""
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self._record("accepted_order", order.id)
        self._plan_to(order.restaurant_pos)

    def _check_arrival(self, order, tick):
        """Process arrival at the current target, if the rider has reached it."""
        if self.path:
            return
        if self.state == STATE_PICKING_UP and self.position == order.restaurant_pos:
            self.state = STATE_DELIVERING
            order.mark_picked_up(tick)
            self._record("arrived_at_merchant", order.id)
            self._plan_to(order.customer_pos)
        elif self.state == STATE_DELIVERING and self.position == order.customer_pos:
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            self.state = STATE_IDLE
            self.special_case = False

    def _become_idle(self):
        """Reset the rider to idle without any pending route."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False

    def _plan_to(self, goal):
        """Compute the route to ``goal`` avoiding parked riders when possible."""
        blocked = self._occupied_positions()
        route, fallback = _PLANNER.plan_route(
            (self.x, self.y), (goal[0], goal[1]), blocked
        )
        self.path = list(route)
        self.special_case = fallback or _PLANNER.is_straight_line(
            (self.x, self.y), (goal[0], goal[1])
        )

    def _occupied_positions(self):
        """Return positions of other idle (parked) riders."""
        riders = globalvar.get_value("riders") or []
        return {
            (r.x, r.y)
            for r in riders
            if r is not self and r.state == STATE_IDLE
        }

    def _advance(self, budget):
        """Move toward the next waypoint using at most ``budget`` units.

        Returns:
            int: Remaining movement budget for this tick.
        """
        tx, ty = self.path[0]
        dx = tx - self.x
        dy = ty - self.y
        dist = abs(dx) + abs(dy)
        if dist <= budget:
            self.x, self.y = tx, ty
            self.path.pop(0)
            return budget - dist

        remaining = budget
        if dx:
            step = min(remaining, abs(dx))
            self.x += step if dx > 0 else -step
            remaining -= step
        if dy and remaining > 0:
            step = min(remaining, abs(dy))
            self.y += step if dy > 0 else -step
            remaining -= step
        return 0

    # ------------------------------------------------------------------ #
    # Route information
    # ------------------------------------------------------------------ #
    def planned_route(self, upto_order=None):
        """Return the planned point sequence for the rider's active orders.

        The route starts at the current position and visits each active order's
        restaurant and then customer, in queue order, up to ``upto_order``.

        Args:
            upto_order (Order | None): Stop after this order (inclusive).

        Returns:
            list[tuple]: Ordered ``(x, y)`` points.
        """
        points = [(self.x, self.y)]
        cursor = (self.x, self.y)
        for order in self.active_orders():
            for goal in (order.restaurant_pos, order.customer_pos):
                leg, _ = _PLANNER.plan_route(cursor, goal)
                points.extend(leg)
                cursor = goal
            if upto_order is not None and order is upto_order:
                break
        return points

    def estimate_ticks(self, order):
        """Estimate ticks needed to finish ``order`` (approximate).

        Args:
            order (Order): An order assigned to this rider.

        Returns:
            int: Estimated number of ticks at the rider's speed.
        """
        points = self.planned_route(order)
        length = 0
        for a, b in zip(points, points[1:]):
            length += abs(a[0] - b[0]) + abs(a[1] - b[1])
        if length == 0 or self.speed <= 0:
            return 0
        return int(math.ceil(length / self.speed))

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }
