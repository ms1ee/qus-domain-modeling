"""Rider model: movement along streets, state transitions and event logging.

Rider states:
    0 (IDLE): no active order.
    1 (PICKING_UP): en route to the restaurant of the current order.
    2 (DELIVERING): en route to the customer of the current order.

An order is assigned to a rider by appending it to ``rider.orders``.  If the
rider is free, the order is accepted immediately (idle -> picking up).
Otherwise it waits in the queue and is accepted once the current order is
delivered.  ``move()`` advances the simulated clock by one tick and then
performs one step of rider behaviour.
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from order_model import Order
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

_PLANNER = PathPlanner()


class _Position(tuple):
    """An ``(x, y)`` tuple that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class _OrderList(list):
    """Order list that starts working on an order as soon as it is assigned."""

    def __init__(self, owner: "Rider") -> None:
        super().__init__()
        self._owner = owner

    def append(self, order: Order) -> None:  # type: ignore[override]
        """Append ``order`` and let the owning rider accept it if free."""
        super().append(order)
        self._owner._on_order_assigned(order)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (always on a street).
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (completed ones are
            kept as delivery history).
        special_case: True when the current leg is a straight-line movement.
        log: Chronological list of event dictionaries.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
    DEFAULT_SPEED = 10
    START_POSITION: Point = (400, 400)

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the start position and log a spawn event.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = self.START_POSITION
        self.speed = self.DEFAULT_SPEED
        self.state = self.IDLE
        self.orders: List[Order] = _OrderList(self)
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._route: List[Point] = []
        self._current: Optional[Order] = None
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Position accessors (several equivalent names)
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> _Position:
        """Current ``(x, y)`` position."""
        return _Position((self.x, self.y))

    @property
    def location(self) -> _Position:
        """Alias of ``position``."""
        return _Position((self.x, self.y))

    @property
    def pos(self) -> _Position:
        """Alias of ``position``."""
        return _Position((self.x, self.y))

    @property
    def loc(self) -> _Position:
        """Alias of ``position``."""
        return _Position((self.x, self.y))

    @property
    def coords(self) -> _Position:
        """Alias of ``position``."""
        return _Position((self.x, self.y))

    @property
    def coordinates(self) -> _Position:
        """Alias of ``position``."""
        return _Position((self.x, self.y))

    def get_position(self) -> _Position:
        """Return the current ``(x, y)`` position."""
        return self.position

    def get_location(self) -> _Position:
        """Return the current ``(x, y)`` location."""
        return self.position

    @property
    def status(self) -> int:
        """Alias of ``state``."""
        return self.state

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return self.STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been completed."""
        return [order for order in self.orders if order.status != Order.COMPLETED]

    def pending_orders(self) -> List[Order]:
        """Return orders assigned to this rider but not yet accepted."""
        return [
            order
            for order in self.orders
            if order.status in (Order.PENDING, Order.ASSIGNED)
        ]

    def is_idle(self) -> bool:
        """True if the rider is in the idle state with no active orders."""
        return self.state == self.IDLE and not self.active_orders()

    def remaining_route(self) -> List[Point]:
        """Return a copy of the remaining waypoints of the current leg."""
        return list(self._route)

    def eta_ticks(self) -> int:
        """Estimate ticks needed to finish the remaining planned route."""
        total = 0
        current = (self.x, self.y)
        for point in self._route:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        if self.speed <= 0:
            return 0
        return -(-total // self.speed)

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the simulated clock by one tick and step the rider.

        Handles order acceptance (idle -> picking up), movement along the
        planned route, arrival at the restaurant (picking up -> delivering)
        and delivery to the customer (delivering -> picking up for the next
        order, or idle).
        """
        globalvar.set_value("tick", self._current_tick() + 1)
        self.step()

    def step(self) -> None:
        """Perform one tick of rider behaviour without advancing the clock.

        Used by ``move()`` and by ``SystemManager`` (which advances the clock
        once for all riders).
        """
        if self._current is None:
            next_order = self._next_pending()
            if next_order is None:
                self.state = self.IDLE
                return
            self._accept(next_order)

        self._advance()
        if not self._route:
            self._on_arrival()

    def reset_to_idle(self) -> None:
        """Clear the current order and route; used for error recovery."""
        self._current = None
        self._route = []
        self.state = self.IDLE
        self.special_case = False

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _on_order_assigned(self, order: Order) -> None:
        """Accept a newly assigned order immediately if the rider is free."""
        if self._current is None and order.status in (Order.PENDING, Order.ASSIGNED):
            self._accept(order)

    def _next_pending(self) -> Optional[Order]:
        """Return the earliest assigned order that has not been accepted."""
        pending = self.pending_orders()
        return pending[0] if pending else None

    def _current_tick(self) -> int:
        """Return the current global simulation tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order ID, or None for spawn events.
        """
        tick = self._current_tick()
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": tick,
            "time": tick,
            "x": self.x,
            "y": self.y,
            "location": (self.x, self.y),
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug(
            "Rider %d %s order=%s at (%d, %d)",
            self.rider_id,
            event,
            order_id,
            self.x,
            self.y,
        )

    def _accept(self, order: Order) -> None:
        """Start working on ``order``: plan the route to the restaurant."""
        self._current = order
        if order.rider_id is None:
            order.rider_id = self.rider_id
        order.mark_picking_up()
        self.state = self.PICKING_UP
        self._route, self.special_case = _PLANNER.plan((self.x, self.y), order.res_pos)
        self._record("accepted_order", order.id)

    def _on_arrival(self) -> None:
        """Handle arrival at the current route target."""
        order = self._current
        if order is None:
            return
        tick = self._current_tick()
        if order.status == Order.PICKING_UP:
            order.mark_delivering(tick)
            self.state = self.DELIVERING
            self._route, self.special_case = _PLANNER.plan((self.x, self.y), order.cus_pos)
            self._record("arrived_at_merchant", order.id)
        elif order.status == Order.DELIVERING:
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            self._current = None
            next_order = self._next_pending()
            if next_order is not None:
                self._accept(next_order)
            else:
                self.state = self.IDLE
                self.special_case = False

    def _advance(self) -> None:
        """Move along the planned route by up to ``speed`` units."""
        budget = self.speed
        while budget > 0 and self._route:
            target_x, target_y = self._route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            if dx == 0 and dy == 0:
                self._route.pop(0)
                continue
            if dx != 0 and dy != 0:
                # Guard: planner emits axis-aligned legs only; insert a corner if violated.
                self._route.insert(0, (target_x, self.y))
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x = self.x + (step if dx > 0 else -step)
            else:
                step = min(budget, abs(dy))
                self.y = self.y + (step if dy > 0 else -step)
            budget -= step
            if (self.x, self.y) == (target_x, target_y):
                self._route.pop(0)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
