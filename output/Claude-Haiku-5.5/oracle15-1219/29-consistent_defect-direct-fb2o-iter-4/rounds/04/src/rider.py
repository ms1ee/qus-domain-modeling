"""Rider model: state machine, street movement and event logging.

Rider state enumeration (PRD §3.2):
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

State transitions:
    idle -> picking up          when an order is accepted
    picking up -> delivering    on arrival at the restaurant
    delivering -> idle          on completing a delivery. The completed order
                                is removed from ``orders`` and recorded in
                                ``delivery_history``. If further orders are
                                queued, the next pickup begins on the next tick.

Riders do not block each other, so no deadlock can occur on shared streets.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import STATUS_COMPLETED, STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Riders spawn on a road (x = 450 is not an integer hundred, so the point lies
# on the y = 400 street rather than on an intersection reserved for
# restaurants and customers).
START_X = 450
START_Y = 400
DEFAULT_SPEED = 10

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _config_value(key: str, default: Any) -> Any:
    """Read a configuration value from the global config, with a fallback."""
    config = globalvar.get_value("config", {}) or {}
    return config.get(key, default)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned, not yet delivered orders in queue order.
        delivery_history: Completed orders, in completion order.
        special_case: True while moving straight toward a target that is
            directly above/below or left/right of the rider.
        log: Chronological list of dict entries with keys ``event`` and
            ``order_id``.
        event_details: Parallel list of dicts with ``tick``, ``x``, ``y``,
            ``state``, ``event`` and ``order_id`` for each log entry.
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider on the road network.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x (defaults to configured start, 450).
            y: Optional starting y (defaults to configured start, 400).
            speed: Optional speed in units/tick (defaults to configured speed, 10).

        Raises:
            TypeError: If ``rider_id`` is not an integer.
            ValueError: If ``speed`` is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        self.rider_id: int = rider_id
        self.x: int = int(_config_value("rider_start_x", START_X)) if x is None else int(x)
        self.y: int = int(_config_value("rider_start_y", START_Y)) if y is None else int(y)
        self.speed: int = (
            int(_config_value("rider_speed", DEFAULT_SPEED)) if speed is None else int(speed)
        )
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.delivery_history: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.event_details: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None)
        logger.info("Rider #%s spawned at (%s, %s)", self.rider_id, self.x, self.y)

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={STATE_NAMES.get(self.state, self.state)!r})"
        )

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Current ``(x, y)`` location (alias of ``position``)."""
        return self.x, self.y

    def active_orders(self) -> List[Any]:
        """Return assigned orders that are not yet delivered, in queue order."""
        return list(self.orders)

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served (first in the queue)."""
        return self.orders[0] if self.orders else None

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return not self.orders

    def _record(self, event: str, order: Optional[Any]) -> None:
        """Append a status-change entry to the rider's logs."""
        order_id = order.id if order is not None else None
        self.log.append({"event": event, "order_id": order_id})
        self.event_details.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": int(globalvar.get_value("tick", 0)),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.debug("Rider #%s event %s order=%s", self.rider_id, event, order_id)

    def _begin_pickup(self, order: Any) -> None:
        """Start heading to the restaurant for ``order``."""
        self.state = PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record(EVENT_ACCEPTED, order)

    def _advance_towards(self, target: Tuple[int, int]) -> bool:
        """Move one tick toward ``target`` along streets.

        Args:
            target: Destination ``(x, y)``.

        Returns:
            True if the rider is at the target after moving.
        """
        tx, ty = target
        self.special_case = self.x == tx or self.y == ty
        self.x, self.y = PathPlanner.next_position(self.x, self.y, tx, ty, self.speed)
        return (self.x, self.y) == (tx, ty)

    def _complete(self, order: Any) -> None:
        """Mark ``order`` as delivered, release it, and return the rider to idle."""
        order.status = STATUS_COMPLETED
        order.complete_tick = int(globalvar.get_value("tick", 0))
        self._record(EVENT_DELIVERED, order)
        logger.info("Order #%s completed by rider #%s", order.id, self.rider_id)
        if order in self.orders:
            self.orders.remove(order)
        self.delivery_history.append(order)
        self.state = IDLE
        self.special_case = False

    def move(self) -> int:
        """Advance the rider by one tick and process state transitions.

        Returns:
            The rider's state after the tick.
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                logger.warning("Rider #%s had no order; resetting to idle", self.rider_id)
            self.state = IDLE
            self.special_case = False
            return self.state

        if self.state == IDLE:
            self._begin_pickup(order)

        if self.state == PICKING_UP:
            if self._advance_towards(order.res_pos):
                self.state = DELIVERING
                order.status = STATUS_DELIVERING
                self._record(EVENT_ARRIVED, order)
            return self.state

        if self._advance_towards(order.cus_pos):
            self._complete(order)
        return self.state

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "delivery_history": [order.id for order in self.delivery_history],
        }
