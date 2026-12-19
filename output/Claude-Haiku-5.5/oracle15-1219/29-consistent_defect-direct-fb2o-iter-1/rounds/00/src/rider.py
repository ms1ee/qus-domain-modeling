"""Rider model: state machine, movement and delivery bookkeeping.

State machine:
    IDLE (0) -> PICKING_UP (1)   when an order is assigned and started
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2) -> PICKING_UP (1) when the delivery is finished and another
                                     order is queued, otherwise -> IDLE (0)
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

SPAWN_X = 400
SPAWN_Y = 400
DEFAULT_SPEED = 20  # units per tick

STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKED_UP)


def _current_tick() -> int:
    """Return the simulated time stored in the global variables."""
    return int(globalvar.get_value("tick", 0))


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: IDLE, PICKING_UP or DELIVERING.
        orders: All orders ever assigned (completed ones are kept as history).
        special_case: True while travelling straight to a target.
        log: List of dict entries with keys "event" and "order_id" (plus
            "tick", "x", "y", "state") describing key moments.
        distance_travelled: Total units moved.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point (400, 400) in the idle state.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._route: List[tuple] = []
        self._record("spawn", None)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name})")

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def route(self) -> List[tuple]:
        """A copy of the remaining waypoints."""
        return list(self._route)

    def active_orders(self) -> List[Any]:
        """Return orders that are assigned or in progress."""
        return [o for o in self.orders if o.status in ACTIVE_STATUSES]

    def has_active_orders(self) -> bool:
        """Return True if the rider has at least one unfinished order."""
        return bool(self.active_orders())

    def _first_with_status(self, status: str) -> Optional[Any]:
        """Return the earliest order in the rider's list with ``status``."""
        for order in self.orders:
            if order.status == status:
                return order
        return None

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing a key moment."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state_name,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _set_state(self, new_state: int) -> None:
        """Change the state and log the transition."""
        if new_state != self.state:
            logger.info("Rider %s: %s -> %s", self.rider_id,
                        STATE_NAMES.get(self.state), STATE_NAMES.get(new_state))
        self.state = new_state

    def _plan_to(self, target: tuple) -> None:
        """Compute a street route from the current position to ``target``."""
        self._route = PathPlanner.build_route((self.x, self.y), target)
        self.special_case = PathPlanner.is_straight_approach((self.x, self.y), target)

    def _start_pickup(self, order: Any) -> None:
        """Begin the pickup leg for ``order``."""
        self._set_state(PICKING_UP)
        order.mark_accepted(_current_tick())
        self._record("accepted_order", order.id)
        self._plan_to(order.res_pos)

    def _advance(self) -> None:
        """Move up to ``speed`` units along the current route."""
        self.x, self.y, self._route, moved = PathPlanner.advance(
            self.x, self.y, self._route, self.speed)
        self.distance_travelled += moved

    def move(self) -> None:
        """Advance this rider by one tick.

        Performs the state transitions and writes the matching log entries:
        accepting an order, arriving at the restaurant, and delivering to the
        customer. Only one arrival transition happens per tick.
        """
        tick = _current_tick()

        if self.state == IDLE:
            pending = self._first_with_status(STATUS_ASSIGNED)
            if pending is None:
                return
            self._start_pickup(pending)

        if self.state == PICKING_UP:
            order = self._first_with_status(STATUS_ASSIGNED)
            if order is None:
                logger.error("Rider %s is picking up without an assigned order",
                             self.rider_id)
                self._set_state(IDLE)
                self._route = []
                return
            self._advance()
            if not self._route:
                order.mark_picked_up(tick)
                self._set_state(DELIVERING)
                self._record("arrived_at_merchant", order.id)
                self._plan_to(order.cus_pos)

        elif self.state == DELIVERING:
            order = self._first_with_status(STATUS_PICKED_UP)
            if order is None:
                logger.error("Rider %s is delivering without a picked-up order",
                             self.rider_id)
                self._set_state(IDLE)
                self._route = []
                return
            self._advance()
            if not self._route:
                order.mark_completed(tick)
                self._record("delivered_to_customer", order.id)
                next_order = self._first_with_status(STATUS_ASSIGNED)
                if next_order is not None:
                    self._start_pickup(next_order)
                else:
                    self._set_state(IDLE)
                    self._route = []
                    self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "orders": [o.id for o in self.orders],
            "log": list(self.log),
        }
