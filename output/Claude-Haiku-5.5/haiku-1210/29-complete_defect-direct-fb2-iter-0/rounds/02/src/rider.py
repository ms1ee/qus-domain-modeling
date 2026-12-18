"""Rider entity: state machine, street-based movement and event logging.

State machine:
    IDLE (0)        -> PICKING_UP (1)  when an order is accepted
    PICKING_UP (1)  -> DELIVERING (2)  when the restaurant is reached
    DELIVERING (2)  -> IDLE (0)        when the customer is reached
If more orders are queued the rider immediately accepts the next one.
"""

import logging
from typing import Any, Dict, List

import globalvar
from config import CONFIG
from path_planner import PathPlanner, Point

logger = logging.getLogger("dispatch.rider")


class Rider:
    """A delivery rider that moves across the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while the rider is inside a block (off-street)
            on its final approach to a location.
        log: Event history; each entry is a dict with keys "event",
            "order_id", "tick", "x", "y" and "state".
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking_up", 2: "delivering"}

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the configured spawn point.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x = int(CONFIG["spawn_x"])
        self.y = int(CONFIG["spawn_y"])
        self.speed = int(CONFIG["rider_speed"])
        self.state = self.IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._waypoints: List[Point] = []
        self._wait_ticks = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return self.STATE_NAMES.get(self.state, "unknown")

    @property
    def route(self) -> List[Point]:
        """Remaining waypoints of the current leg (copy)."""
        return list(self._waypoints)

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _tick(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick") or 0)

    def _record(self, event: str, order_id) -> None:
        """Append an entry to the rider log, trimming old entries."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        limit = int(CONFIG["max_log_entries"])
        if len(self.log) > limit:
            del self.log[: len(self.log) - limit]
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _accept(self, order: Any) -> None:
        """Accept an order: go to PICKING_UP and plan the restaurant leg."""
        self.state = self.PICKING_UP
        order.mark_picking_up()
        self._record("accepted_order", order.id)
        self._waypoints = self._planner.plan(self.position, order.res_pos)
        self._wait_ticks = 0

    def _arrive_at_merchant(self, order: Any) -> None:
        """Handle pickup: switch to DELIVERING and plan the customer leg."""
        self.state = self.DELIVERING
        order.mark_delivering(self._tick())
        self._record("arrived_at_merchant", order.id)
        self._waypoints = self._planner.plan(self.position, order.cus_pos)
        self._wait_ticks = 0

    def _deliver(self, order: Any) -> None:
        """Handle delivery: complete the order and return to IDLE."""
        order.complete(self._tick())
        self.orders.pop(0)
        self._record("delivered_to_customer", order.id)
        self.state = self.IDLE
        self._waypoints = []
        self._wait_ticks = 0
        if self.orders:
            self._accept(self.orders[0])

    def _on_arrival(self) -> None:
        """Dispatch the arrival event that matches the current state."""
        order = self.orders[0]
        if self.state == self.PICKING_UP:
            self._arrive_at_merchant(order)
        elif self.state == self.DELIVERING:
            self._deliver(order)
        else:
            self._accept(order)

    def _is_occupied_by_other(self, point: Point) -> bool:
        """Return True if another rider currently stands on ``point``."""
        riders = globalvar.get_value("riders") or []
        return any(
            other is not self and other.position == point for other in riders
        )

    def _travel(self, budget: int) -> int:
        """Move along the planned waypoints using up to ``budget`` units.

        Conflict avoidance: if the next waypoint is occupied by another rider
        this rider yields for up to ``max_wait_ticks`` ticks, after which it
        proceeds anyway to prevent deadlock.

        Returns:
            Remaining budget after movement.
        """
        max_wait = int(CONFIG["max_wait_ticks"])
        while budget > 0 and self._waypoints:
            tx, ty = self._waypoints[0]
            if (self.x, self.y) == (tx, ty):
                self._waypoints.pop(0)
                continue
            if self._wait_ticks < max_wait and self._is_occupied_by_other(
                (tx, ty)
            ):
                self._wait_ticks += 1
                logger.debug("Rider %d yields at %s", self.rider_id, (tx, ty))
                return 0
            dx = tx - self.x
            dy = ty - self.y
            if dx:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self._wait_ticks = 0
        return budget

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance this rider by one tick.

        Handles state transitions and writes the corresponding log entries.
        """
        cell = int(CONFIG["cell_size"])
        if not self.orders:
            if self.state != self.IDLE or self._waypoints:
                logger.warning(
                    "Rider %d had state %s without orders; resetting.",
                    self.rider_id,
                    self.state_name,
                )
                self.state = self.IDLE
                self._waypoints = []
            self.special_case = False
            return

        if self.state == self.IDLE:
            self._accept(self.orders[0])

        budget = int(self.speed)
        while True:
            if self._waypoints:
                budget = self._travel(budget)
                if self._waypoints:
                    break
            if not self.orders or budget <= 0:
                break
            self._on_arrival()

        # Final approach inside a block is treated as a special location.
        self.special_case = self.x % cell != 0 and self.y % cell != 0

    def repair_state(self) -> bool:
        """Fix an inconsistent state (used by consistency checks).

        Returns:
            True if a repair was made.
        """
        if self.state not in self.STATE_NAMES:
            logger.warning("Rider %d had invalid state %s.", self.rider_id, self.state)
            self.state = self.IDLE
            self._waypoints = []
            return True
        if not self.orders and self.state != self.IDLE:
            self.state = self.IDLE
            self._waypoints = []
            return True
        if self.orders and self.state == self.IDLE:
            self._accept(self.orders[0])
            return True
        return False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
