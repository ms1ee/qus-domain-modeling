"""Rider model: state machine, movement and delivery log.

Rider states (exposed as ``state``, with ``status`` as an alias):
    0 = idle, 1 = picking up (heading to restaurant),
    2 = delivering (heading to customer).

State transitions (performed inside ``move()``):
    idle -> picking up        when an order is assigned (appended to rider.orders)
    picking up -> delivering  on arrival at the restaurant
    delivering -> picking up  when delivery is done and more orders remain
    delivering -> idle        when delivery is done and no orders remain
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

import globalvar
from order_model import STATUS_COMPLETED, STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import PathPlanner

if TYPE_CHECKING:  # pragma: no cover
    from order_model import Order

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
RIDER_START_X = 400
RIDER_START_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        position / pos / location: Current (x, y) tuple (read-only properties).
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        status: Alias of ``state``.
        orders: Every order ever assigned, including completed ones. Orders
            are assigned by appending them to this list.
        special_case: True while the rider is yielding to another rider.
        log: Chronological list of dict entries with keys "event",
            "order_id", "tick", "x", "y", "state" and "state_name".
        distance_travelled: Total Manhattan distance moved.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the start position (400, 400).

        Args:
            rider_id: Unique positive integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer.")
        self.rider_id = rider_id
        self.x = RIDER_START_X
        self.y = RIDER_START_Y
        self.speed = RIDER_SPEED
        self._state = STATE_IDLE
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self.orders: List["Order"] = []
        self._accepted_ids: Set[int] = set()
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Attributes
    # ------------------------------------------------------------------
    @property
    def state(self) -> int:
        """Current state: 0 idle, 1 picking up, 2 delivering."""
        return self._state

    @state.setter
    def state(self, value: int) -> None:
        if value not in STATE_NAMES:
            raise ValueError(f"Invalid rider state: {value!r}")
        self._state = value

    @property
    def status(self) -> int:
        """Alias of ``state``."""
        return self._state

    @status.setter
    def status(self, value: int) -> None:
        self.state = value

    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position as a tuple."""
        return self.x, self.y

    @property
    def pos(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return self.x, self.y

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def active_orders(self) -> List["Order"]:
        """Return assigned orders that are not yet completed, in FIFO order."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def current_order(self) -> Optional["Order"]:
        """Return the order the rider is currently serving, if any."""
        active = self.active_orders()
        return active[0] if active else None

    def state_name(self) -> str:
        """Return the human-readable name of the current state."""
        return STATE_NAMES.get(self._state, "unknown")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def accept_order(self, order: "Order") -> None:
        """Assign ``order`` to this rider by appending it to ``orders``.

        The state transition and the ``accepted_order`` log entry are applied
        immediately so that status displays are accurate; they are applied
        exactly once per order.

        Args:
            order: The order to accept.

        Raises:
            ValueError: If the order is already assigned to this rider.
        """
        if any(existing is order for existing in self.orders):
            raise ValueError(
                f"Order {order.id} is already assigned to rider {self.rider_id}."
            )
        self.orders.append(order)
        self._sync_new_orders()
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def move(self) -> None:
        """Advance the rider by one tick.

        First, any order appended to ``orders`` that has not yet been processed
        is accepted (idle -> picking up, with an ``accepted_order`` log entry).
        Then the rider moves toward the restaurant while picking up, or toward
        the customer while delivering. Arrival transitions and their log
        entries happen here as well. A rider yields (waits one tick) to any
        rider with a lower ID occupying its next position; because yielding
        only goes to lower IDs, the wait relation is acyclic and cannot
        deadlock.
        """
        self._sync_new_orders()

        if self._state == STATE_IDLE:
            self.special_case = False
            return
        order = self.current_order()
        if order is None:
            self._state = STATE_IDLE
            self.special_case = False
            return

        target = order.restaurant_pos if self._state == STATE_PICKING_UP else order.customer_pos
        next_pos = self._planner.next_step((self.x, self.y), target, self.speed)

        if next_pos != (self.x, self.y) and self._is_blocked(next_pos):
            self.special_case = True
            logger.debug("Rider %d yields at %s", self.rider_id, next_pos)
            return
        self.special_case = False

        self.distance_travelled += abs(next_pos[0] - self.x) + abs(next_pos[1] - self.y)
        self.x, self.y = next_pos

        if (self.x, self.y) == tuple(target):
            self._on_target_reached(order)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _sync_new_orders(self) -> None:
        """Process orders appended to ``orders`` that have not been accepted yet."""
        for order in self.orders:
            if order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            order.assign_to(self.rider_id)
            if self._state == STATE_IDLE:
                self._state = STATE_PICKING_UP
                order.status = STATUS_PICKING_UP
            self._record(EVENT_ACCEPTED, order.id)

    def _is_blocked(self, point: Tuple[int, int]) -> bool:
        """Return True if a lower-ID busy rider occupies ``point``."""
        for other in globalvar.get_value("riders", []):
            if other is self:
                continue
            if (
                other.rider_id < self.rider_id
                and other.state != STATE_IDLE
                and other.position == point
            ):
                return True
        return False

    def _on_target_reached(self, order: "Order") -> None:
        """Handle arrival at the current target (restaurant or customer)."""
        if self._state == STATE_PICKING_UP:
            self._state = STATE_DELIVERING
            order.status = STATUS_DELIVERING
            self._record(EVENT_ARRIVED, order.id)
            logger.info("Rider %d picked up order %d", self.rider_id, order.id)
        else:
            self._complete(order)

    def _complete(self, order: "Order") -> None:
        """Complete delivery of ``order`` and release or re-task the rider."""
        order.complete(globalvar.get_value("current_tick", 0))
        self._record(EVENT_DELIVERED, order.id)
        logger.info("Rider %d delivered order %d", self.rider_id, order.id)
        remaining = self.active_orders()
        if remaining:
            self._state = STATE_PICKING_UP
            remaining[0].status = STATUS_PICKING_UP
        else:
            self._state = STATE_IDLE

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": globalvar.get_value("current_tick", 0),
                "x": self.x,
                "y": self.y,
                "state": self._state,
                "state_name": self.state_name(),
            }
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self._state,
            "state_name": self.state_name(),
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
