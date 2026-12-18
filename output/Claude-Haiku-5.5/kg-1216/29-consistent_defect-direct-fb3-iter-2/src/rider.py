"""Rider model: state machine, movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class Coords(tuple):
    """An (x, y) tuple that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that serves orders along the street grid.

    State values:
        0 = idle, 1 = picking up (heading to restaurant),
        2 = delivering (heading to customer).

    Events written to ``log``:
        "spawn", "accepted_order", "arrived_at_merchant",
        "delivered_to_customer".
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    START_POSITION: Point = (400, 400)
    # Initial speed attribute from the recruitment rules (section 2.1).
    DEFAULT_SPEED = 10
    # Fixed movement speed while travelling (section 2.2).
    MOVE_SPEED = 20
    MAX_WAIT_TICKS = 2

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position in idle state.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = self.START_POSITION
        self.speed = int(globalvar.get_value("rider_speed",
                                             self.DEFAULT_SPEED))
        self.state = self.IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.wait_ticks = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def position(self) -> Coords:
        """Current (x, y) position."""
        return Coords((self.x, self.y))

    @property
    def location(self) -> Coords:
        """Alias of ``position``."""
        return Coords((self.x, self.y))

    @property
    def pos(self) -> Coords:
        """Alias of ``position``."""
        return Coords((self.x, self.y))

    @property
    def coordinates(self) -> Coords:
        """Alias of ``position``."""
        return Coords((self.x, self.y))

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return self.STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Any]:
        """Return orders that are assigned but not yet completed."""
        return [order for order in self.orders
                if order.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def target_for(self, order: Any) -> Optional[Point]:
        """Return the point the rider is heading to for ``order``."""
        if self.state == self.PICKING_UP:
            return order.res_pos
        if self.state == self.DELIVERING:
            return order.cus_pos
        return None

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def sync_state(self) -> None:
        """Align the rider state with its order list.

        Idle with an active order → picking up (logs "accepted_order").
        No active order → idle.
        """
        order = self.current_order()
        if order is None:
            if self.state != self.IDLE:
                self.state = self.IDLE
                self.special_case = False
            return
        if self.state == self.IDLE:
            self.state = self.PICKING_UP
            self.special_case = False
            order.status = "picking_up"
            self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order: Any) -> None:
        """Handle arrival at the restaurant: picking up → delivering."""
        self.state = self.DELIVERING
        order.status = "delivering"
        order.pickup_time = int(globalvar.get_value("tick", 0))
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order: Any) -> None:
        """Handle arrival at the customer: complete the order.

        After completion the rider becomes idle, or starts the next
        pending order if one remains.
        """
        order.complete(int(globalvar.get_value("tick", 0)))
        self._record("delivered_to_customer", order.id)
        self.state = self.IDLE
        self.special_case = False
        self.sync_state()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _is_blocked(self, pos: Point, target: Point) -> bool:
        """Return True if another idle rider occupies ``pos``.

        Stationary (idle) riders block intersections, except the target
        itself, which is always reachable.
        """
        if pos == target:
            return False
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if other.state == self.IDLE and (other.x, other.y) == tuple(pos):
                return True
        return False

    def _advance_towards(self, target: Point) -> int:
        """Move one tick towards ``target`` with conflict avoidance.

        If the next position is occupied by a stationary rider, the rider
        waits up to ``MAX_WAIT_TICKS`` ticks; after that it proceeds anyway
        so that the system cannot deadlock.

        Returns:
            Distance moved this tick.
        """
        nx, ny, special, moved = self._planner.next_position(
            self.x, self.y, target[0], target[1], self.MOVE_SPEED)
        if (moved and self._is_blocked((nx, ny), target)
                and self.wait_ticks < self.MAX_WAIT_TICKS):
            self.wait_ticks += 1
            return 0
        self.wait_ticks = 0
        self.x, self.y = nx, ny
        self.special_case = special
        return moved

    def move(self) -> int:
        """Advance the rider by one tick.

        Performs any pending state transition first, then moves towards
        the current target and records arrival events.

        Returns:
            Distance moved during this tick.
        """
        self.sync_state()
        order = self.current_order()
        if order is None:
            return 0

        if self.state == self.PICKING_UP:
            moved = self._advance_towards(order.res_pos)
            if (self.x, self.y) == tuple(order.res_pos):
                self._arrive_at_merchant(order)
        elif self.state == self.DELIVERING:
            moved = self._advance_towards(order.cus_pos)
            if (self.x, self.y) == tuple(order.cus_pos):
                self._deliver(order)
        else:
            return 0

        order.travelled += moved
        return moved

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": int(globalvar.get_value("tick", 0)),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d: %s (order=%s) at (%d, %d)",
                    self.rider_id, event, order_id, self.x, self.y)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
