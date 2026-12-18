"""Rider model: state machine, street movement and order processing.

States: 0 = idle, 1 = picking up (heading to restaurant), 2 = delivering
(heading to customer). Orders are assigned by appending them to
``rider.orders``; the next call to ``move()`` picks them up.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import Path, PathPlanner, Point, snap_to_lattice

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 10
MAX_LOG_ENTRIES = 5000
PENDING_STATUSES = ("created", "assigned")
ACTIVE_STATUSES = ("picking_up", "delivering")

_PLANNER = PathPlanner()


def get_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("tick", 0))


def spawn_point(rider_id: int) -> Point:
    """Return the starting road point for a newly created rider.

    Riders start on the bottom edge street at ``(50, 0)``. The y coordinate
    lies on a grid line, while x is not an integer hundred. The point is
    therefore a road position that is neither a street intersection nor a
    restaurant/customer cell centre, and it lies inside the map.

    Args:
        rider_id: Identifier of the rider (unused; kept for API stability).

    Returns:
        The point ``(50, 0)``.
    """
    return (50, 0)


class Rider:
    """A delivery rider that moves along streets and serves orders."""

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider on a road.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x; defaults to a road position.
            y: Optional starting y; defaults to a road position.
            speed: Movement speed in units per tick.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("Rider speed must be positive.")
        self.rider_id: int = int(rider_id)
        if x is None or y is None:
            x, y = spawn_point(self.rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` location of the rider."""
        return (self.x, self.y)

    # ------------------------------------------------------------------ #
    # Logging helpers
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log (bounded in size).

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order identifier, or None.
        """
        self.log.append({
            "tick": get_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]

    # ------------------------------------------------------------------ #
    # Order processing
    # ------------------------------------------------------------------ #
    def _active_order(self) -> Optional[Any]:
        """Return the order currently being picked up or delivered, if any."""
        for order in self.orders:
            if order.status in ACTIVE_STATUSES:
                return order
        return None

    def _next_pending_order(self) -> Optional[Any]:
        """Return the first order that has been assigned but not yet started.

        Orders appended directly to ``rider.orders`` are still in the
        ``"created"`` status, so both created and assigned orders are pending.
        """
        for order in self.orders:
            if order.status in PENDING_STATUSES:
                return order
        return None

    def _set_idle(self) -> None:
        """Put the rider into the idle state and clear its route."""
        self.state = STATE_IDLE
        self.special_case = False
        self.route = []

    def _start_next_order(self) -> bool:
        """Begin processing the next pending order.

        Returns:
            True if a pending order was started, False if the rider became idle.
        """
        order = self._next_pending_order()
        if order is None:
            self._set_idle()
            return False
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.restaurant_pos, order)
        self._record("accepted_order", order.id)
        return True

    def _blocked_points(self) -> Set[Point]:
        """Lattice points currently occupied by other riders."""
        riders = globalvar.get_value("riders", []) or []
        return {snap_to_lattice((r.x, r.y)) for r in riders if r is not self}

    def _plan_to(self, target: Point, order: Any) -> None:
        """Plan a route from the current position to ``target``.

        Args:
            target: Destination grid point.
            order: Order whose distance counter is increased by the route length.
        """
        path: Path = _PLANNER.plan((self.x, self.y), target, self._blocked_points())
        self.route = list(path.points[1:])
        self.special_case = path.is_straight
        order.distance += path.length
        if not path.is_complete:
            logger.warning("Rider %d could not find a clean route to %s",
                           self.rider_id, target)

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def _advance(self, budget: int) -> None:
        """Move along the planned route using up to ``budget`` units.

        Each route segment is traversed horizontally first and then
        vertically, which keeps movement on the street grid.

        Args:
            budget: Maximum distance to travel this tick.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            remaining = abs(dx) + abs(dy)
            if remaining <= budget:
                self.x, self.y = tx, ty
                budget -= remaining
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
                budget -= step
            if budget > 0 and dy != 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
                budget -= step

    def _check_arrival(self, completed: List[Any]) -> None:
        """Handle pickup/delivery transitions once the rider has arrived.

        Args:
            completed: List that receives orders delivered during this call.
        """
        while True:
            if self.route:
                return
            order = self._active_order()
            if order is None:
                self._set_idle()
                return
            target = (order.restaurant_pos if self.state == STATE_PICKING_UP
                      else order.customer_pos)
            if (self.x, self.y) != target:
                # Recovery path: the route ended off target, so replan.
                self._plan_to(target, order)
                return
            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
                self._plan_to(order.customer_pos, order)
                continue
            # STATE_DELIVERING and at the customer's location.
            order.complete(get_tick())
            self.orders.remove(order)
            completed.append(order)
            self._record("delivered_to_customer", order.id)
            self._set_idle()
            self._start_next_order()

    def move(self) -> List[Any]:
        """Advance the rider by one tick.

        Handles order acceptance, movement, arrival at the restaurant, and
        delivery completion.

        Returns:
            Orders completed during this tick (may be empty).
        """
        completed: List[Any] = []
        if self.state == STATE_IDLE and not self._start_next_order():
            return completed
        self._advance(self.speed)
        self._check_arrival(completed)
        return completed

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": list(self.log),
        }
