"""Rider model: state machine, movement and order history."""

import logging

import config
import globalvar
from order_model import ORDER_COMPLETED
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that serves one or more orders.

    State machine (``state``):
        0 idle -> 1 picking up (an order was accepted)
        1 picking up -> 2 delivering (arrived at restaurant)
        2 delivering -> 1 picking up (next order) or 0 idle (no orders left)

    Events written to ``log`` (dicts with keys "event" and "order_id"):
        "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
    """

    def __init__(self, rider_id, x=config.RIDER_START_X,
                 y=config.RIDER_START_Y, speed=config.RIDER_SPEED):
        """Create a rider at the given road position (idle).

        Args:
            rider_id: Unique integer identifier.
            x, y: Starting coordinates (default 400, 400).
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = config.STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self.record("spawn", None)

    # ------------------------------------------------------------------ helpers
    @property
    def position(self):
        """Current (x, y) position."""
        return (self.x, self.y)

    def active_orders(self):
        """Return orders assigned to this rider that are not yet completed."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def record(self, event, order_id):
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name (see class docstring).
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("current_tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider %s event=%s order=%s pos=(%s,%s) state=%s",
                    self.rider_id, event, order_id, self.x, self.y, self.state)

    # ---------------------------------------------------------------- movement
    def move(self):
        """Advance the rider by one tick (one unit of time).

        Handles the idle -> picking up transition when an order has been
        appended to ``orders``, moves along the street network, and performs
        the pickup and delivery state transitions on arrival.
        """
        if self.state == config.STATE_IDLE:
            order = self.current_order()
            if order is None:
                return
            self.state = config.STATE_PICKING_UP
            self.record("accepted_order", order.id)

        order = self.current_order()
        if order is None:
            logger.warning("rider %s has no active order; resetting to idle",
                           self.rider_id)
            self.state = config.STATE_IDLE
            self.special_case = False
            return

        if self.state == config.STATE_PICKING_UP:
            target = order.res_pos
        elif self.state == config.STATE_DELIVERING:
            target = order.cus_pos
        else:
            logger.warning("rider %s has invalid state %s; resetting",
                           self.rider_id, self.state)
            self.state = config.STATE_IDLE
            return

        self._advance(target)

        if (self.x, self.y) == target:
            if self.state == config.STATE_PICKING_UP:
                self.state = config.STATE_DELIVERING
                self.record("arrived_at_merchant", order.id)
            else:
                self._finish_order(order)

    def _advance(self, target):
        """Move towards ``target`` along streets by at most ``speed`` units."""
        self.special_case = (
            PathPlanner.is_aligned(self.x, self.y, target[0], target[1])
            and (self.x, self.y) != target
        )
        self.x, self.y, moved = PathPlanner.step(
            self.x, self.y, target[0], target[1], self.speed)
        self.distance_travelled += moved

    def _finish_order(self, order):
        """Complete ``order`` and update the state for any remaining orders."""
        order.complete(globalvar.get_value("current_tick", 0))
        self.record("delivered_to_customer", order.id)
        next_order = self.current_order()
        if next_order is None:
            self.state = config.STATE_IDLE
            self.special_case = False
        else:
            self.state = config.STATE_PICKING_UP
            self.record("accepted_order", next_order.id)

    # ------------------------------------------------------------ persistence
    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "order_ids": [o.id for o in self.orders],
            "log": list(self.log),
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from ``to_dict`` output.

        Args:
            data: Dictionary produced by ``to_dict``.
            orders_by_id: Mapping from order ID to Order objects.
        """
        rider = cls(data["rider_id"], data["x"], data["y"], data["speed"])
        rider.state = data.get("state", config.STATE_IDLE)
        rider.special_case = data.get("special_case", False)
        rider.distance_travelled = data.get("distance_travelled", 0)
        rider.log = list(data.get("log", []))
        rider.orders = []
        for order_id in data.get("order_ids", []):
            if order_id in orders_by_id:
                rider.orders.append(orders_by_id[order_id])
            else:
                logger.warning("rider %s references unknown order %s",
                               rider.rider_id, order_id)
        return rider
