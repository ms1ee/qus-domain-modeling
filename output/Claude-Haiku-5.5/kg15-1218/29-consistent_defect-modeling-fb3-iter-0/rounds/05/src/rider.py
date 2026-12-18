"""Rider entity: state machine, street movement, and delivery event log."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import MAP_SIZE, PathPlanner

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

START_X = 400
START_Y = 400
# Initial rider speed in units per tick (PRD section 2.1).
DEFAULT_SPEED = 10

# Orders that are appended to a rider but not yet completed.
NEW_STATUSES = ("pending", "assigned")
WORKING_STATUSES = ("pending", "assigned", "picking_up", "delivering")


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Orders are assigned by appending them to ``rider.orders``. The ``move``
    method advances the rider by one tick and performs all state transitions:

      * Idle (0) -> Picking Up (1) when a new order is accepted.
      * Picking Up (1) -> Delivering (2) on arrival at the restaurant.
      * Delivering (2) -> Picking Up (1) or Idle (0) on delivery completion.

    Attributes:
        rider_id: Unique identifier of the rider.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Current state enum (0 idle, 1 picking up, 2 delivering).
        orders: All orders assigned to this rider, including completed ones.
        special_case: True while the rider moves directly above or below its
            target.
        log: Chronological list of event dictionaries. Each entry contains at
            least the keys ``"event"`` and ``"order_id"``.
        planner: Path planner used for movement.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default spawn location (400, 400).

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.planner = PathPlanner()
        self._record("spawn")

    # ------------------------------------------------------------------ #
    # Position accessors
    # ------------------------------------------------------------------ #
    @property
    def location(self) -> Tuple[int, int]:
        """Current ``(x, y)`` location of the rider."""
        return (self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Alias of ``location``."""
        return (self.x, self.y)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _now() -> int:
        """Return the current simulated time."""
        return int(globalvar.get_value("simulated_time", 0))

    def _record(self, event: str, order: Optional[Any] = None) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer, recovered).
            order: Order related to the event, if any.
        """
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order.id if order is not None else None,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %s event=%s order=%s", self.rider_id, event, entry["order_id"])

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None.

        Orders are served first-in, first-out.
        """
        for order in self.orders:
            if order.status in ("picking_up", "delivering"):
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders if order.status in WORKING_STATUSES)

    def is_idle(self) -> bool:
        """Return True if the rider has no unfinished orders."""
        return self.active_order_count() == 0

    def _sync_state(self) -> None:
        """Derive the rider state and special flag from its current order."""
        current = self.current_order()
        if current is None:
            self.state = STATE_IDLE
            self.special_case = False
        elif current.status == "picking_up":
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    @staticmethod
    def _target(order: Any) -> tuple:
        """Return the current destination for an order."""
        if order.status == "picking_up":
            return order.res_pos
        return order.cus_pos

    def _check_arrival(self, order: Any) -> bool:
        """Handle arrival at the current destination of an order.

        Returns:
            True if the rider is at the destination and the transition was
            processed, otherwise False.
        """
        if (self.x, self.y) != self._target(order):
            return False
        if order.status == "picking_up":
            order.status = "delivering"
            self._sync_state()
            self._record("arrived_at_merchant", order)
        elif order.status == "delivering":
            order.complete(self._now())
            self._record("delivered_to_customer", order)
            self._sync_state()
        return True

    # ------------------------------------------------------------------ #
    # Public behaviour
    # ------------------------------------------------------------------ #
    def accept_new_orders(self) -> None:
        """Accept every order appended to this rider that is not yet started.

        Orders are assigned by appending them to ``self.orders``; acceptance
        moves them into the picking-up stage and logs ``accepted_order``.
        """
        for order in self.orders:
            if order.status in NEW_STATUSES:
                if order.rider_id is None:
                    order.rider_id = self.rider_id
                order.status = "picking_up"
                self._sync_state()
                self._record("accepted_order", order)

    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts newly assigned orders, updates the state machine, and moves
        one step along the street network toward the current destination.
        """
        self.accept_new_orders()

        current = self.current_order()
        if current is None:
            self._sync_state()
            return

        self._sync_state()
        if self._check_arrival(current):
            return

        tx, ty = self._target(current)
        new_x, new_y, special = self.planner.next_step(self.x, self.y, tx, ty, self.speed)
        self.x, self.y = new_x, new_y
        self.special_case = special
        self._check_arrival(current)

    def recover(self) -> None:
        """Restore a consistent position and state after an exceptional error.

        The rider is moved onto the nearest street intersection and its state
        is re-derived from its orders.
        """
        self.x = self.planner.snap(self.x)
        self.y = self.planner.snap(self.y)
        self._sync_state()
        self._record("recovered")

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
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

    def __repr__(self) -> str:
        return (
            f"Rider(rider_id={self.rider_id}, x={self.x}, y={self.y}, "
            f"state={STATE_NAMES.get(self.state, self.state)})"
        )


__all__ = [
    "Rider",
    "STATE_IDLE",
    "STATE_PICKING_UP",
    "STATE_DELIVERING",
    "STATE_NAMES",
    "MAP_SIZE",
]
