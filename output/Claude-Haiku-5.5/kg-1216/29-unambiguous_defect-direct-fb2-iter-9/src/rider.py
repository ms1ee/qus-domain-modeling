"""Rider model: state machine, street-based movement and delivery logging.

Rider states (``state``):
    0 IDLE        - available, no active order
    1 PICKING_UP  - driving to the restaurant of the active order
    2 DELIVERING  - driving to the customer of the active order

The first entry of ``orders`` is the active order. Additional entries are
queued and served in order.
"""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


def _current_tick():
    """Return the current simulation tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers), always on a street.
        speed: Movement speed in units per tick.
        state: IDLE, PICKING_UP or DELIVERING.
        orders: Assigned orders (list of Order objects).
        special_case: True while the rider is at a restaurant or customer.
        route: Remaining intersections on the current leg.
        distance_traveled: Total units travelled.
        completed_count: Number of delivered orders.
        log: Event records with keys "event", "order_id", "time", etc.
    """

    def __init__(self, rider_id):
        """Create a rider placed on a street with a speed and idle status.

        Args:
            rider_id: Non-negative unique integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not a non-negative integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 0:
            raise ValueError("rider_id must be a non-negative integer")
        self.rider_id = rider_id
        self.x, self.y = self._spawn_point(rider_id)
        self.speed = self._initial_speed(rider_id)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.distance_traveled = 0
        self.completed_count = 0
        self.log = []
        self._record("spawn", None)

    @staticmethod
    def _spawn_point(rider_id):
        """Pick a deterministic starting point on a street.

        The point lies mid-block on a vertical street strictly inside the
        map (x in 100..700, y in 150..750), so it is neither an
        intersection (restaurant/customer point) nor on the map edge.
        """
        cell = config.CELL_SIZE
        x_cell = (rider_id * 3) % (config.GRID_SIZE - 1) + 1
        y_cell = (rider_id * 5) % (config.GRID_SIZE - 1) + 1
        return x_cell * cell, y_cell * cell + cell // 2

    @staticmethod
    def _initial_speed(rider_id):
        """Return a reasonable speed (units per tick) from configuration."""
        del rider_id  # all riders share the configured speed
        return int(config.get("rider_speed"))

    @property
    def position(self):
        """Current (x, y) position as a tuple."""
        return self.x, self.y

    @property
    def pos(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "orders": len(self.orders),
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _congestion(self):
        """Count other riders standing on each intersection."""
        counts = {}
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if PathPlanner.is_intersection(other.x, other.y):
                node = (other.x, other.y)
                counts[node] = counts.get(node, 0) + 1
        return counts

    def _begin_order(self):
        """Start serving the first queued order: head to the restaurant."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self.route = _PLANNER.plan_from(self.position, order.res_pos,
                                        self._congestion())
        self._record("accepted_order", order.id)

    def _resolve_arrivals(self, completed):
        """Handle leg completion while the rider has no remaining route.

        Transitions:
            PICKING_UP -> DELIVERING when the restaurant is reached.
            DELIVERING -> IDLE (or next order) when the customer is reached.
        """
        while self.state != IDLE and not self.route:
            if not self.orders:
                logger.error("Rider %s was active without orders; resetting.",
                             self.rider_id)
                self.state = IDLE
                self.special_case = False
                break
            order = self.orders[0]
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.status = "delivering"
                self.special_case = True
                self._record("arrived_at_merchant", order.id)
                self.route = _PLANNER.plan_from(self.position, order.cus_pos,
                                                self._congestion())
            else:
                self.orders.pop(0)
                order.complete(_current_tick())
                self.completed_count += 1
                self.special_case = False
                self._record("delivered_to_customer", order.id)
                completed.append(order)
                if self.orders:
                    self._begin_order()
                else:
                    self.state = IDLE

    def _step(self):
        """Advance along the first segment of the route by up to ``speed``."""
        target = self.route[0]
        dx = target[0] - self.x
        dy = target[1] - self.y
        if dx != 0:
            move = min(self.speed, abs(dx))
            self.x += move if dx > 0 else -move
        elif dy != 0:
            move = min(self.speed, abs(dy))
            self.y += move if dy > 0 else -move
        else:
            self.route.pop(0)
            return
        self.distance_traveled += move
        if (self.x, self.y) == target:
            self.route.pop(0)

    def move(self):
        """Advance the rider by one tick.

        Starts a newly queued order when idle, performs one movement step
        and records every state transition with a log entry.

        Returns:
            list[Order]: Orders delivered during this tick.
        """
        completed = []
        if self.state == IDLE:
            if not self.orders:
                return completed
            self._begin_order()
        self._resolve_arrivals(completed)
        if self.state != IDLE and self.route:
            self._step()
            self._resolve_arrivals(completed)
        return completed

    def recover(self):
        """Restore a consistent state after an unexpected failure."""
        self.route = []
        self.special_case = False
        if not self.orders:
            self.state = IDLE
            return
        if self.state == IDLE:
            self.state = PICKING_UP
        goal = self.orders[0].cus_pos if self.state == DELIVERING \
            else self.orders[0].res_pos
        self.route = _PLANNER.plan_from(self.position, goal, self._congestion())
        logger.warning("Rider %s recovered into state %s.", self.rider_id,
                       self.state_name)

    def to_dict(self):
        """Return a JSON-serialisable representation."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_traveled": self.distance_traveled,
            "completed_count": self.completed_count,
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
