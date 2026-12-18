"""Rider entity: state machine, street movement and delivery logging.

State transitions:
    IDLE (0)         -> PICKING_UP (1)  when an order is accepted
    PICKING_UP (1)   -> DELIVERING (2)  on arrival at the restaurant
    DELIVERING (2)   -> IDLE (0)        on delivery to the customer
"""

from __future__ import annotations

import logging

from config import param
from globalvar import get_value, set_value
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

SPAWN_X = 100  # Initial rider position (street intersection near the origin)
SPAWN_Y = 100

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves along streets and serves orders in FIFO order.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while following a straight-line route.
        path: Remaining turning points to visit.
        target: Current destination point.
        log: Chronological list of event dictionaries with keys including
            "event" and "order_id".
    """

    def __init__(self, rider_id: int) -> None:
        """Create a new idle rider at the spawn position.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = max(1, param("rider_speed"))
        self.state = STATE_IDLE
        self.orders: list = []
        self.special_case = False
        self.path: list = []
        self.target = None
        self.blocked_ticks = 0
        self.log: list = []
        self._log("spawn")
        logger.info("Rider #%d spawned", self.rider_id)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def position(self) -> tuple:
        """Current (x, y) position."""
        return (self.x, self.y)

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(get_value("current_tick") or 0)

    def _log(self, event: str, order_id=None) -> None:
        """Append an event entry to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _others(self) -> list:
        """Return all other riders currently in the system."""
        return [r for r in (get_value("riders") or []) if r is not self]

    def _occupied(self) -> set:
        """Return the set of positions occupied by other riders."""
        return {(r.x, r.y) for r in self._others()}

    def _plan_to(self, goal) -> None:
        """Compute a route from the current position to ``goal``."""
        self.target = goal
        route = _planner.plan((self.x, self.y), goal, self._occupied(), self.speed)
        self.path = list(route.points)
        self.special_case = route.special_case
        self.blocked_ticks = 0

    def _accept(self, tick: int) -> None:
        """Start working on the first queued order (IDLE -> PICKING_UP)."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self._log("accepted_order", order.id)
        logger.info("Rider #%d accepted order #%d at tick %d", self.rider_id, order.id, tick)
        self._plan_to(order.restaurant_access)

    def _next_blocked(self) -> bool:
        """Return True when another rider occupies the next waypoint."""
        if not self.path:
            return False
        nxt = self.path[0]
        return any((other.x, other.y) == nxt for other in self._others())

    def _step(self) -> None:
        """Advance along the path by up to ``speed`` units this tick."""
        remaining = self.speed
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = tx, ty
                self.path.pop(0)
                remaining -= dist
            else:
                if dx != 0:
                    self.x += remaining if dx > 0 else -remaining
                else:
                    self.y += remaining if dy > 0 else -remaining
                remaining = 0

    def _advance(self, tick: int) -> None:
        """Move one tick toward the current target and handle arrival.

        If another rider blocks the next waypoint the rider waits for up to
        ``block_wait_limit`` ticks, after which it proceeds to avoid deadlock.
        """
        if self.path:
            if self._next_blocked():
                self.blocked_ticks += 1
                if self.blocked_ticks <= param("block_wait_limit"):
                    return
                logger.warning(
                    "Rider #%d proceeding despite block to avoid deadlock", self.rider_id
                )
            self.blocked_ticks = 0
            self._step()
        if not self.path:
            self._arrive(tick)

    def _arrive(self, tick: int) -> None:
        """Handle arrival at the current target and transition state."""
        if not self.orders:
            logger.warning("Rider #%d arrived with no orders; resetting", self.rider_id)
            self.state = STATE_IDLE
            self.target = None
            return

        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_delivering(tick)
            self._log("arrived_at_merchant", order.id)
            logger.info("Rider #%d picked up order #%d", self.rider_id, order.id)
            self._plan_to(order.customer_access)
        elif self.state == STATE_DELIVERING:
            fee = param("delivery_fee")
            order.complete(tick, fee)
            set_value("funds", int(get_value("funds") or 0) + fee)
            self._log("delivered_to_customer", order.id)
            logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)
            self.orders.pop(0)
            self.state = STATE_IDLE
            self.path = []
            self.target = None
            if self.orders:
                self._accept(tick)

    def move(self) -> None:
        """Advance this rider by one tick (one unit of simulated time).

        Handles IDLE -> PICKING_UP transitions when orders are queued, moves
        along streets, and processes arrivals and deliveries.
        """
        tick = self._now()
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept(tick)
        if self.state in (STATE_PICKING_UP, STATE_DELIVERING):
            self._advance(tick)

    def recover(self) -> None:
        """Repair an inconsistent state after an unexpected error.

        - Orders queued while IDLE: switch to PICKING_UP and plan the route.
        - No orders while busy: return to IDLE and clear the path.
        - Busy without a path and not at the target: re-plan.
        """
        if self.orders and self.state == STATE_IDLE:
            logger.warning("Rider #%d had orders while idle; recovering", self.rider_id)
            self.state = STATE_PICKING_UP
            self._plan_to(self.orders[0].restaurant_access)
        elif not self.orders and self.state != STATE_IDLE:
            logger.warning("Rider #%d busy without orders; recovering", self.rider_id)
            self.state = STATE_IDLE
            self.path = []
            self.target = None
        elif self.orders and not self.path and self.target is not None \
                and (self.x, self.y) != tuple(self.target):
            logger.warning("Rider #%d lost its route; re-planning", self.rider_id)
            self._plan_to(self.target)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of this rider."""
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
