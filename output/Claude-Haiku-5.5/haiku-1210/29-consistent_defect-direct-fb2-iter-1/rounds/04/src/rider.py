"""Rider model: street movement, state transitions and event logging."""

import logging
import math
from typing import Any, Dict, Iterable, List, Optional

import globalvar
from order_model import (
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
    Order,
    Point,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_IDLE = 0
RIDER_PICKING_UP = 1
RIDER_DELIVERING = 2

STATE_NAMES = {
    RIDER_IDLE: "idle",
    RIDER_PICKING_UP: "picking up",
    RIDER_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
# Grid centre of cell (400, 400): center = (grid // 100) * 100 + 50.
SPAWN_POSITION: Point = (450, 450)

_PLANNER = PathPlanner()


class Coord(tuple):
    """An ``(x, y)`` coordinate that also compares equal to 2-element lists."""

    def __new__(cls, x: int, y: int) -> "Coord":
        """Create a coordinate from integer ``x`` and ``y``."""
        return super().__new__(cls, (int(x), int(y)))

    @property
    def x(self) -> int:
        """The x coordinate."""
        return self[0]

    @property
    def y(self) -> int:
        """The y coordinate."""
        return self[1]

    def __eq__(self, other: object) -> bool:
        """Compare with tuples or lists of two numbers."""
        if isinstance(other, (tuple, list)) and len(other) == 2:
            return tuple(self) == tuple(other)
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        """Inverse of ``__eq__``."""
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    def __hash__(self) -> int:
        """Hash consistent with tuple hashing."""
        return tuple.__hash__(self)


class _OrderList(list):
    """List of rider orders; appending an order is an assignment.

    Appending an order to a rider assigns it to the rider and, if the rider is
    idle, starts the pickup (state change plus ``accepted_order`` log entry).
    """

    def __init__(self, rider: "Rider", items: Iterable[Order] = ()) -> None:
        """Create the list bound to ``rider``.

        Args:
            rider: Owning rider.
            items: Initial orders (no transition is triggered for them).
        """
        super().__init__(items)
        self._rider = rider

    def append(self, order: Order) -> None:
        """Append ``order`` and notify the rider."""
        super().append(order)
        self._rider._on_order_added(order)

    def extend(self, orders: Iterable[Order]) -> None:
        """Extend with ``orders`` and notify the rider for each one."""
        for order in orders:
            self.append(order)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders assigned to this rider, including completed ones.
        special_case: True while moving in a straight line along one street
            (the target is directly above/below or beside the rider).
        log: Status-change history; each entry is a dict with keys
            ``event``, ``order_id``, ``rider_id``, ``time``, ``x``, ``y``.
    """

    def __init__(self, rider_id: int, x: int = SPAWN_POSITION[0],
                 y: int = SPAWN_POSITION[1],
                 speed: int = DEFAULT_SPEED) -> None:
        """Create an idle rider and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default: grid centre 450).
            y: Initial y coordinate (default: grid centre 450).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = RIDER_IDLE
        self._orders: _OrderList = _OrderList(self)
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
        self._path_target: Optional[Point] = None
        self._record("spawn", None)

    @property
    def orders(self) -> _OrderList:
        """Orders assigned to this rider (appending assigns and starts pickup)."""
        return self._orders

    @orders.setter
    def orders(self, items: Iterable[Order]) -> None:
        """Replace the order list; each new order is treated as an assignment."""
        self._orders = _OrderList(self)
        for order in items:
            self._orders.append(order)

    @property
    def position(self) -> Coord:
        """Current ``(x, y)`` position."""
        return Coord(self.x, self.y)

    @property
    def location(self) -> Coord:
        """Current ``(x, y)`` location (alias of ``position``)."""
        return Coord(self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Order]:
        """Return assigned orders that are not yet completed."""
        return [o for o in self._orders if o.status != STATUS_COMPLETED]

    def current_order(self) -> Optional[Order]:
        """Return the order being served now (the first active order)."""
        for order in self._orders:
            if order.status != STATUS_COMPLETED:
                return order
        return None

    def is_idle(self) -> bool:
        """Return True when the rider has no active orders."""
        return self.current_order() is None

    def reset_route(self) -> None:
        """Discard any planned route."""
        self._path = []
        self._path_target = None
        self.special_case = False

    def move(self) -> None:
        """Advance the rider by one tick, handling state transitions.

        Idle riders with an assigned order start picking up. Riders reaching
        the restaurant switch to delivering; riders reaching the customer
        complete the order and either continue with the next queued order or
        return to idle.
        """
        order = self.current_order()
        if order is None:
            self.reset_route()
            self.state = RIDER_IDLE
            return
        if self.state == RIDER_IDLE:
            self._begin_order(order)
        target = self._target_for(order)
        self._advance_towards(target)
        if self.position == target:
            self._handle_arrival(order)

    def route_nodes(self, order: Order) -> List[Point]:
        """Return the planned route from the rider through restaurant and
        customer for ``order``.
        """
        return _PLANNER.plan_route([self.position, order.res_pos,
                                    order.cus_pos])

    def estimate_ticks(self, order: Order) -> int:
        """Estimate ticks needed to deliver ``order`` alone from here."""
        length = PathPlanner.route_length(self.route_nodes(order))
        if self.speed <= 0:
            return 0
        return math.ceil(length / self.speed)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self._orders],
            "log": self.log,
        }

    def _on_order_added(self, order: Order) -> None:
        """Assign ``order`` to this rider and start pickup if idle."""
        if order.rider_id is None:
            order.assign_to(self.rider_id)
        if self.state == RIDER_IDLE and self.current_order() is order:
            self._begin_order(order)

    def _now(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("time", 0))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.info("R%s %s order=%s at (%s,%s) t=%s", self.rider_id, event,
                    order_id, self.x, self.y, entry["time"])

    def _begin_order(self, order: Order) -> None:
        """Transition to picking up for ``order``."""
        self.state = RIDER_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id)

    def _target_for(self, order: Order) -> Point:
        """Return the destination for the rider's current phase.

        Picking up heads to the restaurant; delivering heads to the customer.
        """
        if self.state == RIDER_DELIVERING:
            return order.cus_pos
        return order.res_pos

    def _handle_arrival(self, order: Order) -> None:
        """Process arrival at the current target."""
        now = self._now()
        self.reset_route()
        if self.state == RIDER_PICKING_UP:
            self.state = RIDER_DELIVERING
            order.status = STATUS_DELIVERING
            order.pickup_time = now
            self._record("arrived_at_merchant", order.id)
            return
        order.status = STATUS_COMPLETED
        order.complete_time = now
        self._record("delivered_to_customer", order.id)
        nxt = self.current_order()
        if nxt is None:
            self.state = RIDER_IDLE
        else:
            self._begin_order(nxt)

    def _advance_towards(self, target: Point) -> None:
        """Move up to ``speed`` units along the street route to ``target``."""
        if self.position == target:
            self.reset_route()
            return
        if self._path_target != target or not self._path:
            self._replan(target)
        budget = self.speed
        while budget > 0 and self._path:
            nx, ny = self._path[0]
            dx = nx - self.x
            dy = ny - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = nx, ny
                self._path.pop(0)
                budget -= dist
            else:
                if dx != 0:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

    def _replan(self, target: Point) -> None:
        """Compute a fresh route to ``target``."""
        self._path = _PLANNER.plan(self.position, target)
        self._path_target = target
        self.special_case = (self.position != target and
                             (self.x == target[0] or self.y == target[1]))
