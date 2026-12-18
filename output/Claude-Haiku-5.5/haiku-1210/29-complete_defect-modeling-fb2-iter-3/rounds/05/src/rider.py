"""Rider model: state machine, movement and order execution.

Rider states:
    0 (IDLE)        available for new orders
    1 (PICKING_UP)  travelling to the restaurant of the current order
    2 (DELIVERING)  travelling to the customer of the current order

Every state change and key event is written to ``Rider.log`` as a dict with
at least the keys ``"event"`` and ``"order_id"``.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
from path_planner import default_planner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

SPAWN_X = 50
SPAWN_Y = 50
DEFAULT_SPEED = 10

Point = Tuple[int, int]


class Rider:
    """A delivery rider moving over the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position in units (0-800).
        speed: Movement speed in units per tick.
        state: Current status enum (0=idle, 1=picking up, 2=delivering).
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is aligned with its target on the
            same vertical or horizontal line.
        log: Chronological list of event dicts.
    """

    def __init__(self, rider_id: int, x: int = SPAWN_X, y: int = SPAWN_Y,
                 speed: Optional[int] = None) -> None:
        """Create an idle rider and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial X coordinate (default 50, the centre of the first cell).
            y: Initial Y coordinate (default 50, the centre of the first cell).
            speed: Speed in units per tick; defaults to the global
                ``rider_speed`` parameter (10).

        Raises:
            ValueError: If the speed is not positive.
        """
        if speed is None:
            speed = int(get_value("rider_speed", DEFAULT_SPEED))
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = default_planner()
        self._path: List[Point] = []
        self._path_target: Optional[Point] = None
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": get_value("current_tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _reset_path(self) -> None:
        """Forget the current planned path."""
        self._path = []
        self._path_target = None

    def _accept_new_orders(self) -> None:
        """Acknowledge newly assigned orders and log their acceptance."""
        for order in self.orders:
            if order.status in ("created", "assigned"):
                order.status = "accepted"
                self._record("accepted_order", order.id)

    def _navigate_to(self, target: Point) -> bool:
        """Advance along the planned path toward ``target`` by one tick.

        Movement is axis-aligned: the rider moves along x until it matches the
        next waypoint's x, then along y. A waypoint is popped once reached.

        Args:
            target: Destination cell centre.

        Returns:
            True if the rider is exactly at ``target`` after this tick.
        """
        if self._path_target != target:
            self._path = []
            self._path_target = target
        if not self._path and self.position != target:
            points = self._planner.route_points(self.position, target)
            if points and points[0] == self.position:
                points = points[1:]
            self._path = list(points)

        budget = self.speed
        while budget > 0 and self._path:
            wx, wy = self._path[0]
            if self.position == (wx, wy):
                self._path.pop(0)
                continue
            if self.x != wx:
                step = min(abs(wx - self.x), budget)
                self.x += step if wx > self.x else -step
            else:
                step = min(abs(wy - self.y), budget)
                self.y += step if wy > self.y else -step
            budget -= step

        target_x, target_y = target
        self.special_case = ((self.x == target_x or self.y == target_y)
                             and self.position != target)
        arrived = self.position == target
        if arrived:
            self._path = []
        return arrived

    def _complete_order(self, order: Any) -> None:
        """Finish the active order, log delivery and update the state."""
        order.complete(get_value("current_tick", 0))
        self.orders.remove(order)
        self._record("delivered_to_customer", order.id)
        self._reset_path()
        self.special_case = False
        self.state = PICKING_UP if self.orders else IDLE

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles acceptance of new orders, the Idle -> Picking Up transition,
        the arrival at the restaurant (Picking Up -> Delivering), and the
        delivery to the customer (Delivering -> Idle, or Picking Up if further
        orders are queued).
        """
        self._accept_new_orders()
        if not self.orders:
            self.state = IDLE
            self.special_case = False
            self._reset_path()
            return

        order = self.orders[0]
        if self.state == IDLE:
            self.state = PICKING_UP

        if self.state == PICKING_UP:
            if order.status == "accepted":
                order.status = "picking_up"
            if self._navigate_to(order.restaurant_center):
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                order.status = "delivering"
                self._reset_path()
        elif self.state == DELIVERING:
            if self._navigate_to(order.customer_center):
                self._complete_order(order)

    def recover_state(self) -> None:
        """Restore a consistent state after an unexpected error."""
        self._reset_path()
        self.special_case = False
        self.state = PICKING_UP if self.orders else IDLE
        logger.warning("rider %s state recovered to %s",
                       self.rider_id, STATE_NAMES[self.state])

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [o.id for o in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={STATE_NAMES[self.state]}, orders={len(self.orders)})")
