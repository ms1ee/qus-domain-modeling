"""Rider entity: state machine, movement and event logging."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial rider attributes (PRD section 2.1): speed 10 units/tick.
# Riders must spawn on a road: points where both coordinates are integer
# hundreds are restaurant/customer locations, so the spawn point lies on the
# x=400 street between two intersections.
RIDER_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 450

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: List of assigned orders, including completed history.
        special_case: True while the rider is directly above or below its
            current target.
        log: List of event dictionaries with keys ``event`` and ``order_id``
            plus ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn point on a road in idle state.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._local_tick = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as a list ``[x, y]``.

        Returns:
            List of current coordinates.
        """
        return [self.x, self.y]

    def _now(self):
        """Return the current tick.

        The global simulation clock is used when the system is running.
        Otherwise each call to ``move()`` counts as one tick.

        Returns:
            Integer tick value.
        """
        clock = globalvar.get_value("currentTick")
        return clock if clock is not None else self._local_tick

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name (for example ``"accepted_order"``).
            order_id: Related order identifier, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s", self.rider_id, entry)

    def active_orders(self):
        """Return orders that have not been completed yet, in FIFO order.

        Returns:
            List of active Order objects.
        """
        return [o for o in self.orders if o.status != "completed"]

    def active_order(self):
        """Return the order currently being served, or None.

        Returns:
            The first active order, or None if the rider has no active work.
        """
        active = self.active_orders()
        return active[0] if active else None

    def active_order_count(self):
        """Return the number of orders not yet completed.

        Returns:
            Integer count of active orders.
        """
        return len(self.active_orders())

    def is_idle(self):
        """Return True when the rider has no active orders.

        Returns:
            Boolean idle indicator.
        """
        return self.active_order_count() == 0

    def move(self):
        """Advance the rider by one tick and apply state transitions.

        Transitions:
            * Idle (0) -> Picking up (1) when an order is assigned.
            * Picking up (1) -> Delivering (2) on reaching the restaurant.
            * Delivering (2) -> Picking up (1) or Idle (0) on delivery.
        """
        self._local_tick += 1
        tick = self._now()
        order = self.active_order()
        if order is None:
            self.state = IDLE
            self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            self._record("accepted_order", order.id)

        target = tuple(order.res_pos if self.state == PICKING_UP
                       else order.cus_pos)
        if (self.x, self.y) != target:
            self.x, self.y, self.special_case = _PLANNER.step(
                self.x, self.y, target[0], target[1], self.speed)
        else:
            self.special_case = False

        if (self.x, self.y) == target:
            if self.state == PICKING_UP:
                self.state = DELIVERING
                self._record("arrived_at_merchant", order.id)
            else:
                order.complete(tick)
                self._record("delivered_to_customer", order.id)
                next_order = self.active_order()
                self.state = PICKING_UP if next_order is not None else IDLE

    def to_dict(self):
        """Serialize the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary representation of the rider.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }
