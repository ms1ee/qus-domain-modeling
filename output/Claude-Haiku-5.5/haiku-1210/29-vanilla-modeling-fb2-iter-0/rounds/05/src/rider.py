"""Rider model: state machine, movement and event logging."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_START_X = 435
DEFAULT_START_Y = 385
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while directly above/below the current target.
        distance_travelled: Total distance covered by the rider.
        log: Status change records. Each entry is a dict with at least the
            keys ``event`` and ``order_id``.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the default start location.

        Args:
            rider_id: Unique identifier of the rider.
            speed: Units per tick (default 10).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        self.rider_id = int(rider_id)
        self.x = DEFAULT_START_X
        self.y = DEFAULT_START_Y
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self) -> tuple:
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def at(self, point) -> bool:
        """Return True if the rider stands on the given point.

        Args:
            point: Sequence ``(x, y)``.
        """
        return self.x == point[0] and self.y == point[1]

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    def _record(self, event: str, order_id) -> None:
        """Append a status change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": self._now(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def move(self) -> None:
        """Advance the rider by one tick.

        Within one tick the rider:
            1. accepts the active order if it is idle (state -> picking up);
            2. moves up to ``speed`` units toward the current target;
            3. changes state immediately on arrival: picking up -> delivering
               at the restaurant, or delivering -> idle at the customer, which
               completes and removes the order.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %s busy without orders; resetting", self.rider_id)
                self.state = STATE_IDLE
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        target = order.restaurant if self.state == STATE_PICKING_UP else order.customer
        if not self.at(target):
            self._move_toward(order, target)

        if self.state == STATE_PICKING_UP and self.at(order.restaurant):
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING and self.at(order.customer):
            self._complete(order)

    def _move_toward(self, order, target) -> None:
        """Move the rider up to ``speed`` units toward a target point.

        The ``special_case`` flag is derived from the final position: it is
        True when the rider shares the target's x-coordinate but has not yet
        reached the target.

        Args:
            order: The active order whose distance counter is updated.
            target: Target ``(x, y)`` point.
        """
        new_x, new_y, _special, moved = _PLANNER.advance(
            self.x, self.y, target[0], target[1], self.speed
        )
        self.x, self.y = new_x, new_y
        self.special_case = self.x == target[0] and self.y != target[1]
        self.distance_travelled += moved
        order.distance += moved

    def _complete(self, order) -> None:
        """Finish an order: record completion and release the rider.

        Args:
            order: The delivered order (must be the first in ``orders``).
        """
        order.complete(self._now())
        self.orders.remove(order)
        self.state = STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)
