"""Rider model: state machine, movement and delivery event log.

State transitions:
    Idle (0) -> Picking up (1) when an order is present on the next tick.
    Picking up (1) -> Delivering (2) on arrival at the restaurant.
    Delivering (2) -> Idle (0) on delivery to the customer.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import DEFAULT_CONFIG
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

MAX_LOG_ENTRIES = 10000

_PLANNER = PathPlanner(DEFAULT_CONFIG["map_size"], DEFAULT_CONFIG["cell_size"])


class Rider:
    """A delivery rider that follows the grid streets."""

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (defaults to configured spawn point).
            y: Initial y coordinate (defaults to configured spawn point).
            speed: Movement speed in units per tick.

        Raises:
            ValueError: If the id is not an integer or speed is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError("rider_id must be an integer")
        self.rider_id: int = rider_id
        self.x: int = int(DEFAULT_CONFIG["spawn_x"] if x is None else x)
        self.y: int = int(DEFAULT_CONFIG["spawn_y"] if y is None else y)
        self.speed: int = int(
            DEFAULT_CONFIG["rider_speed"] if speed is None else speed
        )
        if self.speed <= 0:
            raise ValueError("Rider speed must be positive")
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Tuple[int, int]] = []
        self.goal: Optional[Tuple[int, int]] = None
        self.distance_travelled: int = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int], now: Optional[int] = None) -> None:
        """Append an entry to the rider's event log (bounded in size)."""
        if now is None:
            now = globalvar.get_value("tick", 0)
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": now,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]

    def reset_to_idle(self) -> None:
        """Force the rider back to the idle state and clear its route."""
        self.state = IDLE
        self.path = []
        self.goal = None
        self.special_case = False

    # ------------------------------------------------------------------
    # Movement and state machine
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the Idle->Picking up transition when an order is assigned,
        moves along the planned route, and performs the arrival transitions
        at the restaurant and at the customer.
        """
        now = globalvar.get_value("tick", 0)
        if not self.orders:
            if self.state != IDLE:
                self.reset_to_idle()
            return

        order = self.orders[0]
        if self.state == IDLE:
            self._start_pickup(order, now)

        if self.path:
            (self.x, self.y), self.path, moved = _PLANNER.advance(
                (self.x, self.y), self.path, self.speed
            )
            self.distance_travelled += moved

        if not self.path and self.goal is not None and (self.x, self.y) == self.goal:
            self._arrive(order, now)

    def _start_pickup(self, order: Any, now: int) -> None:
        """Begin the pickup leg for ``order``."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id, now)
        self.goal = order.res_center
        self.path = _PLANNER.plan((self.x, self.y), self.goal)
        self.special_case = _PLANNER.is_special_case((self.x, self.y), self.goal)

    def _arrive(self, order: Any, now: int) -> None:
        """Handle arrival at the current goal."""
        if self.state == PICKING_UP:
            self._record("arrived_at_merchant", order.id, now)
            order.status = "delivering"
            self.state = DELIVERING
            self.goal = order.cus_center
            self.path = _PLANNER.plan((self.x, self.y), self.goal)
            self.special_case = _PLANNER.is_special_case((self.x, self.y), self.goal)
        elif self.state == DELIVERING:
            order.complete(now)
            self._record("delivered_to_customer", order.id, now)
            if self.orders and self.orders[0] is order:
                self.orders.pop(0)
            self.reset_to_idle()

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )
