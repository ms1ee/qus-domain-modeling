"""Rider model: state machine, street-based movement and event logging."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def _current_tick():
    """Return the current simulation tick from the global store."""
    return globalvar.get_value("tick", 0)


def default_start_position(rider_id):
    """Return a deterministic initial position on a street for a rider.

    A rider starts at the midpoint of a horizontal street segment inside the
    map: x is the centre of a grid column (``col * 100 + 50``) and y is an
    interior street line (100-700). Such a point is on a road, is not an
    integer-hundreds restaurant/customer location, and lies strictly inside
    the map. Riders are spread over the 8x8 grid, cycling when there are more
    than 64 riders.

    Args:
        rider_id: Non-negative rider identifier.

    Returns:
        Tuple ``(x, y)`` of integers.
    """
    cell = config.CELL_SIZE
    cells = config.GRID_CELLS
    index = int(rider_id) % (cells * cells)
    column = index % cells
    row = index // cells
    street_y = (row % (cells - 1) + 1) * cell
    return column * cell + cell // 2, street_y


def _validate_coordinate(value, label):
    """Validate that a coordinate is an integer within the map bounds.

    Args:
        value: Coordinate to check.
        label: Name used in error messages.

    Returns:
        The coordinate as a Python int.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-MAP_SIZE.
    """
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    if number != value:
        raise ValueError(f"{label} must be an integer, got {value!r}")
    if not 0 <= number <= config.MAP_SIZE:
        raise ValueError(f"{label} {number} is outside 0-{config.MAP_SIZE}")
    return number


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Attributes:
        rider_id: Unique non-negative integer identifier.
        x, y: Current integer map coordinates.
        speed: Movement budget in map units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: FIFO list of assigned Order objects; the first is active.
        special_case: True while travelling in a straight line directly
            above/below (or beside) the current target.
        log: List of event dicts with keys including "event" and "order_id".
        distance_travelled: Total map units moved so far.

    Riders share streets and never block each other, so movement cannot
    deadlock; each rider follows its own precomputed route.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique non-negative integer identifier.
            x: Optional starting x coordinate (integer in [0, MAP_SIZE]).
                Defaults to the x of the rider's initial street position.
            y: Optional starting y coordinate (integer in [0, MAP_SIZE]).
            speed: Optional movement speed; defaults to ``config.RIDER_SPEED``.

        Raises:
            ValueError: On invalid id, speed, or out-of-range coordinates.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 0:
            raise ValueError(f"rider_id must be a non-negative integer, got {rider_id!r}")
        if x is None or y is None:
            default_x, default_y = default_start_position(rider_id)
            x = default_x if x is None else x
            y = default_y if y is None else y
        x = _validate_coordinate(x, "x")
        y = _validate_coordinate(y, "y")
        self.speed = int(speed) if speed is not None else int(config.RIDER_SPEED)
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")

        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self._waypoints = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def load(self):
        """Return the number of orders currently assigned to this rider."""
        return len(self.orders)

    @property
    def is_available(self):
        """Return True if the rider is idle and has no assigned orders."""
        return self.state == Rider.IDLE and not self.orders

    def current_order(self):
        """Return the order being served now, or None."""
        return self.orders[0] if self.orders else None

    def state_name(self):
        """Return a human-readable label for the current state."""
        return Rider.STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            idle -> picking up (order accepted),
            picking up -> delivering (arrived at restaurant),
            delivering -> idle or picking up the next queued order (delivered).
        """
        if not self.orders:
            self.state = Rider.IDLE
            self.special_case = False
            self._waypoints = []
            return

        if self.state == Rider.IDLE:
            self._begin_pickup(self.orders[0])

        moved = self._advance(self.speed)
        self.distance_travelled += moved
        if not self._waypoints:
            self._on_arrival()

    def _begin_pickup(self, order):
        """Switch to the picking-up state and route to the restaurant."""
        self.state = Rider.PICKING_UP
        order.status = order.PICKING_UP
        self._record("accepted_order", order.id)
        self._set_route(order.res_pos)

    def _set_route(self, goal):
        """Compute the waypoint route from the current position to ``goal``."""
        self._waypoints = PathPlanner.plan((self.x, self.y), goal)
        self.special_case = self.x == goal[0] or self.y == goal[1]

    def _advance(self, budget):
        """Spend up to ``budget`` map units travelling along the waypoints.

        Returns:
            The number of map units actually moved.
        """
        moved = 0
        while budget > 0 and self._waypoints:
            tx, ty = self._waypoints[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self._waypoints.pop(0)
                continue
            if dx != 0:
                step = max(-budget, min(budget, dx))
                self.x += step
            else:
                step = max(-budget, min(budget, dy))
                self.y += step
            budget -= abs(step)
            moved += abs(step)
        return moved

    def _on_arrival(self):
        """Handle reaching the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == Rider.PICKING_UP:
            order.mark_picked_up()
            self.state = Rider.DELIVERING
            order.status = order.DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._set_route(order.cus_pos)
        elif self.state == Rider.DELIVERING:
            order.complete()
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            if self.orders:
                self._begin_pickup(self.orders[0])
            else:
                self.state = Rider.IDLE
                self.special_case = False
                self._waypoints = []
        else:
            logger.error("Rider %s arrived in unexpected state %s",
                         self.rider_id, self.state)

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        overflow = len(self.log) - config.MAX_RIDER_LOG_ENTRIES
        if overflow > 0:
            del self.log[:overflow]
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)

    def to_dict(self, include_log=False):
        """Return a JSON-serialisable snapshot of the rider.

        Args:
            include_log: Whether to include the full event log.
        """
        data = {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }
        if include_log:
            data["log"] = list(self.log)
        return data
