"""Rider model: state machine, movement, and order execution.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): travelling to the restaurant.
    2 (DELIVERING): travelling to the customer.

Each call to ``move()`` advances the rider by one simulated tick and performs
any state transitions that the tick causes. Log entries are written at the
transition points.

Initial attributes of a newly created rider (when not given explicitly):
    x, y: (450, 450), the center point of the central grid cell (4, 4).
    speed: 10 units per tick.
    state: 0 (idle), no orders, special_case False.
"""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that moves on the grid and executes assigned orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position (integers, 0-800).
        speed: Movement speed in units per tick.
        state: Current state enum (0, 1, or 2).
        orders: List of assigned orders. The first item is the active order.
        special_case: True when the current leg is a straight line.
        path: Remaining waypoints for the current leg.
        target: Destination of the current leg, or None.
        delivered_count: Number of completed deliveries.
        log: List of dict entries with keys event, order_id, time, x, y, state.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
    DEFAULT_X = 450
    DEFAULT_Y = 450
    DEFAULT_SPEED = 10
    MAX_LOG_ENTRIES = 5000

    def __init__(self, rider_id, x=DEFAULT_X, y=DEFAULT_Y, speed=DEFAULT_SPEED):
        """Create a new idle rider and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (default 450, center of cell (4, 4)).
            y: Initial y coordinate (default 450, center of cell (4, 4)).
            speed: Movement speed in units per tick (default 10).

        Raises:
            TypeError: If rider_id is not an integer.
            ValueError: If speed is not a positive integer.
        """
        if not isinstance(rider_id, int) or isinstance(rider_id, bool):
            raise TypeError("rider_id must be an integer")
        if not isinstance(speed, int) or isinstance(speed, bool) or speed <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id = rider_id
        self.x = self._clamp(x)
        self.y = self._clamp(y)
        self.speed = speed
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.target = None
        self.delivered_count = 0
        self.log = []
        self._record("spawn", None)

    @staticmethod
    def _clamp(value):
        """Clamp a coordinate into the map range 0-800."""
        return max(0, min(PathPlanner.MAP_SIZE, int(value)))

    @property
    def position(self):
        """Current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return Rider.STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append a log entry describing a key moment.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > self.MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - self.MAX_LOG_ENTRIES]
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _occupied_cells(self):
        """Return the set of cells currently occupied by other riders."""
        cells = set()
        for other in globalvar.get_value("riders", []):
            if other is not self:
                cells.add(PathPlanner.cell_of(other.x, other.y))
        return cells

    def _plan_to(self, target):
        """Plan a new leg from the current position to ``target``.

        Args:
            target: Destination cell center ``(x, y)``.
        """
        self.target = tuple(target)
        self.special_case = PathPlanner.is_straight(self.position, self.target)
        self.path = PathPlanner.plan(self.position, self.target,
                                     avoid=self._occupied_cells())

    def _advance(self):
        """Move along the current path by up to ``speed`` units.

        Returns:
            Distance actually travelled in map units.
        """
        remaining = self.speed
        travelled = 0
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            if self.x != tx:
                step = min(remaining, abs(tx - self.x))
                self.x += step if tx > self.x else -step
                remaining -= step
                travelled += step
            if remaining > 0 and self.y != ty:
                step = min(remaining, abs(ty - self.y))
                self.y += step if ty > self.y else -step
                remaining -= step
                travelled += step
            if self.x == tx and self.y == ty:
                self.path.pop(0)
        return travelled

    def _start_order(self, order):
        """Begin the pickup leg for an order.

        Args:
            order: The order to start.
        """
        self.state = Rider.PICKING_UP
        order.set_status(Order.PICKING_UP)
        self._record("accepted_order", order.id)
        self._plan_to(order.res_pos)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant and start the delivery leg.

        Args:
            order: The active order.
        """
        self.state = Rider.DELIVERING
        order.pickup_tick = globalvar.get_value("tick", 0)
        order.set_status(Order.DELIVERING)
        self._record("arrived_at_merchant", order.id)
        self._plan_to(order.cus_pos)

    def _deliver(self):
        """Complete the active order at the customer's location.

        Returns:
            The completed Order.
        """
        order = self.orders.pop(0)
        order.complete(globalvar.get_value("tick", 0))
        self.delivered_count += 1
        self._record("delivered_to_customer", order.id)
        return order

    def _become_idle(self):
        """Reset the rider to the idle state with no active route."""
        self.state = Rider.IDLE
        self.path = []
        self.target = None
        self.special_case = False

    def move(self):
        """Advance the rider by one simulated tick.

        Performs the state transitions for the tick:
            IDLE -> PICKING_UP when an order is present at the start of a tick.
            PICKING_UP -> DELIVERING when the restaurant is reached.
            DELIVERING -> IDLE (or PICKING_UP for the next order) on delivery.

        Returns:
            List of Order objects completed during this tick.
        """
        completed = []
        if not self.orders:
            if self.state != Rider.IDLE:
                self._become_idle()
            return completed

        if self.state == Rider.IDLE:
            self._start_order(self.orders[0])

        travelled = self._advance()
        if travelled and self.orders:
            self.orders[0].add_distance(travelled)

        if not self.path and self.orders:
            if self.state == Rider.PICKING_UP:
                self._arrive_at_merchant(self.orders[0])
            elif self.state == Rider.DELIVERING:
                completed.append(self._deliver())
                if self.orders:
                    self._start_order(self.orders[0])
                else:
                    self._become_idle()
        return completed

    def recover(self):
        """Restore a consistent state after an unexpected error.

        Clamps the position, clears stale paths, and replans the current leg
        when the rider has an active order.
        """
        self.x = self._clamp(self.x)
        self.y = self._clamp(self.y)
        if not self.orders:
            self._become_idle()
            return
        order = self.orders[0]
        if self.state == Rider.IDLE:
            self.path = []
            return
        if self.state == Rider.PICKING_UP:
            self._plan_to(order.res_pos)
        else:
            self.state = Rider.DELIVERING
            self._plan_to(order.cus_pos)
        logger.warning("Rider %s recovered its state", self.rider_id)

    def to_dict(self):
        """Return a JSON-serializable representation of the rider.

        Returns:
            Dictionary with the rider's fields and log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "delivered_count": self.delivered_count,
            "log": list(self.log),
        }
