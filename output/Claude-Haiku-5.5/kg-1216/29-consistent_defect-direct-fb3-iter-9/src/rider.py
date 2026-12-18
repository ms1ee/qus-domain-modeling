"""Rider model: state machine, order handling and movement.

State values:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).
"""

import logging
from typing import Dict, List, Optional

import globalvar
from order_model import STATUS_COMPLETED, STATUS_DELIVERING, Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial attributes at recruitment: speed 10 units/tick.
# The start point is the grid-cell center of (400, 400) per PRD 3.4
# (center = (grid // 100) * 100 + 50), i.e. (450, 450). Integer-hundred
# points are restaurant/customer locations, so the rider starts on a road
# that is not one of those points.
RIDER_SPEED = 10
START_X = 450
START_Y = 450

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Position(tuple):
    """An ``(x, y)`` coordinate pair that also compares equal to a list.

    Behaves exactly like a tuple for indexing and hashing, but ``==`` against
    a list with the same two values returns True as well.
    """

    def __eq__(self, other):
        """Compare with tuples normally and with lists by value."""
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other):
        """Return the negation of ``__eq__``."""
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    __hash__ = tuple.__hash__


class _OrderList(list):
    """List of orders that notifies its owner rider when an order is appended.

    Appending an order to ``rider.orders`` is how an order is assigned to a
    rider, so the owner's state transition and "accepted_order" log entry
    happen as part of that append.
    """

    def __init__(self, owner: "Rider") -> None:
        """Create an empty order list bound to ``owner``.

        Args:
            owner: Rider that owns this list.
        """
        super().__init__()
        self._owner = owner

    def append(self, order: Order) -> None:
        """Append an order and notify the owning rider.

        Args:
            order: Order being assigned to the owner.
        """
        super().append(order)
        self._owner._on_order_added(order)


class Rider:
    """A delivery rider that moves along streets and carries orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Units moved per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned (completed ones are kept as history).
        special_case: True while moving straight toward a target directly
            above or below, or while snapping back onto a street.
        log: Chronological list of status-change entries. Each entry is a dict
            with keys "event", "order_id", "tick", "rider_id", "x", "y", "state".
    """

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = RIDER_SPEED) -> None:
        """Create a rider idle at the given position and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default 450, the cell center of 400).
            y: Initial y coordinate (default 450, the cell center of 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = STATE_IDLE
        self.orders: List[Order] = _OrderList(self)
        self.special_case = False
        self.log: List[dict] = []
        self._record("spawn", None)

    @property
    def position(self) -> Position:
        """Return the current position as ``(x, y)``."""
        return Position((self.x, self.y))

    @property
    def location(self) -> Position:
        """Return the current location as ``(x, y)``."""
        return Position((self.x, self.y))

    @property
    def pos(self) -> Position:
        """Return the current position as ``(x, y)`` (alias of ``position``)."""
        return Position((self.x, self.y))

    def get_position(self) -> Position:
        """Return the current position as ``(x, y)``."""
        return Position((self.x, self.y))

    def get_location(self) -> Position:
        """Return the current location as ``(x, y)``."""
        return Position((self.x, self.y))

    def get_pos(self) -> Position:
        """Return the current position as ``(x, y)``."""
        return Position((self.x, self.y))

    def get_coordinates(self) -> Position:
        """Return the current coordinates as ``(x, y)``."""
        return Position((self.x, self.y))

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order identifier, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": int(globalvar.get_value("tick", 0) or 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s order=%s", self.rider_id, event, order_id)

    def is_idle(self) -> bool:
        """Return True when the rider is available for new orders."""
        return self.state == STATE_IDLE

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def add_order(self, order: Order) -> None:
        """Accept an order by appending it to ``self.orders``.

        Equivalent to ``rider.orders.append(order)``.

        Args:
            order: Order that has already been assigned to this rider.
        """
        self.orders.append(order)

    def _on_order_added(self, order: Order) -> None:
        """Handle an order being appended to ``self.orders``.

        An idle rider transitions to picking up (0 -> 1) and an
        "accepted_order" entry is logged.

        Args:
            order: The order that was appended.
        """
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)

    def move(self) -> Optional[int]:
        """Advance the rider by one tick.

        Behaviour:
            * Picking up: move toward the restaurant. On reaching it, the rider
              transitions to delivering (1 -> 2) and logs "arrived_at_merchant"
              in the same tick.
            * Delivering: move toward the customer. On reaching it, the order is
              completed and "delivered_to_customer" is logged in the same tick.
              The rider then moves to picking up if more orders remain (2 -> 1)
              or becomes idle (2 -> 0).

        Returns:
            The ID of the order completed during this tick, or None.
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
                self.special_case = False
            return None

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP

        if self.state == STATE_PICKING_UP:
            target = order.res_pos
        else:
            target = order.cus_pos

        if self.position != target:
            nx, ny, special = PathPlanner.next_step(
                self.x, self.y, target[0], target[1], self.speed)
            self.x, self.y = nx, ny
            self.special_case = special

        if self.position == target:
            return self._handle_arrival(order)
        return None

    def _handle_arrival(self, order: Order) -> Optional[int]:
        """Process arrival at the current target of ``order``.

        Args:
            order: Order whose target was reached.

        Returns:
            The completed order's ID when delivery finished, otherwise None.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = STATUS_DELIVERING
            self._record("arrived_at_merchant", order.id)
            return None
        return self._complete_order(order)

    def _complete_order(self, order: Order) -> int:
        """Finish an order, log it and update the rider's state.

        Args:
            order: The order that reached the customer.

        Returns:
            The completed order's ID.
        """
        order.complete()
        self._record("delivered_to_customer", order.id)
        if self.active_orders():
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_IDLE
            self.special_case = False
        logger.info("Order %s completed by rider %s", order.id, self.rider_id)
        return order.id

    def to_dict(self) -> dict:
        """Serialize the rider into a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
