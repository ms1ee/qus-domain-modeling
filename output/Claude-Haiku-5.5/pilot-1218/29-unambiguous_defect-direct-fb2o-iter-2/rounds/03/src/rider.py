"""Rider model: state machine, movement along streets and event logging."""

import logging
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

try:
    from . import globalvar
    from .config import (
        RIDER_SPEED,
        STATE_IDLE,
        STATE_PICKING_UP,
        STATE_DELIVERING,
        STATE_NAMES,
        MAX_WAIT_TICKS,
        CELL_SIZE,
        CELL_HALF,
        GRID_SIZE,
    )
    from .path_planner import PathPlanner
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import (
        RIDER_SPEED,
        STATE_IDLE,
        STATE_PICKING_UP,
        STATE_DELIVERING,
        STATE_NAMES,
        MAX_WAIT_TICKS,
        CELL_SIZE,
        CELL_HALF,
        GRID_SIZE,
    )
    from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def spawn_point(rider_id: int) -> Point:
    """Return a deterministic, interior starting point on a road.

    Per the PRD, integer-hundred points are restaurant/customer sites and the
    remaining points are roads. A rider therefore starts strictly inside a
    grid cell, where neither coordinate is an integer hundred, and never on
    the outer boundary of the map. The start is an interior cell point
    ``(col * 100 + 50, row * 100 + 50)`` with col in 1..7.

    Args:
        rider_id: Rider identifier (1-based).

    Returns:
        A road point ``(x, y)`` strictly inside the map.
    """
    index = (rider_id - 1) % ((GRID_SIZE - 1) * GRID_SIZE)
    col = 1 + index % (GRID_SIZE - 1)
    row = index // (GRID_SIZE - 1)
    return col * CELL_SIZE + CELL_HALF, row * CELL_SIZE + CELL_HALF


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick (map units).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the head of the list is the active order.
        special_case: True while the rider yields to a conflicting rider.
        path: Remaining waypoints towards the current target.
        target: Current destination point, or None when idle.
        log: List of event dictionaries with keys including "event" and "order_id".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on a road.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = spawn_point(self.rider_id)
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.target: Optional[Point] = None
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current position as ``(x, y)``."""
        return self.x, self.y

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, or None.
        """
        entry = {
            "time": int(globalvar.get_value("tick", 0)),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def move(self, occupied: Optional[Iterable[Point]] = None) -> None:
        """Advance the rider by one tick.

        Handles idle → picking up → delivering → idle transitions, movement
        along the planned path and arrival events.

        Args:
            occupied: Positions currently held by other riders, used to avoid
                path conflicts. The rider waits up to ``MAX_WAIT_TICKS`` ticks
                before proceeding, which prevents deadlock.
        """
        blocked: Set[Point] = set(occupied) if occupied else set()

        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had no orders while busy; resetting", self.rider_id)
                self.reset()
            return

        if self.state == STATE_IDLE:
            self._begin_pickup()

        if self.path:
            self._advance(blocked)

        if not self.path:
            self._on_arrival()

    def _begin_pickup(self) -> None:
        """Start driving to the restaurant of the head order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        self.target = order.res_pos
        self.path = self._planner.plan(self.position, self.target)
        self.wait_ticks = 0
        order.start_pickup()
        self._record("accepted_order", order.id)

    def _on_arrival(self) -> None:
        """Handle reaching the current target and perform the state transition."""
        if not self.orders:
            self.reset()
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up(int(globalvar.get_value("tick", 0)))
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            self.target = order.cus_pos
            self.path = self._planner.plan(self.position, self.target)
            self.wait_ticks = 0
        elif self.state == STATE_DELIVERING:
            order.complete(int(globalvar.get_value("tick", 0)))
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            self.reset()

    def _advance(self, blocked: Set[Point]) -> None:
        """Move along the path by up to ``speed`` units, following streets.

        Args:
            blocked: Positions occupied by other riders.
        """
        budget = self.speed
        moved = False
        while budget > 0 and self.path:
            next_x, next_y = self.path[0]
            if (next_x, next_y) in blocked and self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                self.special_case = True
                return
            self.wait_ticks = 0

            dx = next_x - self.x
            dy = next_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = next_x, next_y
                self.path.pop(0)
                budget -= distance
            else:
                if dx:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0
            moved = True

        if moved:
            self.special_case = False

    def reset(self) -> None:
        """Return the rider to the idle state and clear movement data."""
        self.state = STATE_IDLE
        self.path = []
        self.target = None
        self.special_case = False
        self.wait_ticks = 0

    def status_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "target": list(self.target) if self.target else None,
            "order_ids": [order.id for order in self.orders],
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], order_lookup: Dict[int, Any]) -> "Rider":
        """Rebuild a rider from serialised data.

        Args:
            data: Dictionary produced by ``to_dict``.
            order_lookup: Mapping of order id to Order instance.

        Returns:
            The restored Rider.
        """
        rider = cls(int(data["rider_id"]))
        rider.x = int(data["x"])
        rider.y = int(data["y"])
        rider.speed = int(data["speed"])
        rider.state = int(data["state"])
        rider.special_case = bool(data.get("special_case", False))
        rider.orders = [order_lookup[i] for i in data.get("order_ids", []) if i in order_lookup]
        rider.log = list(data.get("log", []))
        target = data.get("target")
        rider.target = tuple(target) if target else None
        if rider.state != STATE_IDLE and rider.target is not None:
            rider.path = rider._planner.plan(rider.position, rider.target)
        return rider
