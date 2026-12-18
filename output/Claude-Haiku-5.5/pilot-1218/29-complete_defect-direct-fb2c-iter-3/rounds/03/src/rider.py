"""Rider model: state machine, grid movement and event logging.

A rider works through its ``orders`` list in FIFO order. For the current
order it moves to the restaurant (state 1, picking up) and then to the
customer (state 2, delivering). When no orders remain it returns to idle
(state 0).

A newly created rider starts at the location (435, 385) specified for
new riders in the PRD, with the default speed of 10 units per tick.
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import SETTINGS
from order_model import STATUS_ASSIGNED, STATUS_DELIVERING
from path_planner import Point, PathPlanner

logger = logging.getLogger("dispatch")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

DEPOT_POSITION: Point = (435, 385)


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in units (default start (435, 385)).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while heading straight to a target in the same
            grid column (directly above or below).
        path: Remaining waypoints for the current leg.
        log: Event entries with keys ``event`` and ``order_id`` (plus
            ``tick``, ``x``, ``y`` and ``state`` for diagnostics).
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider at the default location (or the given position).

        Args:
            rider_id: Unique identifier.
            x: Optional starting x coordinate.
            y: Optional starting y coordinate.
            speed: Optional speed; defaults to the configured rider speed.

        Raises:
            TypeError: If ``rider_id`` is not an integer.
            ValueError: If the speed is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        self.rider_id = rider_id
        self.x = DEPOT_POSITION[0] if x is None else x
        self.y = DEPOT_POSITION[1] if y is None else y
        self.speed = SETTINGS["rider_speed"] if speed is None else int(speed)
        if self.speed <= 0:
            raise ValueError("speed must be positive")
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def position(self) -> Point:
        """Return the current position as ``(x, y)``."""
        return self.x, self.y

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the idle-to-picking-up transition when an order is present,
        spends the tick's movement budget along the planned path, and
        processes arrivals at the restaurant and at the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
                self.path = []
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._start_pickup()

        budget = self.speed
        while self.orders:
            budget = self._advance(budget)
            if self.path:
                break
            if not self._handle_arrival():
                break

    def recover(self) -> None:
        """Re-synchronise the state and route with the assigned orders."""
        self.path = []
        self.special_case = False
        if not self.orders:
            self.state = STATE_IDLE
            return
        order = self.orders[0]
        if order.status == STATUS_DELIVERING:
            self.state = STATE_DELIVERING
            self._plan_to(order.cus_pos)
        else:
            self.state = STATE_PICKING_UP
            if order.status == STATUS_ASSIGNED:
                order.mark_picking_up()
            self._plan_to(order.res_pos)
        logger.warning("Rider R%s recovered to state %s", self.rider_id, self.state)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _now(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": self._now(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.debug("Rider R%s %s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, target: Point) -> None:
        """Compute a route from the current position to ``target``."""
        self.path, self.special_case = PathPlanner.plan(self.position(), target)

    def _start_pickup(self) -> None:
        """Transition from idle (or queue advance) to picking up the next order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        order.add_route_point(self.position())
        self._record(EVENT_ACCEPTED, order.id)
        self._plan_to(order.res_pos)

    def _advance(self, budget: int) -> int:
        """Spend movement budget along the path using right-angle moves.

        Returns:
            The unused part of the budget.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                self._on_node_reached()
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
                self._on_node_reached()
        return budget

    def _on_node_reached(self) -> None:
        """Record the reached node on the active order's route."""
        if self.orders:
            self.orders[0].add_route_point(self.position())

    def _handle_arrival(self) -> bool:
        """Process arrival at the current leg's target.

        Returns:
            True if the state changed and a new leg was planned (or the
            order queue advanced); False if the rider is not at a target.
        """
        order = self.orders[0]
        here = self.position()
        if self.state == STATE_PICKING_UP and here == order.res_pos:
            self.state = STATE_DELIVERING
            order.mark_delivering()
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            self._plan_to(order.cus_pos)
            return True
        if self.state == STATE_DELIVERING and here == order.cus_pos:
            order.complete()
            self._record(EVENT_DELIVERED, order.id)
            self.orders.pop(0)
            self.path = []
            self.special_case = False
            if self.orders:
                self._start_pickup()
            else:
                self.state = STATE_IDLE
            return True
        return False
