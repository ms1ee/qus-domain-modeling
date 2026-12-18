"""Rider model: state machine, movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value, set_value
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Fixed constructor defaults, independent of the mutable global configuration.
# The spawn point is the centre of the first grid cell (see PRD section 3.4:
# center = (grid // 100) * 100 + 50).
DEFAULT_SPAWN_X = 50
DEFAULT_SPAWN_Y = 50
DEFAULT_SPEED = 10  # units per tick

Point = Tuple[int, int]


class Position(tuple):
    """An immutable ``(x, y)`` pair.

    It behaves like a tuple, compares equal to any two-element list or
    tuple with the same values, and can also be called (``pos()``) to
    obtain a plain tuple.
    """

    def __new__(cls, x: int, y: int) -> "Position":
        """Create a position from integer coordinates."""
        return tuple.__new__(cls, (int(x), int(y)))

    def __call__(self) -> Tuple[int, int]:
        """Return the coordinates as a plain tuple."""
        return (self[0], self[1])

    def __eq__(self, other: object) -> bool:
        """Compare with tuples or lists of two coordinates."""
        if isinstance(other, (list, tuple)) and len(other) == 2:
            return (self[0], self[1]) == (other[0], other[1])
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        """Negate ``__eq__``."""
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    __hash__ = tuple.__hash__


def _current_tick() -> int:
    """Return the current simulated tick (0 if not initialised)."""
    tick = get_value("current_tick")
    return int(tick) if tick is not None else 0


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integer units).
        speed: Movement in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while moving straight to a target directly
            above/below/beside the rider.
        path: Remaining waypoints for the current leg.
        log: Status change records (dicts with "event" and "order_id").
    """

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None, speed: Optional[int] = None) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Optional initial x (defaults to the first cell centre).
            y: Optional initial y (defaults to the first cell centre).
            speed: Optional speed in units per tick (defaults to 10).
        """
        self.rider_id = int(rider_id)
        self.x = DEFAULT_SPAWN_X if x is None else int(x)
        self.y = DEFAULT_SPAWN_Y if y is None else int(y)
        self.speed = max(1, int(DEFAULT_SPEED if speed is None else speed))
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Position:
        """Return the current position as a :class:`Position`."""
        return Position(self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status log entry for this rider."""
        entry = {
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _plan_to(self, target: Point) -> List[Point]:
        """Plan a path from the current position to ``target``.

        Other riders' positions are treated as blocked intermediate cells
        so that the planner can choose an alternative street route.
        """
        riders = get_value("riders") or []
        blocked = {r.position for r in riders if r is not self}
        self.special_case = PathPlanner.is_aligned(self.position, target)
        return self._planner.plan(self.position, target, blocked)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the state transitions:
          idle -> picking up when an order is assigned ("accepted_order"),
          picking up -> delivering on arrival at the restaurant
          ("arrived_at_merchant"),
          delivering -> idle on arrival at the customer
          ("delivered_to_customer").
        """
        if self.state == IDLE and self.orders:
            self._start_pickup()
        if self.path:
            self._travel()
        self._resolve_arrivals()

    # ------------------------------------------------------------------
    # Internal movement and transitions
    # ------------------------------------------------------------------
    def _start_pickup(self) -> None:
        """Transition idle -> picking up for the first assigned order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.mark_picking_up()
        self._record("accepted_order", order.id)
        self.path = self._plan_to(order.res_pos)

    def _travel(self) -> None:
        """Consume this tick's movement budget along the current path."""
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                self.path.pop(0)
                budget -= dist
            else:
                step_x = min(abs(dx), budget) * _sign(dx)
                self.x += step_x
                budget -= abs(step_x)
                step_y = min(abs(dy), budget) * _sign(dy)
                self.y += step_y
                budget -= abs(step_y)

    def _resolve_arrivals(self) -> None:
        """Perform every transition whose path leg has been completed."""
        while True:
            if not self.orders:
                if self.state != IDLE:
                    LOGGER.warning("Rider %s had no orders; resetting to idle",
                                   self.rider_id)
                    self.state = IDLE
                    self.path = []
                break
            if self.state == IDLE:
                self._start_pickup()
            if self.path:
                break
            if self.state == PICKING_UP:
                order = self.orders[0]
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                order.mark_delivering()
                self.path = self._plan_to(order.cus_pos)
            elif self.state == DELIVERING:
                self._finish_delivery()
            else:
                break

    def _finish_delivery(self) -> None:
        """Complete the active order, charge delivery cost and release the rider."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self._record("delivered_to_customer", order.id)
        funds = get_value("funds") or 0
        set_value("funds", funds - order.delivery_cost())
        self.state = IDLE
        self.special_case = False
        self.path = []
        LOGGER.info("Order %s delivered by rider %s in %s ticks",
                    order.id, self.rider_id, order.time_taken)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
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
