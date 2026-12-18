"""Rider model: state machine, movement and event logging."""

import logging

import globalvar
from order_model import (ORDER_COMPLETED, ORDER_DELIVERING,
                         ORDER_PICKING_UP, Order)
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


def _params():
    """Return the active system parameter dictionary."""
    return globalvar.get_value("params") or globalvar.get_default_params()


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Units travelled per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders, including completed history.
        special_case (bool): True while moving straight to a target that is
            directly above or below the rider.
        log (list[dict]): Status-change records; each entry has exactly the
            keys ``event`` and ``order_id``.
        detail_log (list[dict]): Detailed status-change records with keys
            ``event``, ``order_id``, ``time``, ``x``, ``y``, ``state`` and
            ``rider_id``, used by the ``riders`` command.
    """

    def __init__(self, rider_id):
        """Create a rider at the configured start location in idle state.

        Args:
            rider_id (int): Unique rider identifier.
        """
        params = _params()
        self.rider_id = rider_id
        self.x = params["rider_start_x"]
        self.y = params["rider_start_y"]
        self.speed = params["rider_speed"]
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.detail_log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position as a tuple."""
        return self.x, self.y

    @position.setter
    def position(self, value):
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def location(self):
        """Alias of :attr:`position` (PRD: rider location)."""
        return self.position

    @location.setter
    def location(self, value):
        self.position = value

    @property
    def pos(self):
        """Short alias of :attr:`position`."""
        return self.position

    @pos.setter
    def pos(self, value):
        self.position = value

    def active_orders(self):
        """Return orders that are assigned but not yet completed.

        Returns:
            list[Order]: Active orders in assignment order.
        """
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def current_order(self):
        """Return the order the rider is currently serving.

        Orders are served first-in, first-out.

        Returns:
            Order | None: The active order, or ``None``.
        """
        for order in self.orders:
            if order.status != ORDER_COMPLETED:
                return order
        return None

    def move(self):
        """Advance the rider by one tick.

        Performs state transitions and records their log entries:

        * Idle -> Picking up when an assigned order is accepted
          (``accepted_order``).
        * Picking up -> Delivering on reaching the restaurant
          (``arrived_at_merchant``).
        * Delivering -> Picking up (next order) or Idle on delivery
          (``delivered_to_customer``).
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had no order; resetting to idle",
                               self.rider_id)
                self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = ORDER_PICKING_UP
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            self._advance_towards(order.res_pos)
            if self.position == tuple(order.res_pos):
                self.state = STATE_DELIVERING
                order.status = ORDER_DELIVERING
                self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            self._advance_towards(order.cus_pos)
            if self.position == tuple(order.cus_pos):
                order.complete(globalvar.get_value("tick") or 0)
                self._record("delivered_to_customer", order.id)
                next_order = self.current_order()
                if next_order is None:
                    self.state = STATE_IDLE
                else:
                    self.state = STATE_PICKING_UP
                    next_order.status = ORDER_PICKING_UP

    def _advance_towards(self, target):
        """Move along the street network towards ``target``.

        Args:
            target (tuple[int, int]): Destination grid point.
        """
        tx, ty = target
        self.special_case = self.x == tx and self.y != ty
        self.x, self.y = PathPlanner.next_position(
            self.x, self.y, tx, ty, self.speed)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's logs.

        Args:
            event (str): Event name.
            order_id (int | None): Related order ID, if any.
        """
        self.log.append({"event": event, "order_id": order_id})
        self.detail_log.append({
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("tick") or 0,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        })
        logger.info("Rider %d: %s (order %s) at (%d, %d)",
                    self.rider_id, event, order_id, self.x, self.y)

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            dict: Rider fields with order IDs instead of order objects.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": self.log,
            "detail_log": self.detail_log,
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data (dict): Serialised rider.
            orders_by_id (dict[int, Order]): Restored orders keyed by ID.

        Returns:
            Rider: Restored rider.
        """
        rider = cls(data["rider_id"])
        rider.x = data["x"]
        rider.y = data["y"]
        rider.speed = data["speed"]
        rider.state = data["state"]
        rider.special_case = data["special_case"]
        rider.orders = [orders_by_id[i] for i in data["order_ids"]
                        if i in orders_by_id]
        rider.log = list(data["log"])
        rider.detail_log = list(data.get("detail_log", []))
        return rider


__all__ = ["Rider", "STATE_IDLE", "STATE_PICKING_UP", "STATE_DELIVERING",
           "STATE_NAMES", "ORDER_PICKING_UP", "Order"]
