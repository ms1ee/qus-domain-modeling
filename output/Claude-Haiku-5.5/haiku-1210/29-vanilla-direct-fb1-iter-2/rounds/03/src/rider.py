"""Rider model: state machine, movement and order execution."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import DEFAULT_CONFIG
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking_up",
    STATE_DELIVERING: "delivering",
}

START_X = 435
START_Y = 385

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the global simulated time."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the grid and executes orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Maximum units moved per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while aligned with the current target.
        total_distance: Total units travelled.
        log: Status change records. Each entry is a dict with the keys
            ``event``, ``order_id``, ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the initial location with status idle and
        register it in the global rider list.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        cfg = globalvar.get_value("config") or {}
        self.speed = int(cfg.get("rider_speed", DEFAULT_CONFIG["rider_speed"]))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.total_distance = 0
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._register()
        self._record("spawn", None)
        logger.debug("Rider %s spawned at (%s, %s)", rider_id, self.x, self.y)

    def _register(self) -> None:
        """Place this rider in the global rider list, replacing any stale
        entry that has the same ID."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        riders[:] = [r for r in riders if r.rider_id != self.rider_id]
        riders.append(self)

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return the human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _travel(self, target: Point) -> bool:
        """Move up to ``speed`` units toward ``target``.

        Returns:
            True if the rider is located at the target afterwards.
        """
        for _ in range(self.speed):
            if self.position == target:
                break
            nx, ny = self._planner.next_step(self.x, self.y, target[0], target[1])
            self.total_distance += abs(nx - self.x) + abs(ny - self.y)
            self.x, self.y = nx, ny
        self.special_case = self._planner.is_special_case(
            self.x, self.y, target[0], target[1]
        )
        return self.position == target

    def _announce_new_orders(self) -> None:
        """Log an ``accepted_order`` event for each newly assigned order."""
        for order in self.orders:
            if not order.accepted:
                order.accepted = True
                self._record("accepted_order", order.id)
                logger.debug("Rider %s accepted order %s", self.rider_id, order.id)

    def move(self) -> None:
        """Advance the rider by one tick and process state transitions.

        Transitions:
            idle -> picking up when an order is assigned;
            picking up -> delivering on arrival at the restaurant;
            delivering -> idle (or the next order's stage) on delivery.
        """
        self._announce_new_orders()
        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP

        if self.state == STATE_PICKING_UP:
            if self._travel(order.res_pos):
                self.state = STATE_DELIVERING
                order.picked_up = True
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            return

        if self._travel(order.cus_pos):
            self._complete_order(order)

    def _complete_order(self, order: Any) -> None:
        """Finish the active order, release it and update the state."""
        order.mark_completed(_current_tick())
        self.orders.remove(order)
        self.special_case = False
        self._record("delivered_to_customer", order.id)
        logger.debug("Rider %s delivered order %s", self.rider_id, order.id)
        if self.orders:
            nxt = self.orders[0]
            self.state = STATE_DELIVERING if nxt.picked_up else STATE_PICKING_UP
        else:
            self.state = STATE_IDLE

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
