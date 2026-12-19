"""Rider model: state machine, movement and delivery bookkeeping.

State machine:
    IDLE (0)        -> PICKING_UP (1)   when an order is assigned and started
    PICKING_UP (1)  -> DELIVERING (2)   on arrival at the restaurant
    DELIVERING (2)  -> PICKING_UP (1)   on completing a delivery (PRD §2.2);
                                        the rider waits in this state until
                                        the next order is assigned
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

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

# Initial position: a road point (x = 400 street), not a restaurant/customer
# location, since riders are initialised on a road (PRD §2.1).
SPAWN_X = 400
SPAWN_Y = 450
DEFAULT_SPEED = 10  # units per tick

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"
AWAITING_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED)
ACTIVE_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED, STATUS_PICKED_UP)


def _current_tick() -> int:
    """Return the simulated time stored in the global variables."""
    return int(globalvar.get_value("tick", 0))


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: IDLE (0), PICKING_UP (1) or DELIVERING (2).
        orders: All orders ever assigned (completed ones are kept as history).
        special_case: True while travelling straight to a target.
        log: List of dict entries with keys "event" and "order_id" (plus
            "tick", "x", "y", "state") describing key moments.
        distance_travelled: Total units moved.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on the road at (400, 450).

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
        self._route: List[Tuple[int, int]] = []
        self._leg_active = False
        self._record("spawn", None)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name})")

    @property
    def location(self) -> Tuple[int, int]:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Alias of ``location``."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def route(self) -> List[Tuple[int, int]]:
        """A copy of the remaining waypoints."""
        return list(self._route)

    def active_orders(self) -> List[Any]:
        """Return orders that are pending, assigned or in progress."""
        return [o for o in self.orders if o.status in ACTIVE_STATUSES]

    def has_active_orders(self) -> bool:
        """Return True if the rider has at least one unfinished order."""
        return bool(self.active_orders())

    def _first_with_status(self, statuses: Tuple[str, ...]) -> Optional[Any]:
        """Return the earliest order in the rider's list with a status in ``statuses``."""
        for order in self.orders:
            if order.status in statuses:
                return order
        return None

    def _first_awaiting(self) -> Optional[Any]:
        """Return the earliest order waiting for pickup."""
        return self._first_with_status(AWAITING_STATUSES)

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

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute a street route from the current position to ``target``."""
        self._route = PathPlanner.build_route((self.x, self.y), target)
        self.special_case = PathPlanner.is_straight_approach((self.x, self.y), target)

    def _start_pickup(self, order: Any) -> None:
        """Begin the pickup leg for ``order``."""
        self._set_state(PICKING_UP)
        self._leg_active = True
        order.mark_accepted(_current_tick())
        self._record("accepted_order", order.id)
        self._plan_to(order.res_pos)

    def _wait_for_order(self) -> None:
        """Enter the picking-up state with no active leg (waiting for orders)."""
        self._set_state(PICKING_UP)
        self._leg_active = False
        self._route = []
        self.special_case = False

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
            pending = self._first_awaiting()
            if pending is None:
                return
            self._start_pickup(pending)

        if self.state == PICKING_UP:
            if not self._leg_active:
                pending = self._first_awaiting()
                if pending is None:
                    return  # waiting for the next order
                self._start_pickup(pending)
            order = self._first_awaiting()
            if order is None:
                self._wait_for_order()
                return
            self._advance()
            if not self._route:
                order.mark_picked_up(tick)
                self._set_state(DELIVERING)
                self._leg_active = False
                self._record("arrived_at_merchant", order.id)
                self._plan_to(order.cus_pos)

        elif self.state == DELIVERING:
            order = self._first_with_status((STATUS_PICKED_UP,))
            if order is None:
                logger.error("Rider %s is delivering without a picked-up order",
                             self.rider_id)
                self._wait_for_order()
                return
            self._advance()
            if not self._route:
                order.mark_completed(tick)
                self._record("delivered_to_customer", order.id)
                next_order = self._first_awaiting()
                if next_order is not None:
                    self._start_pickup(next_order)
                else:
                    self._wait_for_order()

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
