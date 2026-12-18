"""Rider model: state machine, movement along streets and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Logged events: "spawn", "accepted_order", "arrived_at_merchant",
"delivered_to_customer".
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import config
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


class Rider:
    """A delivery rider that moves along the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Units travelled per tick.
        state: Current state (0, 1 or 2).
        orders: Active assigned orders, served in list order.
        special_case: True while the rider is waiting at a restaurant
            (pickup dwell) so that other components can see the special state.
        log: Chronological list of status-change dictionaries. Each entry has
            keys "tick", "event", "order_id", "rider_id", "x", "y", "state".
        distance_travelled: Total Manhattan distance covered so far.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a street inside the map with idle status.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = self._initial_position(self.rider_id)
        self.speed = int(config.SETTINGS["rider_speed"])
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._record("spawn", None)

    @staticmethod
    def _initial_position(rider_id: int) -> Tuple[int, int]:
        """Return a road point strictly inside the map for the rider.

        The x coordinate lies on a vertical street (a grid line strictly inside
        the map) and the y coordinate is mid-block, so the point is a road point
        but not a restaurant/customer location.
        """
        index = (rider_id - 1) % (config.GRID_DIMENSION * config.GRID_DIMENSION)
        col = index % (config.GRID_DIMENSION - 1)
        row = (index // (config.GRID_DIMENSION - 1)) % (config.GRID_DIMENSION - 1)
        x = (col + 1) * config.CELL_SIZE
        y = row * config.CELL_SIZE + config.CELL_SIZE // 2
        return x, y

    @staticmethod
    def _current_tick() -> int:
        """Return the current simulated tick from global state."""
        return int(globalvar.get_value("current_tick") or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log."""
        entry = {
            "tick": self._current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d %s order=%s at (%d,%d)",
                    self.rider_id, event, order_id, self.x, self.y)

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        return self.orders[0] if self.orders else None

    def move(self) -> None:
        """Advance the rider by one tick, handling state transitions.

        Transitions:
            idle -> picking up when an order is present (logs accepted_order),
            and the rider starts moving toward the restaurant in the same tick;
            picking up -> delivering on reaching the restaurant
            (logs arrived_at_merchant);
            delivering -> idle on reaching the customer
            (logs delivered_to_customer, completes the order and credits fees).
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had no order while state=%d; resetting",
                               self.rider_id, self.state)
                self.state = STATE_IDLE
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.update_status("picking_up")
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            if self._step_toward(order.restaurant_pos):
                self.state = STATE_DELIVERING
                self.special_case = True
                order.update_status("delivering")
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == STATE_DELIVERING:
            self.special_case = False
            if self._step_toward(order.customer_pos):
                order.complete(self._current_tick())
                self.orders.remove(order)
                self.state = STATE_IDLE
                self._add_funds(int(config.SETTINGS["order_fee"]))
                self._record("delivered_to_customer", order.id)

    def _step_toward(self, target: Tuple[int, int]) -> bool:
        """Move one tick toward ``target`` along streets.

        Returns:
            True if the rider is now located at ``target``.
        """
        tx, ty = target
        if (self.x, self.y) == (tx, ty):
            return True
        nx, ny = PathPlanner.next_position(self.x, self.y, tx, ty, self.speed)
        self.distance_travelled += abs(nx - self.x) + abs(ny - self.y)
        self.x, self.y = nx, ny
        return (nx, ny) == (tx, ty)

    @staticmethod
    def _add_funds(amount: int) -> None:
        """Credit an amount to the system funds."""
        funds = int(globalvar.get_value("funds") or 0)
        globalvar.set_value("funds", funds + amount)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider's current state to a dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
