"""Rider model: state machine, road movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order, STATUS_COMPLETED, STATUS_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Rider states (PRD §2.1 / §3.2): 0 = idle, 1 = picking up, 2 = delivering.
IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "Idle",
    PICKING_UP: "Picking Up",
    DELIVERING: "Delivering",
}

DEFAULT_SPEED = 10
# Spawn on a road: the centre of cell (0, 0) per PRD §3.4
# (center = (grid//100)*100 + 50 for the 400x400 cell centre). Integer-hundred
# points are restaurant/customer locations, so riders never spawn there.
SPAWN_X = 450
SPAWN_Y = 450

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that serves orders along the road grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up (to restaurant), 2 = delivering (to customer).
        orders: Orders currently assigned and not yet delivered. Delivered orders
            are released from this list; their history is kept in the rider log
            and in the order manager.
        special_case: True while the rider is directly above/below its target.
        log: Chronological status-change records (dicts with "event" and "order_id").
    """

    def __init__(self, rider_id: int, x: int = SPAWN_X, y: int = SPAWN_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider in the idle state and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (on a road).
            y: Initial y coordinate (on a road).
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "Unknown")

    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position as a tuple."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Current (x, y) location as a tuple (alias of position)."""
        return self.x, self.y

    def active_orders(self) -> List[Order]:
        """Return orders assigned to this rider that are not yet delivered, in queue order."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is free to take a new order."""
        return self.state == IDLE and not self.active_orders()

    # ------------------------------------------------------------ order intake
    def accept_order(self, order: Order) -> None:
        """Assign an order to this rider.

        The order is appended to ``self.orders``. An idle rider immediately
        moves to the picking-up state.

        Args:
            order: The order to assign.

        Raises:
            ValueError: If the order is already completed.
        """
        if order.status == STATUS_COMPLETED:
            raise ValueError(f"Order #{order.id} is already completed")
        self.orders.append(order)
        order.assign_to(self.rider_id)
        self._record("accepted_order", order.id)
        if self.state == IDLE:
            self.state = PICKING_UP
            order.set_status(STATUS_PICKING_UP)
        logger.info("Rider #%s accepted order #%s", self.rider_id, order.id)

    # ---------------------------------------------------------------- movement
    def move(self) -> None:
        """Advance this rider by one tick.

        Moves up to ``speed`` units toward the current target along roads.
        State transitions:
            * Idle (0) -> Picking Up (1) when an order is assigned.
            * Picking Up (1) -> Delivering (2) when the restaurant is reached.
            * Delivering (2) -> Picking Up (1) for the next queued order, or
              Idle (0) when no orders remain, upon completing a delivery.
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                logger.warning("Rider #%s had no active order; resetting to Idle", self.rider_id)
                self.state = IDLE
            self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            order.set_status(STATUS_PICKING_UP)

        target = order.restaurant if self.state == PICKING_UP else order.customer
        tx, ty = target
        self.special_case = _PLANNER.is_special_case(self.x, self.y, tx, ty)
        self.x, self.y = _PLANNER.next_step(self.x, self.y, tx, ty, self.speed)

        if (self.x, self.y) != (tx, ty):
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.set_status("delivering")
            self._record("arrived_at_merchant", order.id)
            logger.info("Rider #%s arrived at restaurant for order #%s", self.rider_id, order.id)
        else:
            order.complete(self._now())
            self._record("delivered_to_customer", order.id)
            logger.info("Rider #%s delivered order #%s", self.rider_id, order.id)
            # Release the delivered order from the rider's active list.
            self.orders = [o for o in self.orders if o is not order]
            remaining = self.active_orders()
            if remaining:
                self.state = PICKING_UP
                remaining[0].set_status(STATUS_PICKING_UP)
            else:
                self.state = IDLE
            self.special_case = False

    # ------------------------------------------------------------ serialisation
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "log": list(self.log),
        }
