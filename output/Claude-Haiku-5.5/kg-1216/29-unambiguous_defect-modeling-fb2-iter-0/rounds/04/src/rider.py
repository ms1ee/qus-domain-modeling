"""Rider model: state machine, movement along streets and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Every key moment is written to ``Rider.log`` as a dictionary with at least
the keys ``event`` and ``order_id``. Events are ``spawn``,
``accepted_order``, ``arrived_at_merchant`` and ``delivered_to_customer``.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from path_planner import GRID_SIZE, CELL_SIZE, PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

_NEW_ORDER_STATUSES = ("pending", "assigned")


def _settings() -> Dict[str, Any]:
    """Return the active settings, falling back to the defaults."""
    return globalvar.get_value("settings") or config.DEFAULT_SETTINGS


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("current_tick", 0))


def _cell_centers() -> List[Tuple[int, int]]:
    """Return the 64 grid cell centres of the 8x8 map.

    Uses the PRD rule ``center = (grid // 100) * 100 + 50`` for each cell.
    """
    cells_per_side = GRID_SIZE // CELL_SIZE
    centers = []
    for row in range(cells_per_side):
        for col in range(cells_per_side):
            centers.append((col * CELL_SIZE + CELL_SIZE // 2,
                            row * CELL_SIZE + CELL_SIZE // 2))
    return centers


def _spawn_point(rider_id: int) -> Tuple[int, int]:
    """Return a deterministic starting point for a rider.

    Rider 1 starts at the centre of the first cell (50, 50); later riders
    are spread across the remaining cell centres.

    Args:
        rider_id: Unique rider identifier (1-based).
    """
    centers = _cell_centers()
    return centers[(int(rider_id) - 1) % len(centers)]


def _off_road_steps(x: int, y: int, tx: int, ty: int) -> List[Tuple[int, int]]:
    """Return unit steps that reduce the distance to a non-street target.

    Used only as a fallback when no street-valid step exists (for example
    when the rider starts at a cell centre or the target is off the street
    grid), so that the rider can still reach its destination.

    Args:
        x: Current horizontal coordinate.
        y: Current vertical coordinate.
        tx: Target horizontal coordinate.
        ty: Target vertical coordinate.
    """
    dx = tx - x
    dy = ty - y
    horizontal = [(x + (1 if dx > 0 else -1), y)] if dx != 0 else []
    vertical = [(x, y + (1 if dy > 0 else -1))] if dy != 0 else []
    if abs(dx) >= abs(dy):
        return horizontal + vertical
    return vertical + horizontal


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current horizontal coordinate.
        y: Current vertical coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is waiting on a blocked street.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at a cell centre with a reasonable speed.

        Args:
            rider_id: Unique identifier issued by the system.
        """
        settings = _settings()
        speeds = list(settings["rider_speeds"])
        self.rider_id = int(rider_id)
        self.x, self.y = _spawn_point(self.rider_id)
        self.speed = int(speeds[(self.rider_id - 1) % len(speeds)])
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.blocked_ticks = 0
        self.blocked_limit = int(settings["blocked_limit"])
        self.delivery_fee = int(settings["delivery_fee"])
        self.total_steps = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Any]:
        """Return the active order (first in the list) or None."""
        return self.orders[0] if self.orders else None

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: Event name.
            order_id: Related order id or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _set_state(self, new_state: int) -> None:
        """Change the rider state after validating the transition.

        Args:
            new_state: Target state (0, 1 or 2).

        Raises:
            ValueError: If the state value is not valid.
        """
        if new_state not in STATE_NAMES:
            raise ValueError(f"Invalid rider state {new_state}")
        if new_state != self.state:
            logger.debug("Rider %d: state %s -> %s", self.rider_id,
                         self.state, new_state)
        self.state = new_state

    def move(self) -> None:
        """Advance the rider by one tick.

        The rider accepts an assigned order (idle to picking up), moves up
        to ``speed`` unit steps toward the current target, and transitions
        to delivering on reaching the restaurant or completes the order on
        reaching the customer.
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                self._set_state(IDLE)
            return

        if self.state == IDLE:
            self._set_state(PICKING_UP)
        if order.status in _NEW_ORDER_STATUSES:
            order.mark_accepted()
            self._record("accepted_order", order.id)

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self._advance(tuple(target), order)

        if (self.x, self.y) == tuple(target):
            if self.state == PICKING_UP:
                order.mark_picked_up()
                self._record("arrived_at_merchant", order.id)
                self._set_state(DELIVERING)
            else:
                self._complete(order)

    def _advance(self, target: Tuple[int, int], order: Any) -> None:
        """Move up to ``speed`` unit steps toward ``target``.

        Riders follow street-valid steps whenever possible. When the rider
        is off the street grid, or the target is not on it, a direct
        approach is used so the rider still reaches its destination. Riders
        avoid tiles occupied by other riders; when every preferred step is
        occupied the rider waits for up to ``blocked_limit`` ticks and then
        forces its way through.

        Args:
            target: Destination point.
            order: Order whose travel counter is updated.
        """
        others = [r for r in globalvar.get_value("riders", [])
                  if r is not self]
        occupied = {(r.x, r.y) for r in others}
        for _ in range(self.speed):
            if (self.x, self.y) == target:
                break
            candidates = PathPlanner.next_steps(self.x, self.y,
                                                target[0], target[1])
            if not candidates:
                candidates = _off_road_steps(self.x, self.y,
                                             target[0], target[1])
            if not candidates:
                break
            free = [c for c in candidates if c not in occupied]
            if free:
                step = free[0]
            elif self.blocked_ticks < self.blocked_limit:
                self.blocked_ticks += 1
                self.special_case = True
                logger.debug("Rider %d blocked at (%d, %d)", self.rider_id,
                             self.x, self.y)
                return
            else:
                step = candidates[0]
            self.blocked_ticks = 0
            self.special_case = False
            self.x, self.y = step
            self.total_steps += 1
            order.travel_steps += 1

    def _complete(self, order: Any) -> None:
        """Finish the active order, pay the delivery fee and release the rider.

        Args:
            order: The order that was just delivered.
        """
        self.orders.remove(order)
        order.complete(_current_tick())
        funds = int(globalvar.get_value("funds", 0)) + self.delivery_fee
        globalvar.set_value("funds", funds)
        self._record("delivered_to_customer", order.id)
        self._set_state(PICKING_UP if self.orders else IDLE)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "order_ids": [o.id for o in self.orders],
            "special_case": self.special_case,
            "total_steps": self.total_steps,
            "log": list(self.log),
        }
