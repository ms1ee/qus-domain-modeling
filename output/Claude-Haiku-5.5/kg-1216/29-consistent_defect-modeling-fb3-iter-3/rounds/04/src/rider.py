"""Rider model: state machine, street movement and event logging.

Rider states:
    0 - Idle: available for new orders.
    1 - Picking Up: travelling to the restaurant.
    2 - Delivering: travelling to the customer.

Initial attributes (PRD 2.1, 3.4): riders are initialised on a road. Integer
hundreds are restaurant/customer points, so the spawn point is the grid cell
centre of the (400, 400) location, (450, 450), computed with
``(grid // 100) * 100 + 50``. Speed is 10 units/tick.
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

SPAWN_X = 450
SPAWN_Y = 450
RIDER_SPEED = 10


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Assigned orders, including completed delivery history.
        special_case (bool): True while directly above/below the current target.
        log (list[dict]): Status change records with keys "event" and "order_id".
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2

    STATE_NAMES = {
        IDLE: "idle",
        PICKING_UP: "picking up",
        DELIVERING: "delivering",
    }

    def __init__(self, rider_id):
        """Create a rider at the spawn point on a road.

        Args:
            rider_id (int): Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = RIDER_SPEED
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def pos(self):
        """tuple[int, int]: Current (x, y) position."""
        return (self.x, self.y)

    @property
    def position(self):
        """tuple[int, int]: Current (x, y) position."""
        return (self.x, self.y)

    @property
    def location(self):
        """tuple[int, int]: Current (x, y) location (alias of position)."""
        return (self.x, self.y)

    @property
    def status(self):
        """int: Current status (alias of state)."""
        return self.state

    @status.setter
    def status(self, value):
        """Set the status (alias of state).

        Args:
            value (int): New status, 0-2.
        """
        self.state = int(value)

    def _now(self):
        """Return the current simulated tick.

        Returns:
            int: Current tick.
        """
        value = globalvar.get_value("simulated_time")
        return value if value is not None else 0

    def _record(self, event, order_id):
        """Append a status change entry to the rider log.

        Args:
            event (str): Event name, e.g. "accepted_order".
            order_id (int or None): Related order identifier.
        """
        self.log.append({
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def active_orders(self):
        """Return orders that are not yet completed.

        Returns:
            list: Active orders in FIFO order.
        """
        return [order for order in self.orders if order.status != "completed"]

    def current_order(self):
        """Return the order the rider is currently serving.

        Returns:
            Order or None: The first active order, if any.
        """
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self):
        """Return True if the rider is idle.

        Returns:
            bool: True when state is IDLE.
        """
        return self.state == Rider.IDLE

    def _arrive(self, order):
        """Handle arrival at the current target and advance the state machine.

        Args:
            order (Order): The order whose target was reached.
        """
        now = self._now()
        if self.state == Rider.PICKING_UP:
            order.mark_picked_up(now)
            self.state = Rider.DELIVERING
            self._record("arrived_at_merchant", order.id)
            logger.info("Rider %s picked up order %s", self.rider_id, order.id)
        else:
            order.mark_completed(now)
            self._record("delivered_to_customer", order.id)
            self.state = Rider.PICKING_UP if self.current_order() else Rider.IDLE
            logger.info("Rider %s delivered order %s", self.rider_id, order.id)

    def move(self):
        """Advance the rider by one tick.

        The rider spends up to ``speed`` units of movement along the street
        grid. State transitions (idle to picking up, picking up to delivering,
        delivering back to picking up or idle) and their log entries occur here.
        """
        if self.state == Rider.IDLE:
            order = self.current_order()
            if order is None:
                return
            self.state = Rider.PICKING_UP
            self._record("accepted_order", order.id)

        budget = self.speed
        while True:
            order = self.current_order()
            if order is None:
                self.state = Rider.IDLE
                self.special_case = False
                break
            if self.state == Rider.PICKING_UP:
                target = order.res_pos
            else:
                target = order.cus_pos
            if (self.x, self.y) == target:
                self._arrive(order)
                continue
            if budget <= 0:
                break
            self.x, self.y = self._planner.next_step(self.x, self.y, target[0], target[1])
            self.special_case = self._planner.is_special_case(
                self.x, self.y, target[0], target[1])
            budget -= 1

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            dict: Rider data.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    def __repr__(self):
        """Return a short debug representation.

        Returns:
            str: Representation of the rider.
        """
        return "Rider(id=%s, pos=(%s, %s), state=%s)" % (
            self.rider_id, self.x, self.y, self.state)
