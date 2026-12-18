"""Rider model: state machine, movement, and event logging."""

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from path_planner import PathPlanner, Point, random_road_point

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first unfinished order is served first.
        special_case: True while approaching a target directly above or below.
        log: Event dictionaries with keys time, event, order_id, and others.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a random street with a random speed.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = random_road_point()
        self.speed = random.randint(
            config.get("min_rider_speed"), config.get("max_rider_speed")
        )
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None.

        Returns:
            The first order in the list, or None when there are no orders.
        """
        return self.orders[0] if self.orders else None

    def move(self) -> None:
        """Advance the rider by one tick and apply state transitions.

        Transitions:
            idle -> picking up when an order is assigned (logs accepted_order).
            picking up -> delivering on reaching the restaurant
            (logs arrived_at_merchant).
            delivering -> idle on reaching the customer
            (logs delivered_to_customer and completes the order).
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            self._advance_towards(order.res_pos)
            if self.position == order.res_pos:
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == STATE_DELIVERING:
            self._advance_towards(order.cus_pos)
            if self.position == order.cus_pos:
                self._complete_order(order)

    def _advance_towards(self, target: Point) -> None:
        """Move up to ``speed`` unit steps along streets toward a target.

        Args:
            target: Destination point.
        """
        occupancy = self._occupancy()
        self.special_case = False
        for _ in range(max(1, int(self.speed))):
            if self.position == target:
                break
            nxt, special = PLANNER.next_point(
                self.position, target, occupancy, self.rider_id
            )
            if nxt == self.position:
                break
            self.x, self.y = nxt
            self.special_case = special
        if self.position == target:
            self.special_case = False

    def _occupancy(self) -> Dict[Point, int]:
        """Map points occupied by other moving riders to their lowest ID.

        Only riders with assigned orders count as moving. Idle riders never
        block others, so they cannot cause a permanent stall.

        Returns:
            Dictionary of point to rider ID.
        """
        occupancy: Dict[Point, int] = {}
        for other in globalvar.get_value("riders") or []:
            if other is self or not other.orders:
                continue
            key = (other.x, other.y)
            if key not in occupancy or other.rider_id < occupancy[key]:
                occupancy[key] = other.rider_id
        return occupancy

    def _complete_order(self, order: Any) -> None:
        """Finish an order: record completion, pay the fee, and free the rider.

        Args:
            order: The order that was delivered.
        """
        now = globalvar.get_value("time") or 0
        order.complete(now)
        if order in self.orders:
            self.orders.remove(order)
        self.state = STATE_IDLE
        self.special_case = False
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds + config.get("delivery_fee"))
        self._record("delivered_to_customer", order.id)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name such as spawn or accepted_order.
            order_id: Related order ID, or None.
        """
        entry = {
            "time": globalvar.get_value("time") or 0,
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        limit = config.get("max_log_entries")
        if len(self.log) > limit:
            del self.log[: len(self.log) - limit]
        logger.debug("Rider %s event %s order %s", self.rider_id, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider for persistence.

        Returns:
            Dictionary with rider attributes and assigned order IDs.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
