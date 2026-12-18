"""Rider model: state machine, movement and event log.

Rider state transitions:

* Idle (0) -> Picking up (1): when the first queued order is accepted.
* Picking up (1) -> Delivering (2): on arrival at the restaurant.
* Delivering (2) -> Idle (0): on delivery to the customer.

Every transition and the order acceptance is appended to :attr:`Rider.log`.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import CONFIG
from grid import to_cell_center
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "Idle", PICKING_UP: "Picking up", DELIVERING: "Delivering"}

# Riders are spawned at the centre of the middle grid cell of the 8x8 map.
SPAWN_X = to_cell_center(400)
SPAWN_Y = to_cell_center(400)

_planner = PathPlanner()


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier (positive integer).
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the one being executed.
        special_case: Flag set when the current route needs special handling
            (target directly above/below or the rider is inside a block).
        path: Remaining waypoints of the current leg.
        log: Status change records (dicts with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y``, ``state``, ``rider_id``).
        total_distance: Total distance travelled by this rider.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the centre of the middle grid cell (450, 450).

        Args:
            rider_id: Unique positive identifier.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if (not isinstance(rider_id, int) or isinstance(rider_id, bool)
                or rider_id <= 0):
            raise ValueError("rider_id must be a positive integer.")
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = int(CONFIG["rider_speed"])
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self.total_distance = 0.0
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def current_order(self) -> Optional[Any]:
        """The order currently being executed, or None."""
        return self.orders[0] if self.orders else None

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance, movement along the planned path, arrival
        at the restaurant and delivery to the customer.
        """
        tick = _current_tick()
        if self.state == IDLE and self.orders:
            self._accept_order(self.orders[0], tick)
        if self.path:
            self._advance(tick)
        self._check_arrival(tick)
        self._check_consistency()

    def repair(self) -> None:
        """Restore a consistent state after an unexpected error.

        Orders are kept; the path is recomputed for the current leg.
        """
        if not self.orders:
            self.state = IDLE
            self.path = []
            return
        if self.state == IDLE:
            self.state = PICKING_UP
        order = self.orders[0]
        target = order.cus_pos if self.state == DELIVERING else order.res_pos
        if self.state == PICKING_UP:
            order.status = STATUS_PICKING_UP
        else:
            order.status = STATUS_DELIVERING
        self._plan_to(target)
        logger.warning("Rider %d repaired to state %d", self.rider_id,
                       self.state)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
            "log": list(self.log),
        }

    def _accept_order(self, order: Any, tick: int) -> None:
        """Transition Idle -> Picking up for ``order``."""
        self.state = PICKING_UP
        order.status = STATUS_PICKING_UP
        self._plan_to(order.res_pos)
        self._record("accepted_order", order.id, tick)

    def _check_arrival(self, tick: int) -> None:
        """Process arrivals at the end of the current leg."""
        while not self.path and self.orders and self.state != IDLE:
            order = self.orders[0]
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.status = STATUS_DELIVERING
                self._plan_to(order.cus_pos)
                self._record("arrived_at_merchant", order.id, tick)
            else:
                self.orders.pop(0)
                order.mark_completed(tick)
                self.state = IDLE
                self._record("delivered_to_customer", order.id, tick)
                break

    def _check_consistency(self) -> None:
        """Repair an inconsistent state (non-idle rider without orders)."""
        if self.state != IDLE and not self.orders:
            logger.warning("Rider %d had state %d without orders; resetting",
                           self.rider_id, self.state)
            self.state = IDLE
            self.path = []

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute the path from the current position to ``target``."""
        self.special_case = _planner.is_special_case(self.position, target)
        self.path = _planner.plan(self.position, target)

    def _advance(self, tick: int) -> None:
        """Move up to ``speed`` units along the planned path."""
        remaining = self.speed
        moved = 0
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = tx, ty
                self.path.pop(0)
                remaining -= dist
                moved += dist
            else:
                if dx:
                    self.x += remaining if dx > 0 else -remaining
                else:
                    self.y += remaining if dy > 0 else -remaining
                moved += remaining
                remaining = 0
        if moved:
            self.total_distance += moved
            if self.orders:
                self.orders[0].distance += moved

    def _record(self, event: str, order_id: Optional[int],
                tick: Optional[int] = None) -> None:
        """Append a status change record to the rider log."""
        if tick is None:
            tick = _current_tick()
        entry = {
            "event": event,
            "order_id": order_id,
            "time": tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d %s order=%s tick=%d", self.rider_id, event,
                    order_id, tick)
