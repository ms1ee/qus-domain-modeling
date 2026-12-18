"""Rider model: state transitions, grid movement and event logging."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED, Order, manhattan

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Initial rider speed per PRD section 2.1 (units/tick).
DEFAULT_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Point(tuple):
    """An ``(x, y)`` tuple that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


def _resolve_tick(tick: Optional[int]) -> int:
    """Return ``tick`` if given, otherwise the current global simulation tick."""
    if tick is not None:
        return int(tick)
    value = globalvar.get_value("currentTick")
    return int(value) if value is not None else 0


class _OrderList(list):
    """List of a rider's orders that accepts new orders immediately.

    Appending an order to the list triggers the owning rider to accept it
    (state Idle -> Picking Up and an ``accepted_order`` log entry).
    """

    def __init__(self, owner: "Rider") -> None:
        super().__init__()
        self._owner = owner

    def append(self, order: Order) -> None:  # type: ignore[override]
        super().append(order)
        self._owner.sync_orders()

    def extend(self, orders: Sequence[Order]) -> None:  # type: ignore[override]
        super().extend(orders)
        self._owner.sync_orders()


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement budget per tick (units/tick).
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned, including completed history.
        special_case: True when the rider moves straight up/down toward a
            target located directly above or below it.
        log: Chronological status-change records. Each entry is a dict with
            keys ``event``, ``order_id``, ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = SPAWN_X,
        y: int = SPAWN_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider on the road network and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (defaults to 400).
            y: Initial y coordinate (defaults to 400).
            speed: Units moved per tick (defaults to 10).
        """
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = speed
        self.state: int = IDLE
        self.orders: List[Order] = _OrderList(self)
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: set = set()
        self._record(EVENT_SPAWN, None, _resolve_tick(None))

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return Point((self.x, self.y))

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def coordinates(self) -> Tuple[int, int]:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def pos(self) -> Tuple[int, int]:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def status(self) -> int:
        """Alias of :attr:`state`."""
        return self.state

    def active_orders(self) -> List[Order]:
        """Return orders assigned to this rider that are not yet completed."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def current_order(self) -> Optional[Order]:
        """Return the active order currently being served (FIFO), or ``None``."""
        active = self.active_orders()
        return active[0] if active else None

    def is_available(self) -> bool:
        """True when the rider is idle and has no active orders."""
        return self.state == IDLE and not self.active_orders()

    def distance_to(self, point: Tuple[int, int]) -> int:
        """Return the Manhattan distance from the rider to ``point``."""
        return manhattan((self.x, self.y), point)

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def sync_orders(self, tick: Optional[int] = None) -> None:
        """Accept newly assigned orders and move an idle rider into pickup.

        Orders are assigned by appending them to ``self.orders``. This method
        records the ``accepted_order`` event for each order not yet logged and
        transitions Idle (0) to Picking Up (1).

        Args:
            tick: Tick used for the log entry; defaults to the global tick.
        """
        current = _resolve_tick(tick)
        for order in list(self.orders):
            if order.status == STATUS_COMPLETED or order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            self._record(EVENT_ACCEPTED, order.id, current)
            if self.state == IDLE:
                self.state = PICKING_UP

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self, tick: Optional[int] = None) -> None:
        """Advance the rider by one tick.

        Each tick the rider moves up to ``speed`` units toward its current
        target: the restaurant while Picking Up (1), the customer while
        Delivering (2). Reaching the restaurant switches the state to
        Delivering (2). Completing a delivery switches the state to Picking
        Up (1) if more orders remain, otherwise to Idle (0). At most one
        state transition happens per tick.

        Args:
            tick: Current simulation tick; defaults to the global tick.
        """
        current = _resolve_tick(tick)
        self.sync_orders(current)
        self.special_case = False

        order = self.current_order()
        if order is None:
            self.state = IDLE
            return

        if order.picked_up:
            self.state = DELIVERING
            target = order.cus_pos
        else:
            self.state = PICKING_UP
            target = order.res_pos

        self._move_toward(target, self.speed)
        if (self.x, self.y) != tuple(target):
            return

        if not order.picked_up:
            order.mark_picked_up()
            self.state = DELIVERING
            self._record(EVENT_ARRIVED, order.id, current)
        else:
            order.complete(current)
            self._record(EVENT_DELIVERED, order.id, current)
            self.state = PICKING_UP if self.current_order() is not None else IDLE

    def _move_toward(self, target: Tuple[int, int], budget: int) -> int:
        """Move along the street grid toward ``target`` using up to ``budget`` units.

        The path is x-first: the rider travels horizontally along its current
        street until the target x is reached, then vertically. Since every
        route endpoint lies on an intersection, each leg stays on a street.
        Vertical-only movement toward a target directly above or below sets
        ``special_case``.

        Args:
            target: Destination grid point.
            budget: Movement units available for this tick.

        Returns:
            Unused movement budget.
        """
        tx, ty = target
        self.special_case = self.x == tx and self.y != ty
        while budget > 0 and (self.x, self.y) != (tx, ty):
            if self.x != tx:
                step = min(budget, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            else:
                step = min(budget, abs(ty - self.y))
                self.y += step if ty > self.y else -step
            budget -= step
        return budget

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int], tick: int) -> None:
        """Append a status-change record to ``self.log``."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": tick,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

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
            "log": list(self.log),
        }
