"""Rider model: state machine, route following and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 10
SPAWN_X = 435
SPAWN_Y = 385

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while approaching a target along a straight line
            (directly above, below or beside it).
        log: Status-change events (dicts with "event" and "order_id" keys).
        distance_travelled: Total distance moved.
    """

    def __init__(
        self,
        rider_id: int,
        speed: int = DEFAULT_SPEED,
        x: int = SPAWN_X,
        y: int = SPAWN_Y,
    ) -> None:
        """Create a new idle rider and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            speed: Movement speed in units per tick.
            x: Initial x coordinate.
            y: Initial y coordinate.
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._route: List[Point] = []
        self._route_goal: Optional[Point] = None
        self._log_event("spawn", None)

    # ------------------------------------------------------------------ #
    # Properties and helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def active_order(self) -> Optional[Any]:
        """The order currently being executed, or None."""
        return self.orders[0] if self.orders else None

    def _log_event(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log."""
        entry = {
            "time": globalvar.get_value("time", 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info(
            "Rider %d event=%s order=%s pos=(%d,%d)",
            self.rider_id, event, order_id, self.x, self.y,
        )

    def sync_order_status(self) -> None:
        """Update the status string of every order assigned to this rider."""
        for index, order in enumerate(self.orders):
            if index == 0:
                if self.state == PICKING_UP:
                    order.status = "picking_up"
                elif self.state == DELIVERING:
                    order.status = "delivering"
                else:
                    order.status = "assigned"
            else:
                order.status = "queued"

    def _target_for(self, order: Any) -> Point:
        """Return the destination for the current state of ``order``."""
        if self.state == PICKING_UP:
            return order.restaurant_pos
        return order.customer_pos

    # ------------------------------------------------------------------ #
    # Order assignment
    # ------------------------------------------------------------------ #
    def on_order_assigned(self, order: Any) -> None:
        """Handle a newly assigned order (called by ``Order.assign_to``).

        An idle rider transitions to picking up (1). The acceptance is logged
        with event "accepted_order".

        Args:
            order: The order that was just appended to ``self.orders``.
        """
        if self.state == IDLE:
            self.state = PICKING_UP
            self._route = []
            self._route_goal = None
        self.sync_order_status()
        self._log_event("accepted_order", order.id)

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Moves up to ``speed`` units along the planned street route. Arriving at
        the restaurant switches the state from picking up to delivering; arriving
        at the customer completes the order and switches the rider back to idle
        (or to picking up the next queued order).
        """
        order = self.active_order
        if order is None:
            if self.state != IDLE:
                self.state = IDLE
            self._route = []
            self._route_goal = None
            self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            self.sync_order_status()

        if not order.path:
            order.path.append(self.position)

        target = self._target_for(order)
        if self.position == target:
            self._on_arrival(order)
            return

        if self._route_goal != target:
            self._route = PathPlanner.plan(self.position, target)
            self._route_goal = target
            self.special_case = PathPlanner.is_straight(self.position, target)

        self._travel(self.speed)
        order.path.append(self.position)

        if self.position == target:
            self._on_arrival(order)

    def _travel(self, budget: int) -> None:
        """Consume ``budget`` units of movement along the planned route."""
        while budget > 0 and self._route:
            wx, wy = self._route[0]
            dx = wx - self.x
            dy = wy - self.y
            dist = abs(dx) + abs(dy)
            step = min(budget, dist)
            if dx != 0:
                self.x += step if dx > 0 else -step
            else:
                self.y += step if dy > 0 else -step
            self.distance_travelled += step
            budget -= step
            if (self.x, self.y) == (wx, wy):
                self._route.pop(0)

    def _on_arrival(self, order: Any) -> None:
        """Handle reaching the current target (restaurant or customer)."""
        time = globalvar.get_value("time", 0)
        self._route = []
        self._route_goal = None

        if self.state == PICKING_UP:
            order.picked_up_time = time
            self.state = DELIVERING
            self.sync_order_status()
            self._log_event("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(time)
            self.orders.remove(order)
            self.state = PICKING_UP if self.orders else IDLE
            self.sync_order_status()
            history = globalvar.get_value("order_history")
            if history is None:
                history = []
                globalvar.set_value("order_history", history)
            history.append(order)
            self._log_event("delivered_to_customer", order.id)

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
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": self.log[-100:],
        }
