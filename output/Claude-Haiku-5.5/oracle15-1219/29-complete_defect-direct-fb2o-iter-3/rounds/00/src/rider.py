"""Rider model: state machine, movement and event logging."""

import logging

import globalvar
from config import SETTINGS
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position in coordinate units.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is waiting on a congested cell.
        log: List of event dictionaries with keys "event" and "order_id".
        path: Remaining waypoints toward the current target.
        total_distance: Total distance travelled by the rider.
    """

    def __init__(self, rider_id):
        """Create a rider idle at a spawn point derived from its ID.

        Args:
            rider_id: Unique positive integer identifier.
        """
        self.rider_id = rider_id
        self.x, self.y = self._spawn_point(rider_id)
        self.speed = SETTINGS["rider_speed"]
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self.wait_ticks = 0
        self.total_distance = 0
        self._record("spawn", None)

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _spawn_point(rider_id):
        """Compute a spread-out spawn position on the grid.

        Args:
            rider_id: Rider identifier.

        Returns:
            tuple[int, int]: Cell center used as the initial position.
        """
        dim = SETTINGS["grid_dim"]
        cell = SETTINGS["cell_size"]
        index = (rider_id - 1) % (dim * dim)
        col = index % dim
        row = index // dim
        return col * cell + cell // 2, row * cell + cell // 2

    @property
    def position(self):
        """tuple[int, int]: Current (x, y) position."""
        return (self.x, self.y)

    def current_order(self):
        """Return the active order, if any.

        Returns:
            Order or None
        """
        return self.orders[0] if self.orders else None

    def target(self):
        """Return the current destination for the rider's state.

        Returns:
            tuple or None: Restaurant position when picking up, customer
            position when delivering, otherwise None.
        """
        order = self.current_order()
        if order is None:
            return None
        if self.state == STATE_PICKING_UP:
            return order.restaurant_pos
        if self.state == STATE_DELIVERING:
            return order.customer_pos
        return None

    def distance_to(self, point):
        """Return the Manhattan distance from the rider to a point.

        Args:
            point: (x, y) target.

        Returns:
            int: Manhattan distance.
        """
        return abs(self.x - point[0]) + abs(self.y - point[1])

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name ("spawn", "accepted_order", ...).
            order_id: Related order ID or None.

        Returns:
            dict: The created log entry.
        """
        entry = {
            "time": globalvar.get_value("time", 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)
        return entry

    def _replan(self):
        """Recompute the waypoint path toward the current target.

        Returns:
            None
        """
        target = self.target()
        self.path = PathPlanner.plan(self.position, target) if target else []

    def _is_blocked(self, nx, ny):
        """Check whether another rider occupies the next position.

        Args:
            nx: Candidate x coordinate.
            ny: Candidate y coordinate.

        Returns:
            bool: True if the cell is occupied by another rider.
        """
        riders = globalvar.get_value("riders", []) or []
        return PathPlanner.is_blocked((nx, ny), riders, exclude=self)

    def _next_position(self, wx, wy, budget):
        """Compute the position reached after moving up to ``budget`` units.

        Movement is along a single axis toward the waypoint.

        Args:
            wx: Waypoint x coordinate.
            wy: Waypoint y coordinate.
            budget: Maximum distance to travel this step.

        Returns:
            tuple[int, int]: New (x, y) position.
        """
        dx = wx - self.x
        dy = wy - self.y
        if dx != 0:
            step = min(budget, abs(dx))
            return (self.x + step if dx > 0 else self.x - step), self.y
        step = min(budget, abs(dy))
        return self.x, (self.y + step if dy > 0 else self.y - step)

    # ------------------------------------------------------------ movement
    def move(self):
        """Advance the rider by one tick.

        Handles acceptance of new orders (idle -> picking up), arrival at the
        restaurant (picking up -> delivering) and delivery to the customer
        (delivering -> idle or next order).

        Returns:
            None
        """
        self._log_new_orders()

        if self.state == STATE_IDLE:
            if not self.orders:
                self.special_case = False
                return
            self.state = STATE_PICKING_UP
            self.orders[0].status = "picking_up"
            self._replan()

        if not self.orders:
            self.repair()
            return

        self._advance()
        self._check_arrival()

    def _log_new_orders(self):
        """Log an accepted_order event for every order not yet logged.

        Returns:
            None
        """
        for order in self.orders:
            if not order.accepted_logged:
                order.accepted_logged = True
                self._record("accepted_order", order.id)

    def _advance(self):
        """Spend this tick's movement budget along the planned path.

        Returns:
            None
        """
        budget = self.speed
        order = self.orders[0]
        while budget > 0 and self.path:
            wx, wy = self.path[0]
            if self.position == (wx, wy):
                self.path.pop(0)
                continue

            nx, ny = self._next_position(wx, wy, budget)
            if self._is_blocked(nx, ny):
                # Conflict avoidance: wait for a few ticks, then force through
                # to avoid deadlock between riders.
                self.special_case = True
                self.wait_ticks += 1
                if self.wait_ticks <= SETTINGS["conflict_max_wait"]:
                    logger.debug("Rider %d waiting for congestion", self.rider_id)
                    return
                logger.warning("Rider %d forcing through congested cell", self.rider_id)

            self.wait_ticks = 0
            self.special_case = False
            moved = abs(nx - self.x) + abs(ny - self.y)
            self.x, self.y = nx, ny
            budget -= moved
            self.total_distance += moved
            order.distance += moved
            if self.position == (wx, wy):
                self.path.pop(0)

    def _check_arrival(self):
        """Process arrival at the current target and advance the state.

        Returns:
            None
        """
        target = self.target()
        if target is None or self.path or self.position != target:
            return
        order = self.orders[0]

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            self._replan()
            self._check_arrival()

        elif self.state == STATE_DELIVERING:
            order.complete(globalvar.get_value("time", 0))
            self.orders.pop(0)
            self._record("delivered_to_customer", order.id)
            self.wait_ticks = 0
            self.special_case = False
            if self.orders:
                self.state = STATE_PICKING_UP
                self.orders[0].status = "picking_up"
                self._replan()
                self._check_arrival()
            else:
                self.state = STATE_IDLE
                self.path = []

    # --------------------------------------------------------- recovery
    def repair(self):
        """Restore internal consistency after an inconsistent state.

        Returns:
            list[str]: Descriptions of repairs applied (empty if none).
        """
        issues = []
        before = len(self.orders)
        self.orders = [o for o in self.orders if o.status != "completed"]
        if len(self.orders) != before:
            issues.append("removed completed orders from queue")

        if self.orders and self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self.orders[0].status = "picking_up"
            self._replan()
            issues.append("idle rider with orders set to picking up")
        elif not self.orders and self.state != STATE_IDLE:
            self.state = STATE_IDLE
            self.path = []
            issues.append("rider without orders reset to idle")
        elif self.orders and not self.path and self.target() not in (None, self.position):
            self._replan()
            issues.append("missing route rebuilt")
        return issues
