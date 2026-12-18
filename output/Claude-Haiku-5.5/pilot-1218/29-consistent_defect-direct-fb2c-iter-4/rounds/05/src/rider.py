"""Rider model: state machine, street movement and event logging.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): en route to the restaurant.
    2 (DELIVERING): en route to the customer.

Transitions:
    IDLE -> PICKING_UP when an assigned order is accepted.
    PICKING_UP -> DELIVERING on arrival at the restaurant.
    DELIVERING -> PICKING_UP when a delivery completes and another order is
    waiting, otherwise DELIVERING -> IDLE.

Orders are assigned by appending them to ``rider.orders``; an appended order
whose status is still ``pending`` or ``assigned`` is treated as queued.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

QUEUED_STATUSES = ("pending", "assigned")
IN_PROGRESS_STATUSES = ("picking_up", "delivering")

# Initial location per product owner clarification of PRD 2.1.
START_X = 435
START_Y = 385
# Initial recruitment speed (PRD 2.1): 10 units per tick.
RIDER_SPEED = 10


class Coord(tuple):
    """An ``(x, y)`` tuple that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves along the street grid and serves orders.

    Creating a rider registers it in the global rider list (key "riders"),
    replacing any previously registered rider with the same ID.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (history included).
        special_case: True when the rider is directly above/below its target.
        log: Chronological list of status-change entries (dicts).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position (435, 385).

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._register()
        self._record("spawn", None)

    def _register(self) -> None:
        """Add this rider to the global rider list, replacing same-ID riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        riders[:] = [r for r in riders if r.rider_id != self.rider_id]
        riders.append(self)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return Coord((self.x, self.y))

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return Coord((self.x, self.y))

    @property
    def pos(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return Coord((self.x, self.y))

    def active_orders(self) -> List[Any]:
        """Return orders assigned to this rider that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order currently being picked up or delivered, if any."""
        for order in self.orders:
            if order.status in IN_PROGRESS_STATUSES:
                return order
        return None

    def move(self) -> None:
        """Advance this rider by one tick.

        Handles idle-to-picking-up transitions, street movement toward the
        current target, arrival at the restaurant and delivery completion.
        """
        if self.state == IDLE and not self._start_next_order():
            return

        order = self.current_order()
        if order is None:
            logger.warning("Rider R%s has no active order in state %s; resetting",
                           self.rider_id, self.state)
            self.state = IDLE
            return

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self.x, self.y, self.special_case = PathPlanner.step(
            self.x, self.y, target[0], target[1], self.speed)

        if (self.x, self.y) != tuple(target):
            return
        if self.state == PICKING_UP:
            self._arrive_at_merchant(order)
        else:
            self._deliver(order)

    def reset_after_error(self) -> None:
        """Recover from an exception by returning orders to the queue.

        Orders stuck in picking_up or delivering are set back to assigned so
        the rider can restart them on a later tick.
        """
        for order in self.orders:
            if order.status in IN_PROGRESS_STATUSES:
                order.status = "assigned"
        self.state = IDLE
        self.special_case = False

    def _start_next_order(self) -> bool:
        """Accept the next queued order and enter the picking-up state.

        Returns:
            True if an order was accepted, False if the rider became idle.
        """
        for order in self.orders:
            if order.status in QUEUED_STATUSES:
                order.status = "picking_up"
                order.rider_id = self.rider_id
                if getattr(order, "assigned_tick", None) is None:
                    order.assigned_tick = self._now()
                self.state = PICKING_UP
                self._record("accepted_order", order.id)
                return True
        self.state = IDLE
        return False

    def _arrive_at_merchant(self, order: Any) -> None:
        """Handle arrival at the restaurant: switch to delivering."""
        order.status = "delivering"
        order.pickup_tick = self._now()
        self.state = DELIVERING
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order: Any) -> None:
        """Complete the delivery and move on to the next queued order."""
        order.status = "completed"
        order.completed_tick = self._now()
        self._record("delivered_to_customer", order.id)
        self._start_next_order()

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    @staticmethod
    def _now() -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("tick", 0) or 0)
