"""Rider entity: state machine, movement along streets and event log.

State machine:
    0 (idle)       -> 1 (picking up) when an order is accepted
    1 (picking up) -> 2 (delivering) on arrival at the restaurant
    2 (delivering) -> 0 (idle)       on delivery to the customer
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (
    ORDER_STATUS_PICKING_UP,
    Order,
    manhattan,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking_up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
DEFAULT_X = 100
DEFAULT_Y = 100
MAX_WAIT_TICKS = 3

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in map units per tick.
        state: Integer state enum (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; index 0 is the order currently served.
        special_case: True when the current target is directly above, below,
            or beside the rider (straight-line movement).
        path: Remaining waypoints of the current route.
        log: Chronological list of status-change entries (dicts with keys
            ``event``, ``order_id``, ``tick``, ``x``, ``y``, ``state`` and
            ``rider_id``).
        delivered_count: Number of completed deliveries.
        distance_travelled: Total distance moved in map units.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED,
                 x: int = DEFAULT_X, y: int = DEFAULT_Y) -> None:
        """Create an idle rider.

        Args:
            rider_id: Unique positive identifier.
            speed: Movement speed in units per tick (default 10).
            x: Initial x coordinate (default 100, a street intersection).
            y: Initial y coordinate (default 100, a street intersection).

        Raises:
            ValueError: If ``rider_id`` or ``speed`` is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer")
        if speed <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self.delivered_count: int = 0
        self.distance_travelled: int = 0
        self._wait_ticks: int = 0
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Properties and simple accessors
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_idle(self) -> bool:
        """Return True when the rider is available for new work."""
        return self.state == STATE_IDLE

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or ``None``."""
        return self.orders[0] if self.orders else None

    def reset_to_idle(self) -> None:
        """Force the rider back to an idle state (error recovery)."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self._wait_ticks = 0

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name, e.g. ``accepted_order``.
            order_id: Related order identifier, or ``None``.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider=%s event=%s order=%s tick=%s pos=(%s,%s)",
                    self.rider_id, event, order_id, entry["tick"], self.x, self.y)

    # ------------------------------------------------------------------
    # Simulation tick
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one simulated tick.

        Handles the idle → picking up transition when an order is present,
        plans routes, moves up to ``speed`` units along the route, and
        performs arrival transitions (picking up → delivering and
        delivering → idle).
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                logger.warning("rider=%s had state %s without orders; resetting",
                               self.rider_id, self.state)
                self.reset_to_idle()
            return

        if self.state == STATE_IDLE:
            self._start_pickup(order)

        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos

        if not self.path and self.position != target:
            self.path = PathPlanner.plan(self.position, target)
            self.special_case = (self.x == target[0] or self.y == target[1])

        if self.path:
            self._advance_along_path()

        if not self.path and self.position == target:
            self._on_arrival(order)

    def _start_pickup(self, order: Order) -> None:
        """Transition from idle to picking up for ``order``.

        Args:
            order: The order that has just been accepted.
        """
        self.state = STATE_PICKING_UP
        order.status = ORDER_STATUS_PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)

    def _on_arrival(self, order: Order) -> None:
        """Handle arrival at the current target.

        Args:
            order: The order being served.
        """
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up()
            self.state = STATE_DELIVERING
            self.special_case = False
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == STATE_DELIVERING:
            order.complete()
            if self.orders and self.orders[0] is order:
                self.orders.pop(0)
            else:
                self.orders.remove(order)
            self.delivered_count += 1
            self.state = STATE_IDLE
            self.special_case = False
            self._record(EVENT_DELIVERED, order.id)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _blocked_at(self, point: Tuple[int, int]) -> bool:
        """Return True if a stationary rider occupies ``point``.

        Args:
            point: Waypoint that this rider intends to enter next.

        Returns:
            Whether another stationary rider blocks the waypoint.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if other.position == point and not other.path:
                return True
        return False

    def _advance_along_path(self) -> None:
        """Move along the planned path by at most ``speed`` units.

        Path conflicts are avoided by waiting up to :data:`MAX_WAIT_TICKS`
        ticks behind stationary riders; after that the rider proceeds, which
        breaks potential deadlocks.
        """
        remaining = self.speed
        while remaining > 0 and self.path:
            next_point = self.path[0]
            if self._blocked_at(next_point) and self._wait_ticks < MAX_WAIT_TICKS:
                self._wait_ticks += 1
                logger.debug("rider=%s waiting for %s", self.rider_id, next_point)
                break
            self._wait_ticks = 0

            dx = next_point[0] - self.x
            dy = next_point[1] - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue

            if dx != 0:
                used = min(abs(dx), remaining)
                self.x += _sign(dx) * used
            else:
                used = min(abs(dy), remaining)
                self.y += _sign(dy) * used

            self.distance_travelled += used
            remaining -= used
            if (self.x, self.y) == next_point:
                self.path.pop(0)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary with the rider's current attributes.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "delivered_count": self.delivered_count,
            "distance_travelled": self.distance_travelled,
        }

    def distance_to(self, point: Tuple[int, int]) -> int:
        """Return the Manhattan distance from the rider to ``point``.

        Args:
            point: Target ``(x, y)``.

        Returns:
            Manhattan distance in map units.
        """
        return manhattan(self.position, point)
