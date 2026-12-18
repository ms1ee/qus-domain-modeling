"""Rider model: state machine, order queue and movement along streets."""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

from globalvar import get_value
from order import record_completion
from path_planner import PathPlanner

if TYPE_CHECKING:
    from order_model import Order

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_START_X = 435
DEFAULT_START_Y = 385
DEFAULT_SPEED = 10
DEFAULT_MAX_WAIT_TICKS = 2


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is directly above or below its
            current target (same x coordinate), where a straight vertical
            move is used.
        log: Status change records (dicts with "event" and "order_id").
        path: Remaining waypoints to the current target.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the configured start position in idle state.

        Args:
            rider_id: Unique rider identifier.
        """
        config = get_value("config") or {}
        start = config.get("start_position", [DEFAULT_START_X, DEFAULT_START_Y])
        self.rider_id: int = int(rider_id)
        self.x: int = int(start[0])
        self.y: int = int(start[1])
        self.speed: int = int(config.get("rider_speed", DEFAULT_SPEED))
        self.state: int = STATE_IDLE
        self.special_case: bool = False
        self.orders: List["Order"] = []
        self.log: List[Dict[str, Any]] = []
        self.path: List[Tuple[int, int]] = []
        self.wait_ticks: int = 0
        self.max_wait_ticks: int = int(
            config.get("max_wait_ticks", DEFAULT_MAX_WAIT_TICKS)
        )
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def status_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @staticmethod
    def _is_directly_above_or_below(a: Tuple[int, int], b: Tuple[int, int]) -> bool:
        """Return True when ``b`` lies directly above or below ``a`` (same x)."""
        return a[0] == b[0] and a[1] != b[1]

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change entry to the rider's log."""
        self.log.append(
            {
                "time": int(get_value("current_time") or 0),
                "event": event,
                "order_id": order_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "rider_id": self.rider_id,
            }
        )

    def _become_idle(self) -> None:
        """Release the rider so it can accept new orders."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    def _start_pickup(self) -> None:
        """Transition Idle/queued -> Picking Up and plan the route to the restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        self.wait_ticks = 0
        self.path = PathPlanner.plan_route(self.position, [order.restaurant])
        self.special_case = self._is_directly_above_or_below(
            self.position, order.restaurant
        )
        self._record("accepted_order", order.id)

    def _on_target_reached(self) -> None:
        """Handle arrival at the current target (restaurant or customer).

        A zero-length leg is not chained within the same tick; the transition
        is completed on the next call to ``move()``.
        """
        if not self.orders:
            self._become_idle()
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            self.path = PathPlanner.plan_route(self.position, [order.customer])
            self.special_case = self._is_directly_above_or_below(
                self.position, order.customer
            )
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            now = int(get_value("current_time") or 0)
            finished = self.orders.pop(0)
            finished.complete(now)
            record_completion(finished)
            self._record("delivered_to_customer", finished.id)
            if self.orders:
                self._start_pickup()
            else:
                self._become_idle()
        else:
            self._become_idle()

    def move(self, occupied: Optional[Set[Tuple[int, int]]] = None) -> None:
        """Advance the rider by one tick.

        Handles the Idle -> Picking Up transition for newly assigned orders,
        moves along the planned route, and processes arrivals. A transition
        started this tick with an empty route is completed on the next tick.
        To avoid path conflicts, the rider waits (up to ``max_wait_ticks``
        ticks) if its next position is occupied by another rider.

        Args:
            occupied: Positions currently held by other riders.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self._become_idle()
            return

        started = False
        if self.state == STATE_IDLE:
            self._start_pickup()
            started = True

        if self.path:
            next_x, next_y, remaining = PathPlanner.advance(
                self.x, self.y, self.path, self.speed
            )
            blocked = (
                occupied is not None
                and (next_x, next_y) != (self.x, self.y)
                and (next_x, next_y) in occupied
            )
            if blocked and self.wait_ticks < self.max_wait_ticks:
                self.wait_ticks += 1
                logger.debug("Rider #%d waiting for a free cell", self.rider_id)
                return
            self.wait_ticks = 0
            self.x, self.y, self.path = next_x, next_y, remaining

        if not self.path and not started:
            self._on_target_reached()
