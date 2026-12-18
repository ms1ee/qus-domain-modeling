"""Rider model: state machine, movement and delivery event log."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that travels along the street grid.

    State machine:
        IDLE (0) -> PICKING_UP (1) when an order is assigned and accepted.
        PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
        DELIVERING (2) -> IDLE (0) after delivery to the customer.

    Log entries are dictionaries with the keys ``event``, ``order_id``,
    ``time``, ``x``, ``y`` and ``state``. Events are one of ``spawn``,
    ``accepted_order``, ``arrived_at_merchant`` and
    ``delivered_to_customer``.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current x coordinate.
        y (int): Current y coordinate.
        speed (int): Movement in map units per tick.
        state (int): Rider state (0, 1 or 2).
        orders (list[Order]): Assigned orders; index 0 is the active order.
        special_case (bool): True while moving in a straight line to a
            target directly above, below, left or right.
        path (list[tuple]): Remaining waypoints for the current leg.
        log (list[dict]): Status change history.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2

    STATE_NAMES = {
        IDLE: "idle",
        PICKING_UP: "picking up",
        DELIVERING: "delivering",
    }

    def __init__(self, rider_id, speed=None, spawn_position=None,
                 planner=None):
        """Create a rider in the idle state.

        Args:
            rider_id (int): Unique identifier.
            speed (int or None): Units per tick; defaults to the configured
                rider speed (10).
            spawn_position (tuple or None): Starting (x, y); defaults to the
                origin (0, 0).
            planner (PathPlanner or None): Planner instance to use.

        Raises:
            TypeError: If rider_id is not an integer.
            ValueError: If speed is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        if speed is None:
            speed = config.DEFAULT_RIDER_SPEED
        if int(speed) <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id = rider_id
        self.speed = int(speed)
        self.planner = planner if planner is not None else PathPlanner()
        if spawn_position is None:
            spawn_position = config.SPAWN_POSITION
        self.x = int(spawn_position[0])
        self.y = int(spawn_position[1])
        self.state = self.IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d, %d)", self.rider_id,
                    self.x, self.y)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self):
        """tuple: Current (x, y) position."""
        return (self.x, self.y)

    @property
    def pos(self):
        """tuple: Alias of ``position``."""
        return self.position

    @property
    def location(self):
        """tuple: Alias of ``position``."""
        return self.position

    @property
    def current_order(self):
        """Order or None: The order currently being served."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self):
        """str: Human-readable state name."""
        return self.STATE_NAMES.get(self.state, "unknown")

    def _now(self):
        """Return the current simulation tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event (str): Event name.
            order_id (int or None): Related order identifier.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    # ------------------------------------------------------------------
    # Movement and state transitions
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles state transitions: accepting a new order, arriving at the
        restaurant, and delivering to the customer. Movement consumes the
        rider's speed budget across waypoints.
        """
        if self.state == self.IDLE and self.orders:
            self._accept_order(self.orders[0])
        if self.state == self.IDLE:
            return
        self._advance_along_path()
        while not self.path and self.state != self.IDLE:
            if self.state == self.PICKING_UP:
                self._arrive_at_merchant()
            else:
                self._complete_current_order()

    def _set_leg(self, target):
        """Plan the path for the current leg towards a target.

        Args:
            target (tuple): Destination (x, y).
        """
        self.path = self.planner.plan(self.position, target)
        self.special_case = (self.planner.is_straight(self.position, target)
                             and self.position != tuple(target))

    def _accept_order(self, order):
        """Transition from idle to picking up the active order.

        Args:
            order (Order): The order being accepted.
        """
        self.state = self.PICKING_UP
        order.mark_picking_up()
        self._set_leg(order.res_pos)
        self._record("accepted_order", order.id)
        logger.info("Rider #%d accepted order #%d", self.rider_id, order.id)

    def _arrive_at_merchant(self):
        """Transition from picking up to delivering after reaching the
        restaurant.
        """
        order = self.current_order
        self.state = self.DELIVERING
        order.mark_delivering()
        self._set_leg(order.cus_pos)
        self._record("arrived_at_merchant", order.id)
        logger.info("Rider #%d arrived at restaurant for order #%d",
                    self.rider_id, order.id)

    def _complete_current_order(self):
        """Finish the active order and return the rider to idle."""
        order = self.orders.pop(0)
        order.mark_completed(self._now())
        self.state = self.IDLE
        self.special_case = False
        self.path = []
        self._record("delivered_to_customer", order.id)
        logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)

    def _advance_along_path(self):
        """Move along the waypoints using the rider's speed budget."""
        budget = self.speed
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = target_x, target_y
                self.path.pop(0)
                budget -= distance
            else:
                if dx:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

    def recover(self):
        """Restore a consistent state after an unexpected error.

        Clears the path and re-plans the current leg from the rider's
        present position. Orders are kept so that no delivery is lost.
        """
        self.path = []
        self.special_case = False
        if not self.orders:
            self.state = self.IDLE
            return
        if self.state == self.IDLE:
            return
        order = self.current_order
        target = order.cus_pos if self.state == self.DELIVERING \
            else order.res_pos
        self._set_leg(target)
        logger.warning("Rider #%d recovered to state %s", self.rider_id,
                       self.state_name)

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            dict: Rider snapshot including the event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
