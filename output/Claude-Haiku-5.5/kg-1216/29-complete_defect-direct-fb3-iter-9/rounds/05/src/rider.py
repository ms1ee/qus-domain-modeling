"""Rider domain model: state machine, movement, and event logging.

Rider states:
    0 (idle)        -- available; no order in progress.
    1 (picking up)  -- driving to the restaurant of ``orders[0]``.
    2 (delivering)  -- driving to the customer of ``orders[0]``.

State transitions happen inside :meth:`Rider.move`:
    idle -> picking up   when an order is present (event "accepted_order")
    picking up -> delivering on arrival at the restaurant
                         (event "arrived_at_merchant")
    delivering -> idle   on arrival at the customer
                         (event "delivered_to_customer")
"""

import logging

import globalvar
from config import (
    COORD_MAX,
    COORD_MIN,
    DEFAULT_SPEED,
    HUB_POSITION,
    MAX_LOG_ENTRIES,
    MAX_WAIT_TICKS,
)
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

_planner = PathPlanner()


def current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0))


def _validate_int(value, name: str) -> int:
    """Ensure ``value`` is a real integer (bools are rejected).

    Raises:
        TypeError: If ``value`` is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    return value


def _validate_coordinate(value, name: str) -> int:
    """Normalise a coordinate to an integer clamped to the map range 0-800.

    Abnormal but numeric inputs are handled at the boundaries: floats are
    truncated to integers and out-of-range values are clamped to the nearest
    map edge, so a rider is always placed on the map.

    Args:
        value: Coordinate value (int or float).
        name: Label used in error messages.

    Returns:
        Integer coordinate within 0-800.

    Raises:
        TypeError: If ``value`` is not numeric (bools are rejected).
    """
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a number, got {value!r}")
    if isinstance(value, float):
        value = int(value)
    if not isinstance(value, int):
        raise TypeError(f"{name} must be a number, got {value!r}")
    if value < COORD_MIN:
        logger.warning("%s %s below map range; clamped to %s", name, value, COORD_MIN)
        return COORD_MIN
    if value > COORD_MAX:
        logger.warning("%s %s above map range; clamped to %s", name, value, COORD_MAX)
        return COORD_MAX
    return value


def advance_along_path(x: int, y: int, path, speed: int):
    """Move up to ``speed`` units along ``path`` without mutating inputs.

    Args:
        x: Current x coordinate.
        y: Current y coordinate.
        path: Remaining waypoints; each leg is axis-aligned.
        speed: Maximum distance to travel this tick.

    Returns:
        Tuple ``(new_x, new_y, remaining_path)``.
    """
    remaining = speed
    path = list(path)
    while remaining > 0 and path:
        wx, wy = path[0]
        dx, dy = wx - x, wy - y
        dist = abs(dx) + abs(dy)
        if dist == 0:
            path.pop(0)
            continue
        if dist <= remaining:
            x, y = wx, wy
            remaining -= dist
            path.pop(0)
        else:
            if dx != 0:
                step = min(remaining, abs(dx))
                x += step if dx > 0 else -step
            else:
                step = min(remaining, abs(dy))
                y += step if dy > 0 else -step
            remaining = 0
    return x, y, path


class Rider:
    """A delivery rider who moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers in 0-800).
        speed: Movement speed in units per tick (positive integer).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is on a straight, aligned route.
        path: Remaining waypoints of the current leg sequence.
        wait_ticks: Consecutive ticks spent waiting for another rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = HUB_POSITION[0],
        y: int = HUB_POSITION[1],
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider in the idle state and log its spawn.

        Args:
            rider_id: Unique identifier (integer).
            x: Starting x coordinate (clamped to 0-800).
            y: Starting y coordinate (clamped to 0-800).
            speed: Movement speed in units per tick (positive integer).

        Raises:
            TypeError: If rider_id or speed is not an integer, or a coordinate
                is not numeric.
            ValueError: If speed is not positive.
        """
        self.rider_id = _validate_int(rider_id, "rider_id")
        self.x = _validate_coordinate(x, "x")
        self.y = _validate_coordinate(y, "y")
        self.speed = _validate_int(speed, "speed")
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._log("spawn")

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _log(self, event: str, order_id=None) -> None:
        """Append an event entry to the rider log (bounded in size)."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.info(
            "tick=%s rider=%s event=%s order=%s pos=(%s,%s)",
            entry["tick"], self.rider_id, event, order_id, self.x, self.y,
        )

    # ------------------------------------------------------------------
    # Routing helpers
    # ------------------------------------------------------------------
    def _current_target(self):
        """Return the destination for the current state, or None."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_DELIVERING:
            return order.cus_pos
        return order.res_pos

    def _set_route(self, target) -> None:
        """Plan a fresh route from the current position to ``target``."""
        self.path = _planner.plan((self.x, self.y), target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def _begin_pickup(self) -> None:
        """Transition idle -> picking up for the first order in the queue."""
        self.state = STATE_PICKING_UP
        order = self.orders[0]
        order.mark_accepted()
        self._log("accepted_order", order.id)
        self._set_route(order.res_pos)

    def _check_arrival(self) -> None:
        """Handle arrivals at restaurants and customers and recover routes.

        Called whenever the rider has no remaining waypoints. Performs the
        pickup and delivery state transitions and their log entries.
        """
        if self.state == STATE_IDLE:
            return
        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            return
        tick = current_tick()
        while not self.path:
            order = self.orders[0]
            target = self._current_target()
            if (self.x, self.y) != target:
                # Recovery path: route was lost (e.g. after loading state).
                self._set_route(target)
                return
            if self.state == STATE_PICKING_UP:
                order.mark_picked_up(tick)
                self.state = STATE_DELIVERING
                self._log("arrived_at_merchant", order.id)
                self._set_route(order.cus_pos)
            else:
                order.complete(tick)
                self._log("delivered_to_customer", order.id)
                self.orders.pop(0)
                self.state = STATE_IDLE
                self.path = []
                return

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def peek_next_position(self):
        """Return where the rider would be after one unblocked tick.

        Used by the system to detect conflicts with other riders.

        Returns:
            Tuple ``(x, y)`` of the predicted position.
        """
        here = (self.x, self.y)
        if self.path:
            path = self.path
        elif self.state == STATE_IDLE:
            if not self.orders:
                return here
            path = _planner.plan(here, self.orders[0].res_pos)
        else:
            target = self._current_target()
            if target is None or target == here:
                return here
            path = _planner.plan(here, target)
        nx, ny, _ = advance_along_path(self.x, self.y, path, self.speed)
        return nx, ny

    def move(self, blocked: bool = False) -> None:
        """Advance the rider by one tick.

        Performs state transitions and writes log entries as needed.

        Args:
            blocked: True if another rider occupies the next cell. The rider
                waits up to ``MAX_WAIT_TICKS`` ticks, after which it proceeds
                to avoid deadlock.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._begin_pickup()

        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            return

        if blocked and self.wait_ticks < MAX_WAIT_TICKS:
            self.wait_ticks += 1
            return
        self.wait_ticks = 0

        if not self.path:
            self._check_arrival()
        if self.path:
            self.x, self.y, self.path = advance_along_path(
                self.x, self.y, self.path, self.speed
            )
        self._check_arrival()

    def status_text(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def to_dict(self) -> dict:
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: dict, orders_by_id: dict) -> "Rider":
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.
            orders_by_id: Mapping of order ID to Order objects.

        Returns:
            The restored Rider. Its route is recomputed on the next tick.
        """
        rider = cls(
            int(data["rider_id"]),
            int(data.get("x", HUB_POSITION[0])),
            int(data.get("y", HUB_POSITION[1])),
            int(data.get("speed", DEFAULT_SPEED)),
        )
        rider.state = int(data.get("state", STATE_IDLE))
        if rider.state not in STATE_NAMES:
            rider.state = STATE_IDLE
        rider.orders = [
            orders_by_id[oid] for oid in data.get("orders", []) if oid in orders_by_id
        ]
        rider.special_case = bool(data.get("special_case", False))
        rider.log = list(data.get("log", []))
        rider.path = []
        return rider
