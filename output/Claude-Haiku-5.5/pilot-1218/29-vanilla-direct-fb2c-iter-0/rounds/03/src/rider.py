"""Rider model: state machine, movement and order execution."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

DEFAULT_SPEED = 10
SPAWN_X = 435
SPAWN_Y = 385

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Units moved per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while directly above or below the target.
        log: Status change records with keys ``event`` and ``order_id``
            (plus ``time``, ``x``, ``y`` and ``state``).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point, idle with no orders.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={STATE_NAMES.get(self.state)}, "
                f"orders={len(self.orders)})")

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def is_idle(self) -> bool:
        """Return True when the rider can accept a new order."""
        return self.state == STATE_IDLE and not self.orders

    def _now(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("clock", 0)

    def _record(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append a status change entry to the rider log.

        Args:
            event: Event name such as ``accepted_order``.
            order_id: Related order ID, or None.

        Returns:
            The created log entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s (order %s)", self.rider_id, event, order_id)
        return entry

    def _target_for(self, order: Order) -> Tuple[int, int]:
        """Return the destination for the current state of ``order``."""
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _start_order(self, order: Order) -> None:
        """Transition Idle -> Picking Up for the given order."""
        order.status = Order.PICKING_UP
        self.state = STATE_PICKING_UP
        self.special_case = False
        self._record("accepted_order", order.id)

    def _complete_order(self, order: Order) -> None:
        """Finish delivery, release the order and return to idle."""
        order.mark_completed(self._now())
        self.orders.remove(order)
        self.state = STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)
        logger.info("order %s delivered by rider %s (%s ticks)",
                    order.id, self.rider_id, order.time_taken)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the state transitions:
            Idle -> Picking Up when a new order is at the front of the list
            (this tick is spent accepting the order).
            Picking Up -> Delivering on reaching the restaurant.
            Delivering -> Idle on reaching the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("rider %s had state %s without orders; "
                               "resetting to idle", self.rider_id, self.state)
                self.state = STATE_IDLE
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._start_order(self.orders[0])
            return

        order = self.orders[0]
        target = self._target_for(order)
        tx, ty = target
        self.x, self.y = PathPlanner.next_position(
            self.x, self.y, tx, ty, self.speed)
        self.special_case = self.x == tx and self.y != ty

        if (self.x, self.y) == target:
            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                order.status = Order.DELIVERING
                self._record("arrived_at_merchant", order.id)
            else:
                self._complete_order(order)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider to a JSON-compatible dictionary."""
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

    @classmethod
    def from_dict(cls, data: Dict[str, Any],
                  orders_by_id: Dict[int, Order]) -> "Rider":
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.
            orders_by_id: Mapping of order ID to Order objects.

        Returns:
            Restored Rider instance.
        """
        rider = cls(data["rider_id"])
        rider.x = data["x"]
        rider.y = data["y"]
        rider.speed = data.get("speed", DEFAULT_SPEED)
        rider.state = data["state"]
        rider.special_case = data.get("special_case", False)
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", [])
                        if i in orders_by_id]
        rider.log = list(data.get("log", []))
        return rider
