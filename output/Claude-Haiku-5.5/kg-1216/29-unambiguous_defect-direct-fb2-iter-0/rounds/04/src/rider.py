"""Rider entity: state machine, movement along planned routes, and event log."""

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

DEFAULT_SPEED = 10
DEFAULT_DELIVERY_FEE = 10
MAX_LOG_ENTRIES = 5000
MAX_STEPS_PER_TICK = 50

# Initial road positions. Per PRD sections 2.1 and 2.4, streets are grid lines
# (exactly one coordinate is a multiple of 100). Points where both coordinates
# are multiples of 100 are restaurant/customer locations and are never used.
# All spawn points are strictly inside the map (0 < x, y < 800).
SPAWN_POINTS = [
    (100, 250), (300, 350), (500, 150), (700, 450), (200, 650),
    (400, 550), (600, 750), (150, 300), (350, 600), (450, 200),
    (250, 400), (650, 100),
]


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Movement in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders, served in list order.
        special_case: True when the current route is straight or empty.
        route: Remaining waypoints for the current leg.
        log: Status-change history; each entry is a dict with keys
            "event", "order_id", "rider_id", "time", "x", "y", "state".
    """

    def __init__(self, rider_id, x=None, y=None, speed=DEFAULT_SPEED):
        """Create a rider standing on a road.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x; defaults to a road spawn point.
            y: Optional starting y; defaults to a road spawn point.
            speed: Units moved per tick (positive integer).

        Raises:
            ValueError: If speed is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("rider speed must be positive")
        if x is None or y is None:
            x, y = SPAWN_POINTS[(int(rider_id) - 1) % len(SPAWN_POINTS)]
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self._pending = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as an (x, y) tuple."""
        return self.x, self.y

    @property
    def is_idle(self):
        """True when the rider is free to accept a new order."""
        return self.state == STATE_IDLE and not self.orders

    def _record(self, event, order_id):
        """Append a status-change entry to the log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.

        Returns:
            dict: The created log entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": STATE_NAMES[self.state],
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        self._pending.append(entry)
        logger.info("Rider %d: %s order=%s at (%d,%d)",
                    self.rider_id, event, order_id, self.x, self.y)
        return entry

    def _other_positions(self):
        """Return positions of all other riders (used for conflict avoidance)."""
        riders = globalvar.get_value("riders", []) or []
        return [(r.x, r.y) for r in riders if r is not self]

    def _delivery_fee(self):
        """Return the configured fee credited to funds per delivery."""
        config = globalvar.get_value("config", {}) or {}
        return int(config.get("delivery_fee", DEFAULT_DELIVERY_FEE))

    def _start_pickup(self, order):
        """Begin the pickup leg toward the restaurant of ``order``."""
        self.state = STATE_PICKING_UP
        order.start_pickup()
        self.route = PathPlanner.plan(
            (self.x, self.y), order.res_pos, avoid=self._other_positions()
        )
        self.special_case = len(self.route) <= 1
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant and start the delivery leg."""
        tick = globalvar.get_value("tick", 0)
        order.mark_picked_up(tick)
        self.state = STATE_DELIVERING
        self._record("arrived_at_merchant", order.id)
        self.route = PathPlanner.plan(
            (self.x, self.y), order.cus_pos, avoid=self._other_positions()
        )
        self.special_case = len(self.route) <= 1

    def _deliver(self, order):
        """Complete the order at the customer and release the rider."""
        tick = globalvar.get_value("tick", 0)
        order.complete(tick)
        if order in self.orders:
            self.orders.remove(order)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + self._delivery_fee())
        self._record("delivered_to_customer", order.id)
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def _advance(self, budget):
        """Move along ``self.route`` spending at most ``budget`` units.

        Movement is axis-aligned: along x first when both differences are
        non-zero, which keeps the rider on street lines.

        Args:
            budget: Remaining movement units for this tick.

        Returns:
            int: Unused movement budget.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = tx, ty
                budget -= distance
                self.route.pop(0)
            elif dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
                budget -= step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
                budget -= step
        return budget

    def move(self):
        """Advance the rider by one tick.

        Performs state transitions (idle -> picking up -> delivering -> idle)
        and movement. Each transition appends an entry to ``self.log``.

        Returns:
            list[dict]: Log entries produced during this tick.
        """
        self._pending = []
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had no orders while in state %d; "
                               "resetting to idle", self.rider_id, self.state)
                self.state = STATE_IDLE
                self.route = []
            return []

        budget = self.speed
        for _ in range(MAX_STEPS_PER_TICK):
            order = self.orders[0]
            if self.state == STATE_IDLE:
                self._start_pickup(order)
            if self.route:
                budget = self._advance(budget)
                if self.route:
                    break
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(order)
                continue
            self._deliver(order)
            if not self.orders or budget <= 0:
                break

        events = self._pending
        self._pending = []
        return events

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            dict: Rider fields including assigned order IDs.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={STATE_NAMES[self.state]}, orders={len(self.orders)})")
