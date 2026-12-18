"""Rider model: state machine, grid movement and event logging.

Rider states:
    0 idle            - no active order.
    1 picking up      - driving to the restaurant.
    2 delivering      - driving to the customer.

Transitions happen inside :meth:`Rider.move`, which is called once per tick.
"""

import logging

import globalvar
from path_planner import PathPlanner, cell_of

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 10
# Spawn at the centre of the first grid cell (grid centre rule: idx * 100 + 50).
SPAWN_POSITION = (50, 50)


class Rider:
    """A delivery rider that moves across the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Status enum (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; the first one is the active order.
        special_case: True while heading straight above/below or left/right
            of the current target.
        path: Remaining waypoints to visit.
        stops: Pending stops ``(kind, point)`` for the active order.
        log: Status-change history; each entry is a dict with keys
            ``event``, ``order_id``, ``time``, ``rider_id``, ``x``, ``y``
            and ``state``.
    """

    _planner = PathPlanner()

    def __init__(self, rider_id, speed=DEFAULT_SPEED):
        """Create an idle rider at the default spawn position.

        Args:
            rider_id: Unique rider identifier.
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x, self.y = SPAWN_POSITION
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.stops = []
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles the idle→picking-up transition when an order is assigned,
        moves along the planned path, and handles arrival at the restaurant
        (picking up → delivering) and at the customer (delivering → idle).
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._begin_order(self.orders[0])

        if not self.orders:
            self.stops = []
            self.path = []
            self.state = STATE_IDLE
            return

        order = self.orders[0]
        before = self.position
        if self.path:
            self._advance()
        self._check_stops()
        if self.position != before:
            order.route.append(self.position)

    def _current_tick(self):
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def _record(self, event, order_id):
        """Append an entry to the status-change log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider #%s %s order=%s at (%s,%s)",
                    self.rider_id, event, order_id, self.x, self.y)

    def _begin_order(self, order):
        """Start serving an order: idle → picking up.

        Args:
            order: The order to serve (first in ``self.orders``).
        """
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        order.rider_id = self.rider_id
        self.stops = [("pickup", order.res_pos), ("deliver", order.cus_pos)]
        self.special_case = any(
            point[0] == self.x or point[1] == self.y for _, point in self.stops
        )
        self.path = self._planner.plan_route(
            self.position,
            [point for _, point in self.stops],
            self._occupied_cells(),
        )
        order.route.append(self.position)
        self._record("accepted_order", order.id)

    def _occupied_cells(self):
        """Return grid cells occupied by other riders."""
        riders = globalvar.get_value("riders", [])
        return {cell_of(r.x, r.y) for r in riders if r is not self}

    def _advance(self):
        """Move up to ``speed`` units along the planned path."""
        budget = self.speed
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            d_x = target_x - self.x
            d_y = target_y - self.y
            if d_x == 0 and d_y == 0:
                self.path.pop(0)
                continue
            if d_x != 0:
                step = min(budget, abs(d_x))
                self.x += step if d_x > 0 else -step
            else:
                step = min(budget, abs(d_y))
                self.y += step if d_y > 0 else -step
            budget -= step
            if self.position == (target_x, target_y):
                self.path.pop(0)

    def _check_stops(self):
        """Process any stop the rider has reached at its current position."""
        while self.stops and self.position == self.stops[0][1]:
            kind, _ = self.stops.pop(0)
            if not self.orders:
                break
            order = self.orders[0]
            if kind == "pickup":
                self.state = STATE_DELIVERING
                order.mark_picked_up(self._current_tick())
                self._record("arrived_at_merchant", order.id)
            else:
                order.mark_completed(self._current_tick())
                self._record("delivered_to_customer", order.id)
                self.orders.pop(0)
                self.state = STATE_IDLE
                self.path = []
                self.stops = []
                self.special_case = False
                break
