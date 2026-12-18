"""Rider model: state machine, street-based movement and event logging.

Rider states:
    0 (idle): no active order.
    1 (picking up): travelling to the restaurant of the head order.
    2 (delivering): travelling to the customer of the head order.

Orders are assigned by appending them to ``rider.orders``. The rider picks
them up on its next ``move()`` call and logs an "accepted_order" entry.

Routes run along streets to the access point of the destination cell and
then take a straight final leg into the destination cell center.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import PathPlanner, access_point, path_length, snap_to_street
from order_model import Order

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Default spawn position: a street intersection near the origin.
DEFAULT_X = 100
DEFAULT_Y = 100
# Default movement speed in units per tick.
DEFAULT_SPEED = 10

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_PLANNER = PathPlanner()


def _current_tick() -> int:
    """Return the simulated tick from the global store."""
    return int(globalvar.get_value("current_tick") or 0)


def _max_log_entries() -> int:
    """Return the configured maximum number of log entries per rider."""
    config = globalvar.get_value("config") or {}
    return int(config.get("max_rider_log", 10000))


def _is_cell_center(x: int, y: int) -> bool:
    """Return True when the point is the center of a grid cell."""
    return x % 100 == 50 and y % 100 == 50


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, 0-800).
        speed: Movement speed in units per tick.
        state: Enum 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is directly above or below its
            current waypoint (straight vertical run).
        path: Remaining waypoints to the current destination.
        log: Status change records; each entry is a dict with keys
            "event", "order_id", "tick", "x", "y", "state" and "rider_id".
    """

    def __init__(self, rider_id: int, x: int = DEFAULT_X, y: int = DEFAULT_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed in units per tick (must be positive).

        Raises:
            ValueError: If speed is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("Rider speed must be a positive integer")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: Set[int] = set()
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current position as (x, y)."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_available(self) -> bool:
        """Return True when the rider holds no orders."""
        return not self.orders

    def move(self) -> List[Order]:
        """Advance the rider by one tick.

        Handles order acceptance, movement along streets, arrival at the
        restaurant (state 1 -> 2) and delivery to the customer (state 2 -> 0).

        Returns:
            List of orders completed during this tick.
        """
        completed: List[Order] = []
        self._accept_new_orders()
        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            return completed

        if self.state == STATE_IDLE:
            self._start_pickup()

        self._advance()
        if self.path:
            return completed

        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            order.mark_picked_up()
            self.state = STATE_DELIVERING
            self.path = self._plan_leg(order.customer_pos, order)
        elif self.state == STATE_DELIVERING:
            order.complete(_current_tick())
            self._record(EVENT_DELIVERED, order.id)
            self.orders.pop(0)
            self._accepted_ids.discard(order.id)
            completed.append(order)
            self.state = STATE_IDLE
            self.path = []
        return completed

    def recover(self) -> None:
        """Reset transient movement data after an unexpected failure."""
        logger.warning("Recovering rider %s to idle state", self.rider_id)
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order identifier or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        })
        limit = _max_log_entries()
        if len(self.log) > limit:
            del self.log[: len(self.log) - limit]

    def _accept_new_orders(self) -> None:
        """Log an acceptance entry for every order not yet acknowledged."""
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._record(EVENT_ACCEPTED, order.id)

    def _select_next_order(self) -> None:
        """Multi-destination optimisation: serve the nearest pickup first."""
        if len(self.orders) <= 1:
            return
        pickups = [access_point(o.restaurant_x, o.restaurant_y) for o in self.orders]
        best = _PLANNER.nearest(self.position, pickups)
        if best:
            self.orders.insert(0, self.orders.pop(best))

    def _start_pickup(self) -> None:
        """Begin the pickup leg for the head order."""
        self._select_next_order()
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        self.path = self._plan_leg(order.restaurant_pos, order)

    def _plan_leg(self, target_center: Tuple[int, int], order: Order) -> List[Tuple[int, int]]:
        """Plan a route to a cell center and accumulate its length.

        The route runs along streets to the access point of the target cell
        and ends with a straight leg into the cell center. If the rider is
        currently at a cell center, it first steps out to its own cell's
        access point. Otherwise it first steps to the nearest street point.

        Args:
            target_center: Grid cell center to reach.
            order: Order whose distance statistic is updated.

        Returns:
            Waypoints from the current position to the target center.
        """
        start = self.position
        if _is_cell_center(self.x, self.y):
            origin = access_point(self.x, self.y)
        else:
            origin = snap_to_street(self.x, self.y)
        target_access = access_point(target_center[0], target_center[1])
        path: List[Tuple[int, int]] = []
        if origin != start:
            path.append(origin)
        path.extend(_PLANNER.plan(origin, target_access))
        if not path or path[-1] != target_center:
            path.append(target_center)
        order.add_distance(path_length(start, path))
        return path

    def _advance(self) -> None:
        """Move up to ``speed`` units along the current path.

        Movement stays on streets except for the final straight leg into a
        cell center. Each waypoint is reached along a single axis. Riders do
        not block each other, so path conflicts cannot cause deadlock.
        """
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.path.pop(0)
                continue
            if dist <= budget:
                self.x, self.y = tx, ty
                budget -= dist
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
                budget -= step
            if budget > 0 and dy != 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
                budget -= step
            break
        target = self.path[0] if self.path else None
        self.special_case = bool(target) and target[0] == self.x and target[1] != self.y
