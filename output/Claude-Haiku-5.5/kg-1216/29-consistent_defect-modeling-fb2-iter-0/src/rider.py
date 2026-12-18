"""Rider model for the food delivery dispatch system.

A rider has a position on the street grid, a speed in units per tick, a state
(0 = idle, 1 = picking up, 2 = delivering), and a list of assigned orders.
Orders are assigned by appending them to ``rider.orders``. Appending an order
to an idle rider immediately accepts it (Idle -> Picking up). Each call to
move() advances the rider by one tick and performs any remaining state
transitions, recording log entries for key events.
"""

import logging
from typing import Any, Dict, List, Optional

from globalvar import get_value
from location import Location
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 10
START_X = 400
START_Y = 400

_PLANNER = PathPlanner()


def _current_time() -> int:
    """Return the current simulated tick from global variables."""
    return int(get_value("simulated_time") or 0)


class RiderOrderList(list):
    """List of a rider's orders that notifies the rider when an order is appended."""

    def __init__(self, rider: "Rider") -> None:
        """Create an empty order list bound to a rider.

        Args:
            rider: The owning rider.
        """
        super().__init__()
        self._rider = rider

    def append(self, order: Order) -> None:
        """Append an order and let the rider accept it if it is now the current order.

        Args:
            order: Order being assigned to the rider.
        """
        super().append(order)
        self._rider._on_order_appended(order)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders assigned to this rider (completed ones are kept as history).
        special_case: True while moving directly above/below the current target.
        log: Event history; each entry has keys "event" and "order_id" plus time/position.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start location (400, 400).

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id: int = rider_id
        self.x: int = START_X
        self.y: int = START_Y
        self.speed: int = DEFAULT_SPEED
        self.state: int = IDLE
        self.orders: List[Order] = RiderOrderList(self)
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._log("spawn", None)

    @property
    def position(self) -> tuple:
        """Current (x, y) position as a tuple."""
        return self.x, self.y

    @property
    def location(self) -> Location:
        """Current position as a Location object."""
        return Location(self.x, self.y)

    @location.setter
    def location(self, value: Any) -> None:
        """Set the current position from a Location or an (x, y) pair."""
        self._set_location(value)

    @property
    def current_position(self) -> Location:
        """Current position as a Location (domain model association current_position)."""
        return Location(self.x, self.y)

    @current_position.setter
    def current_position(self, value: Any) -> None:
        """Set the current position from a Location or an (x, y) pair."""
        self._set_location(value)

    def _set_location(self, value: Any) -> None:
        """Assign x and y from a Location or an (x, y) pair."""
        if isinstance(value, Location):
            self.x, self.y = value.x, value.y
        else:
            self.x, self.y = int(value[0]), int(value[1])

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if order.status != "completed"]

    def active_order_count(self) -> int:
        """Number of orders the rider is currently responsible for."""
        return len(self.active_orders())

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_free(self) -> bool:
        """True when the rider has no active orders (counts as idle for recruitment)."""
        return self.active_order_count() == 0

    def _on_order_appended(self, order: Order) -> None:
        """Handle a newly assigned order (Idle -> Picking up when it is the current order).

        Args:
            order: The order that was just appended to ``self.orders``.
        """
        if order.rider_id is None:
            order.rider_id = self.rider_id
        if order.status == "pending":
            order.assign_to(self.rider_id)
        if self.current_order() is order and order.status == "assigned":
            order.status = "picking_up"
            self.state = PICKING_UP
            self._log("accepted_order", order.id)

    def _log(self, event: str, order_id: Optional[int], **extra: Any) -> None:
        """Append an event entry to the rider's log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant, delivered_to_customer).
            order_id: Related order ID, or None.
            extra: Additional key/value details.
        """
        entry: Dict[str, Any] = {
            "event": event,
            "order_id": order_id,
            "time": _current_time(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        entry.update(extra)
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def _step_towards(self, target: tuple) -> None:
        """Advance up to `speed` units toward a target along streets."""
        tx, ty = target
        self.special_case = _PLANNER.is_directly_aligned(self.x, self.y, tx, ty)
        self.x, self.y, _ = _PLANNER.advance(self.x, self.y, tx, ty, self.speed)

    def move(self) -> None:
        """Advance the rider by one tick and apply state transitions.

        Transitions:
            Idle (0) -> Picking up (1): a new order becomes active ("accepted_order").
            Picking up (1) -> Delivering (2): arrival at the restaurant ("arrived_at_merchant").
            Delivering (2) -> Picking up (1) or Idle (0): delivery completed
            ("delivered_to_customer").
        """
        order = self.current_order()
        if order is None:
            self.state = IDLE
            self.special_case = False
            return

        if order.rider_id is None:
            order.rider_id = self.rider_id

        # An order that was queued behind another one is accepted when it becomes current.
        if order.status not in ("picking_up", "delivering"):
            order.status = "picking_up"
            self.state = PICKING_UP
            self._log("accepted_order", order.id)

        if self.state == PICKING_UP:
            target = order.restaurant
            self._step_towards(target)
            if self.position == target:
                self.state = DELIVERING
                order.status = "delivering"
                self._log("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            target = order.customer
            self._step_towards(target)
            if self.position == target:
                now = _current_time()
                order.complete(now)
                self._log(
                    "delivered_to_customer",
                    order.id,
                    distance=order.distance,
                    time_taken=order.time_taken,
                )
                nxt = self.current_order()
                self.state = PICKING_UP if nxt is not None else IDLE
                self.special_case = False
        else:
            self.state = PICKING_UP
