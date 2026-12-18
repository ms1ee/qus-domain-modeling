"""Rider model: state machine, grid movement and event logging.

Rider states:
    0 (IDLE)        available for new orders
    1 (PICKING_UP)  travelling to the restaurant of the current order
    2 (DELIVERING)  travelling to the customer of the current order

Event log entries (dicts) are appended to ``Rider.log`` with the keys
``event``, ``order_id``, ``time``, ``rider_id``, ``x``, ``y`` and ``state``.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (STATUS_COMPLETED, STATUS_DELIVERING,
                         STATUS_PICKING_UP, Order)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, 0-800).
        speed: Movement speed in units per tick.
        state: Current state (IDLE, PICKING_UP or DELIVERING).
        orders: Assigned orders served in FIFO order.
        special_case: True while the rider is waiting to avoid a conflict.
        log: Chronological list of status-change event dictionaries.
    """

    def __init__(self, rider_id: int, x: int = INITIAL_X, y: int = INITIAL_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider and log its ``spawn`` event.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate (default 435).
            y: Initial y coordinate (default 385).
            speed: Units per tick (default 10).
        """
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = speed
        self.state: int = IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._add_log("spawn", None)
        logger.info("Rider R%d spawned at (%d, %d)", rider_id, x, y)

    # ------------------------------------------------------------------
    # Logging helpers
    # ------------------------------------------------------------------
    def _add_log(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": STATE_NAMES[self.state],
        }
        self.log.append(entry)
        logger.debug("R%d %s order=%s", self.rider_id, event, order_id)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _transition_to_pickup(self, order: Order) -> None:
        """Move from idle (or after a delivery) to picking up ``order``."""
        self.state = PICKING_UP
        order.status = STATUS_PICKING_UP
        self._add_log("accepted_order", order.id)

    def _reset_idle(self) -> None:
        """Return the rider to the idle state."""
        self.state = IDLE
        self.special_case = False

    def _handle_arrival(self, order: Order) -> None:
        """Process arrival at the current target of ``order``."""
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = STATUS_DELIVERING
            self.special_case = False
            self._add_log("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            tick = globalvar.get_value("tick", 0)
            order.mark_completed(tick)
            self._add_log("delivered_to_customer", order.id)
            self.orders.remove(order)
            self.special_case = False
            logger.info("R%d delivered order #%d at tick %d",
                        self.rider_id, order.id, tick)
            if self.orders:
                self._transition_to_pickup(self.orders[0])
            else:
                self._reset_idle()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _is_blocked(self, nx: int, ny: int) -> bool:
        """Return True if another moving rider with a lower ID occupies (nx, ny).

        Only lower-ID riders can block, so no circular waiting (deadlock)
        can occur; idle riders never block.
        """
        for other in globalvar.get_value("riders") or []:
            if other is self:
                continue
            if (other.state != IDLE and other.rider_id < self.rider_id
                    and (other.x, other.y) == (nx, ny)):
                return True
        return False

    def _step_towards(self, target: Tuple[int, int]) -> None:
        """Advance one tick towards ``target`` along the grid, avoiding conflicts."""
        tx, ty = target
        nx, ny = _PLANNER.next_position(self.x, self.y, tx, ty, self.speed)
        if (nx, ny) != (self.x, self.y) and self._is_blocked(nx, ny):
            self.special_case = True
            return
        self.special_case = False
        self.x, self.y = nx, ny

    def move(self) -> None:
        """Advance the rider by one tick and process state transitions.

        Idle riders with an assigned order start picking up (log
        ``accepted_order``). Arrival at the restaurant logs
        ``arrived_at_merchant``; arrival at the customer logs
        ``delivered_to_customer``, completes the order and frees the rider
        (or continues with the next queued order).
        """
        if not self.orders:
            self._reset_idle()
            return
        if self.state == IDLE:
            self._transition_to_pickup(self.orders[0])
        if self.state == DELIVERING:
            order = self.orders[0]
            target = order.cus_pos
        else:
            order = self.orders[0]
            target = order.res_pos

        if (self.x, self.y) != target:
            self._step_towards(target)
        if (self.x, self.y) == target:
            self._handle_arrival(order)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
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
            "log": list(self.log),
        }
