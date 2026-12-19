"""Rider model: state machine, movement and delivery log.

Rider states (§2.2 Status Management):
    1 (idle)        - available for new orders.
    2 (picking up)  - driving to the restaurant of the current order.
    3 (delivering)  - driving to the customer of the current order.

Log events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".

Completed orders are removed from the active ``orders`` list once delivered
and kept in ``delivery_history`` (the order objects also remain in the
global order list for reporting).
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from grid_map import GridMap
from order_model import ORDER_DELIVERING, ORDER_PICKING_UP, Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

RIDER_SPEED = 10
START_X = 400
START_Y = 400
STATE_IDLE = 1
STATE_PICKING_UP = 2
STATE_DELIVERING = 3
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner(GridMap())


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the street grid."""

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the starting location, idle.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id: int = rider_id
        self.x: int = START_X
        self.y: int = START_Y
        self.speed: int = RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.delivery_history: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------ attributes
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` location."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return self.x, self.y

    @property
    def status(self) -> int:
        """Alias of ``state``."""
        return self.state

    # ------------------------------------------------------------------ queries
    def state_name(self) -> str:
        """Return a human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_idle(self) -> bool:
        """Return True when the rider is idle."""
        return self.state == STATE_IDLE

    def active_orders(self) -> List[Order]:
        """Return assigned orders that are not yet delivered."""
        return list(self.orders)

    def completed_orders(self) -> List[Order]:
        """Return delivered orders (delivery history)."""
        return list(self.delivery_history)

    def order_count(self) -> int:
        """Return the number of active orders."""
        return len(self.orders)

    def _orders_with_status(self, status: str) -> List[Order]:
        """Return active orders in the given status, in assignment order."""
        return [o for o in self.orders if o.status == status]

    def current_order(self) -> Optional[Order]:
        """Return the order the rider is currently working on, if any."""
        if self.state == STATE_DELIVERING:
            found = self._orders_with_status(ORDER_DELIVERING)
        elif self.state == STATE_PICKING_UP:
            found = self._orders_with_status(ORDER_PICKING_UP)
        else:
            found = []
        return found[0] if found else None

    def current_target(self) -> Optional[Tuple[int, int]]:
        """Return the coordinates the rider is heading to, or None."""
        order = self.current_order()
        if order is None:
            return None
        if self.state == STATE_PICKING_UP:
            return order.restaurant_x, order.restaurant_y
        return order.customer_x, order.customer_y

    # ---------------------------------------------------------------- mutation
    def accept_order(self, order: Order) -> None:
        """Assign an order to this rider.

        The order is appended to ``self.orders``.  An idle rider moves to the
        picking-up state.

        Args:
            order: Order to assign.
        """
        if any(o is order for o in self.orders):
            return
        self.orders.append(order)
        order.assign_to(self.rider_id)
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles movement along streets, arrival at the restaurant
        (picking up -> delivering) and arrival at the customer
        (delivering -> idle, or picking up if more pickups remain).
        """
        if self.state == STATE_IDLE:
            return
        target = self.current_target()
        if target is None:
            self._reset_state()
            return
        tx, ty = target
        self.special_case = self.x == tx
        self.x, self.y = _PLANNER.next_position(self.x, self.y, tx, ty, self.speed)
        if (self.x, self.y) == (tx, ty):
            self._arrive()

    def _arrive(self) -> None:
        """Process arrival at the current target."""
        order = self.current_order()
        if order is None:
            self._reset_state()
            return
        if self.state == STATE_PICKING_UP:
            order.mark_delivering()
            self.state = STATE_DELIVERING
            self.special_case = False
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(_current_tick())
            self._record("delivered_to_customer", order.id)
            logger.info("Rider %d delivered order %d", self.rider_id, order.id)
            self.orders = [o for o in self.orders if o is not order]
            self.delivery_history.append(order)
            self._reset_state()

    def _reset_state(self) -> None:
        """Set the state from the remaining orders after a transition.

        With no pending pickups the rider becomes idle and releases its
        resource.
        """
        if self._orders_with_status(ORDER_PICKING_UP):
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_IDLE
        self.special_case = False

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "delivered_order_ids": [o.id for o in self.delivery_history],
        }
