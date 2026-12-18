"""Rider model: state machine, street-based movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

# Movement speed in units per tick. The PRD lists both 10 (recruitment) and 20
# (rider attributes); the fixed attribute value 20 is used for every rider.
RIDER_SPEED = 20
SPAWN_POSITION: Tuple[int, int] = (400, 400)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    IDLE: "Idle",
    PICKING_UP: "Picking Up",
    DELIVERING: "Delivering",
}


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Units moved per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned (completed ones are kept as history).
        special_case: True when the current target is directly above, below,
            or beside the rider.
        waypoints: Remaining route points for the current leg.
        log: Chronological list of event dictionaries with keys ``event``,
            ``order_id``, ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn position in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x, self.y = SPAWN_POSITION
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.waypoints: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at %s", self.rider_id, self.position)

    # ------------------------------------------------------------------ helpers
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "Unknown")

    def active_orders(self) -> List[Any]:
        """Return orders assigned to this rider that are not yet completed.

        The first element, if any, is the order currently being served.
        """
        return [order for order in self.orders if order.status != "completed"]

    def _current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer" or "recovered".
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s order=%s at %s", self.rider_id, event,
                     order_id, self.position)

    def _is_special_target(self, target: Tuple[int, int]) -> bool:
        """Return True if ``target`` is directly above/below or beside the rider."""
        return self.x == target[0] or self.y == target[1]

    def _reset_idle(self) -> None:
        """Return the rider to the idle state and clear the route."""
        self.state = IDLE
        self.special_case = False
        self.waypoints = []

    # ---------------------------------------------------------------- movement
    def _walk(self, budget: int) -> None:
        """Move along ``self.waypoints`` using at most ``budget`` units.

        Movement is axis-aligned: the rider first closes the x-gap to the next
        waypoint, then the y-gap. Reached waypoints are removed from the route.

        Args:
            budget: Maximum distance to travel this tick.
        """
        while budget > 0 and self.waypoints:
            target_x, target_y = self.waypoints[0]
            if self.x == target_x and self.y == target_y:
                self.waypoints.pop(0)
                continue
            if self.x != target_x:
                delta = target_x - self.x
                step = min(abs(delta), budget)
                self.x += step if delta > 0 else -step
            else:
                delta = target_y - self.y
                step = min(abs(delta), budget)
                self.y += step if delta > 0 else -step
            budget -= step
        while self.waypoints and self.waypoints[0] == (self.x, self.y):
            self.waypoints.pop(0)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions:
          * Idle -> Picking Up when an active order exists.
          * Picking Up -> Delivering on reaching the restaurant.
          * Delivering -> Picking Up (next order) or Idle on delivery.
        """
        if self.state == IDLE:
            pending = self.active_orders()
            if not pending:
                return
            self._start_pickup(pending[0])

        self._walk(self.speed)
        if self.waypoints:
            return

        if self.state == PICKING_UP:
            self._arrive_at_merchant()
        elif self.state == DELIVERING:
            self._deliver_to_customer()

    def _start_pickup(self, order: Any) -> None:
        """Begin the pickup leg for ``order``.

        Args:
            order: The order to pick up.
        """
        order.status = "picking_up"
        order.accepted_tick = self._now()
        self.state = PICKING_UP
        self.waypoints = PathPlanner.plan(self.position, order.res_pos)
        self.special_case = self._is_special_target(order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Handle arrival at the restaurant and start the delivery leg."""
        order = self._current_order()
        if order is None:
            self._reset_idle()
            return
        self.state = DELIVERING
        order.status = "delivering"
        order.pickup_tick = self._now()
        self.waypoints = PathPlanner.plan(self.position, order.cus_pos)
        self.special_case = self._is_special_target(order.cus_pos)
        self._record("arrived_at_merchant", order.id)

    def _deliver_to_customer(self) -> None:
        """Complete the current order and move on to the next one, if any."""
        order = self._current_order()
        if order is None:
            self._reset_idle()
            return
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        logger.info("Order #%d delivered by rider #%d", order.id, self.rider_id)

        next_order = self._current_order()
        if next_order is not None:
            self._start_pickup(next_order)
        else:
            self._reset_idle()

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        The route is rebuilt from the first active order, or the rider is set
        to idle when no active orders remain.
        """
        self.waypoints = []
        order = self._current_order()
        if order is None:
            self._reset_idle()
            self._record("recovered", None)
            return
        if order.status == "delivering":
            self.state = DELIVERING
            self.waypoints = PathPlanner.plan(self.position, order.cus_pos)
        else:
            order.status = "picking_up"
            self.state = PICKING_UP
            self.waypoints = PathPlanner.plan(self.position, order.res_pos)
        self.special_case = False
        self._record("recovered", order.id)

    # ------------------------------------------------------------ serialization
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
