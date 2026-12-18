"""Rider model: state machine, street-based movement and order handling.

State machine:
    IDLE (0) -> PICKING_UP (1) when an order is accepted from the queue.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery to the customer.

Every transition is performed inside ``Rider.move()`` and logged in
``Rider.log`` as a dictionary with at least the keys ``event`` and
``order_id``. Each call to ``move()`` spends exactly one tick of movement
budget (``speed`` units); leftover budget carries over to the next leg of
the trip within the same tick.
"""

import logging

import globalvar
from path_planner import PathPlanner, GRID_SIZE

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
START_POSITION = (435, 385)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves along streets and carries orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Units moved per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; index 0 is the active order.
        special_case (bool): True when the rider is directly above or below
            its current target (same X, different Y).
        path (list[tuple[int, int]]): Remaining waypoints to the target.
        target (tuple[int, int] | None): Current destination (clamped to map).
        log (list[dict]): Status-change history.
    """

    def __init__(self, rider_id, x=START_POSITION[0], y=START_POSITION[1],
                 speed=DEFAULT_SPEED):
        """Create a new idle rider and log its spawn event.

        Args:
            rider_id (int): Unique identifier.
            x (int): Initial X coordinate.
            y (int): Initial Y coordinate.
            speed (int): Units per tick.
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.target = None
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def is_idle(self):
        """Return True when the rider has no active work."""
        return self.state == STATE_IDLE

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("rider %s: %s", self.rider_id, entry)

    def _set_target(self, target):
        """Set a new destination and plan the street path to it.

        Targets outside the map (possible for boundary grid centres) are
        clamped to the map edge so that arrival can be detected.
        """
        tx = min(max(target[0], 0), GRID_SIZE)
        ty = min(max(target[1], 0), GRID_SIZE)
        self.target = (tx, ty)
        self.path = PathPlanner.plan(self.position, self.target)
        # Directly above or below the target: same X, different Y.
        self.special_case = (self.x == tx and self.y != ty)

    def _advance(self, budget):
        """Move along the planned path using up to ``budget`` units.

        Args:
            budget (int): Movement units available this tick.

        Returns:
            int: Movement units left unused after reaching the path end or
            exhausting the budget.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        return budget

    def _reset_to_idle(self):
        """Return the rider to the idle state and clear navigation data."""
        self.state = STATE_IDLE
        self.target = None
        self.path = []
        self.special_case = False

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement, arrival at the restaurant and
        delivery completion, logging each transition. Leftover movement
        budget is applied to the next leg of the trip within the same tick.
        """
        from order_model import STATUS_DELIVERING, STATUS_PICKING_UP

        if self.state != STATE_IDLE and not self.orders:
            LOGGER.warning("rider %s was busy without orders; resetting",
                           self.rider_id)
            self._reset_to_idle()

        budget = self.speed
        while True:
            if self.state == STATE_IDLE:
                if not self.orders:
                    return
                order = self.orders[0]
                order.status = STATUS_PICKING_UP
                self.state = STATE_PICKING_UP
                self._record(EVENT_ACCEPTED, order.id)
                self._set_target(order.res_pos)

            if self.path:
                budget = self._advance(budget)

            if self.path or self.target is None or self.position != self.target:
                return

            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                order.status = STATUS_DELIVERING
                self.state = STATE_DELIVERING
                self._record(EVENT_ARRIVED, order.id)
                self._set_target(order.cus_pos)
            elif self.state == STATE_DELIVERING:
                self.orders.pop(0)
                order.complete(globalvar.get_value("tick", 0))
                self._record(EVENT_DELIVERED, order.id)
                self._reset_to_idle()
                return
            else:
                return

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state}, orders={len(self.orders)})")
