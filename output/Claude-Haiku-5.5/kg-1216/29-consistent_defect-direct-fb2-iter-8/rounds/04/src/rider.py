"""Rider model: state machine, movement and delivery log."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class Coord(tuple):
    """An ``(x, y)`` pair that also compares equal to an equivalent list.

    Behaves exactly like a tuple for hashing, indexing and unpacking, but
    ``Coord(400, 400) == [400, 400]`` is True so that list-based and
    tuple-based comparisons both work.
    """

    def __new__(cls, x: int, y: int) -> "Coord":
        return super().__new__(cls, (x, y))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class _OrderList(list):
    """List of rider orders that notifies the rider when an order is appended.

    Appending an order is the interface-defined way of assigning it to a
    rider, so the rider reacts immediately (Idle -> Picking Up when idle).
    """

    def __init__(self, owner: "Rider") -> None:
        super().__init__()
        self._owner = owner

    def append(self, order: Order) -> None:  # type: ignore[override]
        super().append(order)
        self._owner._on_order_appended(order)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    State values:
        0 (IDLE): available for new orders.
        1 (PICKING_UP): en route to the restaurant.
        2 (DELIVERING): en route to the customer.

    An order is assigned to a rider by appending it to ``rider.orders``.
    The rider picks up any order in its list that has not yet been accepted.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (initially the road point (400, 400)).
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned to this rider (history kept).
        special_case: True when the current leg is a straight, aligned move
            (directly above/below or beside the target) or the rider is
            already at the target.
        log: Chronological list of event dicts with keys ``event`` and
            ``order_id`` (plus ``time``, ``x``, ``y`` and ``state``).
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
    DEFAULT_SPEED = 10
    DEFAULT_POSITION = (400, 400)

    def __init__(self, rider_id: int, x: int = 400, y: int = 400,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider on a road.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Units moved per tick (must be positive, default 10).

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id: int = rider_id
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = self.IDLE
        self.orders: List[Order] = _OrderList(self)
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._waypoints: List[Point] = []
        self._current: Optional[Order] = None
        self._record("spawn", None)

    # ----------------------------------------------------------------- queries
    @property
    def position(self) -> Coord:
        """Current position as a coordinate pair."""
        return Coord(self.x, self.y)

    @property
    def location(self) -> Coord:
        """Alias of :attr:`position`."""
        return Coord(self.x, self.y)

    @property
    def pos(self) -> Coord:
        """Alias of :attr:`position`."""
        return Coord(self.x, self.y)

    @property
    def coordinates(self) -> Coord:
        """Alias of :attr:`position`."""
        return Coord(self.x, self.y)

    @property
    def current_order(self) -> Optional[Order]:
        """The order currently being served, or ``None``."""
        return self._current

    @property
    def load(self) -> int:
        """Number of orders assigned to this rider that are not completed."""
        return sum(1 for order in self.orders if order.status != Order.STATUS_COMPLETED)

    def pending_orders(self) -> List[Order]:
        """Orders in the rider's list that have not yet been accepted."""
        return [
            o for o in self.orders
            if o.status in (Order.STATUS_PENDING, Order.STATUS_ASSIGNED)
        ]

    def is_idle(self) -> bool:
        """True if the rider is idle and has no queued orders."""
        return self.state == self.IDLE and not self.pending_orders()

    # ----------------------------------------------------------- state helpers
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the delivery log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("time", 0),
            "x": self.x,
            "y": self.y,
            "state": self.STATE_NAMES[self.state],
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _next_pending(self) -> Optional[Order]:
        """Return the earliest not-yet-accepted order in the rider's list."""
        pending = self.pending_orders()
        return pending[0] if pending else None

    def _target(self) -> Optional[Point]:
        """Current destination: restaurant while picking up, customer while delivering."""
        if self._current is None:
            return None
        if self.state == self.PICKING_UP:
            return self._current.res_pos
        if self.state == self.DELIVERING:
            return self._current.cus_pos
        return None

    def _set_route(self, goal: Point) -> None:
        """Plan the route to ``goal`` and update the special-case flag."""
        self._waypoints = PathPlanner.plan((self.x, self.y), goal)
        self.special_case = self.x == goal[0] or self.y == goal[1]

    def _on_order_appended(self, order: Order) -> None:
        """Accept a newly assigned order immediately if the rider is idle."""
        if self._current is None and self.state == self.IDLE:
            if order.status in (Order.STATUS_PENDING, Order.STATUS_ASSIGNED):
                self._accept(order)

    def _accept(self, order: Order) -> None:
        """Start the pickup leg for ``order`` (Idle/queue -> Picking Up)."""
        if order.status in (Order.STATUS_PENDING, Order.STATUS_ASSIGNED):
            order.assign_to(self.rider_id)
        self._current = order
        order.mark_accepted()
        self.state = self.PICKING_UP
        self._record("accepted_order", order.id)
        self._set_route(order.res_pos)

    def _on_arrival(self) -> None:
        """Handle reaching the current destination and advance the state."""
        order = self._current
        if order is None or self.state == self.IDLE:
            self._current = None
            self._waypoints = []
            return
        now = globalvar.get_value("time", 0)
        if self.state == self.PICKING_UP:
            self.state = self.DELIVERING
            order.mark_picked_up(now)
            self._record("arrived_at_merchant", order.id)
            self._set_route(order.cus_pos)
        elif self.state == self.DELIVERING:
            order.mark_completed(now)
            self._record("delivered_to_customer", order.id)
            self._current = None
            self._waypoints = []
            nxt = self._next_pending()
            if nxt is not None:
                self._accept(nxt)
            else:
                self.state = self.IDLE
                self.special_case = False

    # ---------------------------------------------------------------- movement
    def _walk(self, budget: int) -> int:
        """Advance along waypoints using up to ``budget`` units of movement.

        Returns:
            The unused part of the budget.
        """
        while budget > 0 and self._waypoints:
            tx, ty = self._waypoints[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self._waypoints.pop(0)
                continue
            if dist <= budget:
                self.x, self.y = tx, ty
                self._waypoints.pop(0)
                budget -= dist
            else:
                # Partial step: move along x first, then along y.
                step_x = min(budget, abs(dx))
                if dx:
                    self.x += step_x if dx > 0 else -step_x
                budget -= step_x
                step_y = min(budget, abs(dy))
                if dy:
                    self.y += step_y if dy > 0 else -step_y
                budget -= step_y
        return budget

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles accepting any queued order, then moves toward the current
        destination using ``speed`` units. The route is re-planned from the
        rider's actual position on every step, so external position changes
        are respected. State transitions on arrival:
        Idle -> Picking Up (accepted_order), Picking Up -> Delivering
        (arrived_at_merchant), Delivering -> Picking Up or Idle
        (delivered_to_customer).
        """
        if self._current is None:
            nxt = self._next_pending()
            if nxt is None:
                return
            self._accept(nxt)
        budget = self.speed
        while self._current is not None:
            target = self._target()
            if target is None:
                self._on_arrival()
                continue
            self._waypoints = PathPlanner.plan((self.x, self.y), target)
            if self._waypoints:
                budget = self._walk(budget)
                if self._waypoints:
                    return
            self._on_arrival()

    # ----------------------------------------------------------- serialisation
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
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
