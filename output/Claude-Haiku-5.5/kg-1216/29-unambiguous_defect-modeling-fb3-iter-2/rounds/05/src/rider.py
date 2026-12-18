"""Rider model: state, orders and per-tick movement.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).
"""

import logging

import globalvar
from path_planner import PathPlanner, CELL_SIZE

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 10
DEFAULT_DELIVERY_FEE = 30
INITIAL_POSITION = (0, 0)

_PLANNER = PathPlanner()


def spawn_point_for(rider_id):
    """Return the initial road position for a new rider.

    New riders start on the street corner at the origin, (0, 0), which lies
    on the road network and is valid for any rider ID.

    Args:
        rider_id: Positive integer rider identifier (unused for placement).

    Returns:
        Tuple (x, y) of the starting position.
    """
    return INITIAL_POSITION


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Assigned orders; index 0 is the active order.
        special_case (bool): True while directly above/below the target.
        log (list): Dict entries recording status changes. Each entry has
            "event" and "order_id" keys plus tick, position and state.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED):
        """Create a rider at its initial road position.

        Args:
            rider_id: Unique integer identifier.
            speed: Movement speed in units per tick.

        Raises:
            ValueError: If rider_id or speed is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError("rider_id must be an integer")
        if isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id = rider_id
        self.x, self.y = spawn_point_for(rider_id)
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a tuple (x, y)."""
        return (self.x, self.y)

    @position.setter
    def position(self, value):
        """Set the current position from a (x, y) pair of integers."""
        x, y = value
        self.x = int(x)
        self.y = int(y)

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @location.setter
    def location(self, value):
        self.position = value

    @property
    def pos(self):
        """Alias of :attr:`position`."""
        return self.position

    @pos.setter
    def pos(self, value):
        self.position = value

    @property
    def cell(self):
        """Grid cell containing the rider as a tuple (grid_x, grid_y)."""
        return (self.x // CELL_SIZE, self.y // CELL_SIZE)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.

        Returns:
            The created log entry dict.
        """
        entry = {
            "tick": globalvar.get_value("current_tick", 0),
            "rider_id": self.rider_id,
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)
        return entry

    def _at(self, target):
        """Return True if the rider stands on ``target``."""
        return (self.x, self.y) == (target[0], target[1])

    def _move_towards(self, target):
        """Move up to ``speed`` units toward ``target`` along streets.

        Updates ``special_case`` to reflect whether, after moving, the rider
        is directly above or below the target.
        """
        tx, ty = target
        self.x, self.y = _PLANNER.next_position(
            self.x, self.y, tx, ty, self.speed
        )
        self.special_case = self.x == tx and self.y != ty

    def _finish_order(self, order):
        """Complete an order, pay the delivery fee and update state."""
        tick = globalvar.get_value("current_tick", 0)
        order.complete(tick)
        self._record("delivered_to_customer", order.id)
        self.orders.remove(order)

        fee = globalvar.get_value("delivery_fee", DEFAULT_DELIVERY_FEE)
        globalvar.set_value("funds", globalvar.get_value("funds", 0) + fee)

        if self.orders:
            self.state = STATE_PICKING_UP
            self.orders[0].status = "picking_up"
            self._record("accepted_order", self.orders[0].id)
        else:
            self.state = STATE_IDLE
            self.special_case = False
        logger.info("Rider %s completed order %s", self.rider_id, order.id)

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions:
            idle -> picking up when an order is present,
            picking up -> delivering on reaching the restaurant,
            delivering -> idle (or next pickup) on reaching the customer.
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            self._move_towards(order.restaurant_pos)
            if self._at(order.restaurant_pos):
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == STATE_DELIVERING:
            self._move_towards(order.customer_pos)
            if self._at(order.customer_pos):
                self._finish_order(order)

    def current_target(self):
        """Return the current destination point, or None if no orders."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_DELIVERING:
            return order.customer_pos
        return order.restaurant_pos

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
