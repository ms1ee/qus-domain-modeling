"""Rider model: state machine, movement and delivery log.

Rider states:
    0 (IDLE)        - no active order.
    1 (PICKING_UP)  - driving to the restaurant of the active order.
    2 (DELIVERING)  - driving to the customer of the active order.

Assigning an order means appending it to ``rider.orders``. The next call to
``move()`` then performs the state transitions and writes log entries.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Initial attributes from PRD section 2.1 and fixed movement speed.
# Points at integer hundreds are restaurant/customer locations, so the rider
# is spawned on a road point instead: x lies on a street line (400) and y is
# midway between two streets (450).
SPAWN_X = 400
SPAWN_Y = 450
RIDER_SPEED = 10

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: Every order assigned to this rider, including completed
            ones kept as delivery history.
        special_case: True while moving straight toward a target that is
            directly above or below the rider.
        log: Status-change records. Each entry is a dict with exactly the
            keys ``event`` and ``order_id``.
        details: Detailed status-change records with the keys ``event``,
            ``order_id``, ``time``, ``rider_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.details: List[Dict[str, Any]] = []
        self._route: List[Point] = []
        self._destination: Optional[Point] = None
        self._accepted_ids = set()
        self._log_event("spawn", None)

    # ------------------------------------------------------------------
    # Position aliases
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self) -> Point:
        """Current ``(x, y)`` position (alias of ``position``)."""
        return (self.x, self.y)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("current_time", 0) or 0)

    def _log_event(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider logs.

        Args:
            event: One of ``spawn``, ``accepted_order``,
                ``arrived_at_merchant``, ``delivered_to_customer``.
            order_id: Related order identifier, or None.
        """
        self.log.append({"event": event, "order_id": order_id})
        self.details.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": STATE_NAMES[self.state],
        })
        logger.debug("Rider %s: %s order=%s", self.rider_id, event, order_id)

    def _reset_route(self) -> None:
        """Clear the current route and destination."""
        self._destination = None
        self._route = []
        self.special_case = False

    def _travel(self, budget: int) -> None:
        """Advance along the planned route using up to ``budget`` units.

        Args:
            budget: Maximum distance to travel this tick.
        """
        while budget > 0 and self._route:
            tx, ty = self._route[0]
            dx, dy = tx - self.x, ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                budget -= dist
                self._route.pop(0)
            else:
                if dx != 0:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

        if self._destination is not None:
            dest_x, dest_y = self._destination
            self.special_case = self.x == dest_x and self.y != dest_y
        else:
            self.special_case = False

    def _on_arrival(self, order: Any) -> None:
        """Apply state transitions after reaching the current target.

        Args:
            order: The active order the rider is serving.
        """
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_picked_up()
            self._reset_route()
            self._log_event("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(self._now())
            self._reset_route()
            self._log_event("delivered_to_customer", order.id)
            self.state = PICKING_UP if self.active_order() else IDLE

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def active_order(self) -> Optional[Any]:
        """Return the first order that is not completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return how many assigned orders are not yet completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def is_idle(self) -> bool:
        """Return True when the rider has no active order."""
        return self.active_order() is None

    def status_name(self) -> str:
        """Return the human-readable state name."""
        return STATE_NAMES[self.state]

    def sync_state(self) -> None:
        """Repair the state so that it agrees with the active order list."""
        if self.active_order() is None:
            self.state = IDLE
            self._reset_route()
        elif self.state == IDLE:
            self.state = PICKING_UP

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles acceptance of a new order, movement along the street grid,
        arrival at the restaurant (idle to picking up to delivering) and
        delivery to the customer (delivering to picking up or idle).
        """
        order = self.active_order()
        if order is None:
            if self.state != IDLE:
                self.state = IDLE
            self._reset_route()
            return

        if self.state == IDLE:
            self.state = PICKING_UP
        if order.id not in self._accepted_ids:
            self._accepted_ids.add(order.id)
            self._log_event("accepted_order", order.id)

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        if self._destination != target:
            self._destination = target
            self._route = PathPlanner.plan_route((self.x, self.y), target)

        self._travel(self.speed)

        if (self.x, self.y) == target:
            self._on_arrival(order)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.details),
        }
